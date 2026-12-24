import json
import sys
import time
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "tests"))
from evaluate_deadlines import DATA, measure
from opportunity_radar.deadlines import find_deadline, parse_date
from opportunity_radar.models import OpportunityItem, ScoringProfile
from opportunity_radar.parsers import parse_bytes
from opportunity_radar.scoring import score_item

FEED = '<rss version="2.0"><channel><item><title>Sample grant</title><link>https://example.org/g</link><description>{}</description>{}</item></channel></rss>'


def answer(text):
    found = find_deadline(text)
    return None if found is None else (found.date.isoformat() if found.date else "uncertain")


class DeadlineTextTests(unittest.TestCase):
    def check(self, cases):
        for want, text in cases:
            with self.subTest(text=text): self.assertEqual(answer(text), want)

    def test_common_english_forms(self):
        self.check([("2027-01-15", text) for text in (
            "Deadline: 15 Jan 2027", "Deadline: January 15, 2027", "Deadline: 2027-01-15", "DEADLINE 15 JAN 2027",
            "Closing date: 15th of January 2027", "Closes Friday, 15 January 2027 at 4pm UK time.", "Apply by Jan. 15th, 2027.",
            "Applications are due on or before 15 January 2027.", "Submissions close on 15/01/2027.", "Last date to apply: 15 January, 2027",
            "15 January 2027 is the deadline for all applications.", "Applications are open until 15 January 2027.",
            "15 January 2027 deadline.", "Travel grants, 15 January 2027 application deadline", "Applications due Friday, 15 January 2027 at 23:59 UTC.",
            "Do not miss the deadline: 15 January 2027.", "Applications may be submitted until 15 January 2027.",
            "The deadline of 15 January 2027 will not be extended.", "Posted 1 December 2026 Deadline: 15 January 2027")])

    def test_denied_or_hedged_dates_are_uncertain(self):
        self.check([("uncertain", text) for text in (
            "The application deadline is not January 15, 2027.", "The deadline may be January 15, 2027.", "Deadline TBD, perhaps January 15, 2027.",
            "No deadline: January 15, 2027.", "Deadline: 15 January 2027 (TBC)", "The deadline is expected to be 15 January 2027.",
            "The deadline is probably 15 January 2027.", "Provisional: the call might close on 15 January 2027.",
            "Applications will not be accepted until 15 January 2027.", "The deadline isn't 15 January 2027.")])

    def test_time_zones_are_accepted_and_not_converted(self):
        self.check([("2027-01-15", text) for text in (
            "Deadline: 2027-01-15T23:59:00+01:00", "Deadline: 2027-01-15T23:59Z", "Deadline: 23:59 GMT on 15 January 2027.",
            "Deadline: 15 January 2027, 12:00 PM (GMT+2)", "Papers are due 15 January 2027 (Anywhere on Earth).")])

    def test_uncertain(self):
        self.check([("uncertain", text) for text in (
            "Deadline: 15 January", "Deadline: January 2027", "Deadline: 03/04/2027", "Deadline: 31 February 2027",
            "Deadline: 15-20 January 2027", "Abstract deadline: 1 March 2027. Paper deadline: 1 April 2027.",
            "The deadlines are 1 March, 1 June, and 1 September 2027.", "Deadline: 15 January 2027 (UK applicants), 1 February 2027 (others).",
            "Deadline: stage one: 15 January 2027; stage two - 1 March 2027")])

    def test_doubt_in_any_position(self):
        day = "15 January 2027"
        after = ("TBC", "to be confirmed", "pending confirmation", "if confirmed", "once approved", "perhaps", "maybe", "possibly", "probably", "tentative", "provisional",
                 "subject to change", "but the date is not final", "but this has not been confirmed", "but this may change", "but could still move",
                 "but the final date will be announced later", "awaiting confirmation", "under review", "awaiting sign-off", "still being negotiated", "as far as anyone knows", "allegedly", "not fully confirmed", "suggested by the organiser", "date is only a suggestion", "for now", "by our estimate", "in principle", "which is our best guess", "preliminary", "exact date to follow", "at the earliest", "or thereabouts", "estimated", "unconfirmed", "we think")
        for stem in (f"The deadline is {day}", f"Deadline: {day}", f"Applications close {day}", f"Apply by {day}", f"Applications are open until {day}", f"{day} is the deadline"):
            self.check([("uncertain", f"{stem}{sep.format(words)}.") for words in after for sep in (", {}", " ({})", " - {}")])
        self.check([("uncertain", f"{words} deadline: {day}") for words in ("Tentative", "Provisional", "Expected", "Estimated", "Likely", "Proposed", "Possible", "Unconfirmed", "Probable application", "Preliminary", "Awaiting confirmation", "Under review", "No")])
        self.check([("uncertain", f"{day} is the {word} deadline.") for word in ("proposed", "suggested", "hoped-for", "working", "draft", "target submission")])
        self.check([("uncertain", text) for text in (f"Perhaps the deadline is {day}.", f"We think the deadline is {day}.", f"If confirmed, the deadline is {day}.",
            f"The deadline is around {day}.", f"The deadline is likely {day}.", f"Applications probably close on {day}.", f"Deadline: {day}?",
            f"Deadline: {day}. Dates are subject to change.", f"Deadline: {day}. This date is not final.", f"Apply by {day}. The deadline may change.")])

    def test_doubt_without_punctuation_or_in_the_next_sentence(self):
        day = "15 January 2027"
        self.check([("uncertain", f"{stem} {words}.") for stem in (f"The deadline is {day}", f"Applications close on {day}")
                    for words in ("for now", "in principle", "not fully confirmed", "as things stand", "if all goes well", "or so", "with luck", "but do check again", "at the time of writing", "and we might move it", "(?)")])
        self.check([("uncertain", f"Deadline: {day}{sep}{words}") for sep in (". ", "\n") for words in ("TBC.", "To be confirmed.", "Provisional.", "Subject to approval.", "This may change.", "This is only a guess.",
                    "The date may slip.", "The exact date will be announced later.", "We are not sure about this date.", "The call was cancelled.")])
        self.check([("uncertain", text) for text in (f"Suggested deadline: {day}.", f"The suggested deadline is {day}.", f"The unverified deadline is {day}.", f"Target deadline: {day}.",
            f"In principle, the deadline is {day}.", f"Assuming approval, the deadline is {day}.", f"Last year the deadline was {day}.", f"The deadline should be {day}.", f"The deadline is thought to be {day}.",
            f"Applications should close on {day}.", f"All dates are provisional. Deadline: {day}.", f"Provisional timetable. Deadline: {day}.",
            f"Deadline: {day}, for planning purposes only.", f"Deadline: {day}, open to change.", f"The deadline is {day}, and the date may slip.")])

    def test_common_doubt_words_in_every_position(self):
        day = "15 January 2027"
        frames = ("Deadline ({h}): {d}", "Deadline: {d} ({h})", "Deadline: {d}; {h}", "Deadline: {d} / {h}", "Deadline: {d} {h}", "Deadline: {d}. {H}.", "Deadline: {d}\n{H}", "{H}: deadline {d}", "{H}. Deadline: {d}",
                  "Status: {h}. Deadline: {d}", "Key dates ({h}): opens 1 October 2026; closes {d}", "Key dates ({h})\nOpens: 1 October 2026\nDeadline: {d}", "Deadline: {d} at 5pm, {h}", "{d}: application deadline ({h})",
                  "The deadline ({h}) is {d}.", "Call opens 1 October 2026 and closes {d} ({h}).", "Deadline: {d}. All dates are {h}.")
        words = ("TBC", "to be confirmed", "provisional", "tentative", "indicative", "estimated", "expected", "anticipated", "proposed", "planned", "likely", "subject to change", "forecast", "not final", "may change")
        self.check([("uncertain", f.format(d=day, h=h, H=h[0].upper() + h[1:])) for f in frames for h in words])

    def test_doubt_that_reaches_across_the_sentence(self):
        day = "15 January 2027"
        self.check([("uncertain", text.format(d=day)) for text in (
            "It is expected that the call will close on {d}.", "We anticipate a deadline of {d}.", "A deadline of {d} is likely.", "Forecasted application due date: {d}", "Est. deadline: {d}", "Deadline: {d} (est.)", "Deadline: ~{d}",
            "Applications may open on 1 October 2026 and close on {d}.", "The call is planned to open on 1 October 2026 with a deadline of {d}.", "Tentative timeline: opens 1 October 2026; closes {d}",
            "Deadline: week of {d}", "Deadline: 11 or {d}", "Deadline for the previous call: {d}", "The original deadline was {d}.", "The deadline will be confirmed on {d}.",
            "Deadline: {d}. The funder reserves the right to change the deadline.", "Please note all dates are estimates. Deadline: {d}")])

    def test_doubt_about_the_call_counts_whatever_the_call_is_about(self):
        day = "15 January 2027"
        for subject in ("funding", "project", "research", "award", "grant", "study", "start-up", "results"):
            self.check([("uncertain", text) for text in (
                f"It is expected that {subject} applications will close on {day}.", f"The {subject} call is likely to open in October 2026 and close on {day}.", f"Tentative {subject} timeline: deadline {day}",
                f"Provisional {subject} call: closes {day}", f"Applicants can expect the {subject} call to close on {day}.", f"Planned {subject} schedule: submissions due {day}", f"The {subject} deadline is projected to be {day}.")])

    def test_opening_dates_are_not_sure_deadlines(self):
        for text in ("No applications will be accepted before {d}.", "Applications cannot be submitted until {d}.", "You will not be able to apply until {d}.", "Applications are closed until {d}.", "Applications won\u2019t open until {d}.", "Applications are on hold until {d}.", "Applications submitted before {d} will be rejected."):
            with self.subTest(text=text): self.assertIn(answer(text.format(d="15 January 2027")), (None, "uncertain"))

    def test_cancelled_or_replaced_dates_are_uncertain(self):
        day = "15 January 2027"
        self.check([("uncertain", text) for text in (f"The deadline of {day} has been cancelled.", f"The deadline of {day} no longer applies.", f"The {day} deadline has been withdrawn.",
            f"The deadline of {day} has been extended.", f"Deadline: {day} (postponed)", f"The deadline had been {day}.")])

    def test_settled_dates_survive_nearby_wording(self):
        self.check([("2027-01-15", text) for text in (
            "Deadline: 15 January 2027. Late applications will not be accepted.", "Apply by 15 January 2027, late entries are not considered.",
            "The deadline is 15 January 2027 and will not be extended.", "Deadline: 15 January 2027, no exceptions.", "Deadline: 15 January 2027, results expected in March.",
            "Up to 20 grants may be awarded. Deadline: 15 January 2027.", "Applicants may apply by 15 January 2027.", "You can apply until 15 January 2027 if you are a student.",
            "The deadline for proposals about climate is 15 January 2027.", "Funding is subject to contract. Deadline: 15 January 2027.",
            "Projects could start in May. The deadline is 15 January 2027.", "The final deadline is 15 January 2027.",
            "Deadline: 15 January 2027, midnight.", "Deadline: 15 January 2027 (annual)", "Deadline: 15 January 2027 (Anywhere on Earth)", "15 January 2027 is the final submission deadline.",
            "Deadline: 15 January 2027. No deadline extensions are possible.", "Deadline: 15 January 2027, no deadline extensions are possible.",
            "Deadline: 15 January 2027 (no deadline extensions are possible).", "Deadline: 15 January 2027 - no extensions are possible.",
            "Deadline: 15 January 2027 (Brussels time).", "The deadline for documents is 15 January 2027, except for the medical certificate.", "The scheme closes on 15 January 2027, and you need an offer by then.",
            "15 January 2027: Closing date for first-round applications.", "Deadline: 15 January 2027, at noon.", "Deadline: 15 January 2027, for the September intake.", "Deadline: 15 January 2027. A deadline extension is possible.",
            "Deadline: 15 January 2027. The date was confirmed by the organisers.", "Deadline: 15 January 2027. Interviews may be held in March.", "Deadline: 15 January 2027. Awards will be announced in May.",
            "Deadline: 15 January 2027 Open to: students worldwide", "Apply by 15 January 2027 to be considered.", "Apply by 15 January 2027 using the online form.", "If you would like to apply, the deadline is 15 January 2027.",
            "Deadline: 15 January 2027; results expected in March.", "Results are expected in March; the deadline is 15 January 2027.", "Deadline: 15 January 2027. Estimated awards: 20.", "Deadline: 15 January 2027. Planned start: 1 September 2027.",
            "Applications should be submitted by 15 January 2027.", "Applications submitted before 15 January 2027 will be considered.", "Deadline: 15 January 2027. Expected start date: 1 September 2027.",
            "No fee. Apply before 15 January 2027.", "The deadline has been extended. New deadline: 15 January 2027.", "Candidates who expect to graduate in 2027 should apply by 15 January 2027.",
            "The deadline has been extended to 15 January 2027.", "The next priority deadline is 15 January 2027.", "The scholarship deadline is 15 January 2027.", "Deadline: 15 January 2027 appeared first on Example.",
            "The deadline is 15 January 2027. Timeline: 15 January 2027 deadline for submitting proposals July 2027 (TBC) notification of results")])

    def test_other_dates_are_not_deadlines(self):
        self.check([(None, text) for text in (
            "", "Applications open on 15 January 2027.", "The workshop takes place on 15 January 2027.", "Rolling admissions, no deadline.",
            "The library is open until 15 January 2027.", "The exhibition closes on 15 January 2027.", "Projects must be completed by 15 January 2027.",
            "Papers published before 15 January 2027 are not eligible.", "Applicants must have received their PhD by 15 January 2027.",
            "Submit your application before the workshop on 15 January 2027.", "The deadline is soon and the conference is on 15 January 2027.",
            "Published 15 January 2027.", "Winners will be announced on 15 January 2027.", "Applicants must be 35 or younger on 15 January 2027.")])

    def test_nearest_wording_wins(self):
        self.check([("2027-01-15", text) for text in (
            "Applications open on 1 December 2026 and close on 15 January 2027.", "Apply by 15 January 2027 for a start on 1 September 2027.",
            "The deadline, originally 1 January 2027, has been extended to 15 January 2027.", "Application period: 1 December 2026 - 15 January 2027",
            "The deadline for the September 2027 intake is 15 January 2027.")])

    def test_feed_field(self):
        self.assertEqual(parse_date("Fri, 15 Jan 2027 23:59:00 +0000"), date(2027, 1, 15))
        for text in ("2027-01-15", "2027-01-15T23:59:00+01:00", "15 January 2027, 5pm Brussels time", "January 15, 2027 (Anywhere on Earth)"):
            with self.subTest(text=text): self.assertEqual(parse_date(text), date(2027, 1, 15))
        for text in ("2027-01-15 (TBC)", "approximately 2027-01-15", "2027-01-15 subject to change", "not 2027-01-15", "2027-01-15?", "expected 15 January 2027", "2027-01-15 for now", "2027-01-15, suggested by the organiser", "2027-01-15, by our estimate", "2027-01-15 (est.)"):
            with self.subTest(text=text): self.assertIsNone(parse_date(text))
        self.assertIsNone(parse_date("mid January")); self.assertIsNone(parse_date(None))

    def test_long_text_stays_fast(self):
        started = time.monotonic()
        for text in ("deadline 1 May, " * 5000, "submission proposals papers " * 3000, "January" + " " * 50000, "1 May - " * 6000, "a. A" * 12000): find_deadline(text)
        self.assertLess(time.monotonic() - started, 5)


class DeadlineScoringTests(unittest.TestCase):
    profile = ScoringProfile(deadline_window_days=30, deadline_urgency_weight=8)
    def item(self, description, extra=""): return parse_bytes(FEED.format(description, extra).encode(), "rss", strict=True)[0]

    def test_deadline_in_description_adds_urgency(self):
        item = self.item("Deadline: January 15, 2027"); row = score_item(item, self.profile, date(2027, 1, 10))
        self.assertEqual((item.deadline, item.deadline_status), ("2027-01-15", "text")); self.assertGreater(row.breakdown["deadline_urgency"], 0)

    def test_uncertain_deadline_adds_nothing(self):
        item = self.item("Deadline: 15 January"); row = score_item(item, self.profile, date(2027, 1, 10))
        self.assertEqual((item.deadline, item.deadline_status), (None, "uncertain")); self.assertEqual(row.breakdown["deadline_urgency"], 0)
        self.assertIn("deadline uncertain, no urgency boost", row.reasons)

    def test_feed_field_wins_over_text(self):
        item = self.item("Deadline: 1 March 2027", "<deadline>15 January 2027</deadline>")
        self.assertEqual((item.deadline, item.deadline_status), ("2027-01-15", "field"))

    def test_past_deadlines_can_be_hidden(self):
        item = OpportunityItem("A", "https://example.org/a", deadline="2027-01-01")
        self.assertFalse(score_item(item, self.profile, date(2027, 1, 2)).excluded)
        self.assertTrue(score_item(item, ScoringProfile(hide_past_deadlines=True), date(2027, 1, 2)).excluded)


class LabelledSentenceTests(unittest.TestCase):
    rows = json.loads(DATA.read_text(encoding="utf-8"))

    def test_set_is_large_enough_and_unique(self):
        self.assertGreaterEqual(len(self.rows), 60); self.assertEqual(len({r["text"] for r in self.rows}), len(self.rows))

    def test_measured_quality_does_not_drop(self):
        for split, precision, recall in (("development", 1.0, 1.0), ("held-out", 31/34, 31/35)):
            m = measure([r for r in self.rows if r["split"] == split])
            self.assertGreaterEqual(m["precision"], precision, split); self.assertGreaterEqual(m["recall"], recall, split)


if __name__ == "__main__": unittest.main()
