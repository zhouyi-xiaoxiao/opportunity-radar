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
