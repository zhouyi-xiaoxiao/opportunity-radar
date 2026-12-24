"""Find an application deadline in English free text.

The result is one of three things:

* a date, when the text ties exactly one complete calendar date to a deadline;
* "uncertain", when the text talks about a deadline but the date is incomplete,
  ambiguous (``03/04/2027``), or one of several;
* nothing, when no deadline wording is attached to a date.

Only the first case is ever scored. The date is the one written in the text: a
time or time zone next to it is accepted but not converted.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from typing import List, Optional
import re

FOUND = "text"            # a single date was read from the title or summary
GIVEN = "field"           # the feed has a deadline field holding a readable date
UNCERTAIN = "uncertain"   # deadline wording without one unambiguous date

MAX_TEXT = 20_000         # characters examined per item
MAX_DATES = 200           # dates examined per item
MAX_GAP = 120             # characters allowed between deadline wording and its date

_MONTHS = {name: n for n, names in enumerate((
    ("jan", "january"), ("feb", "february"), ("mar", "march"), ("apr", "april"), ("may",),
    ("jun", "june"), ("jul", "july"), ("aug", "august"), ("sep", "sept", "september"),
    ("oct", "october"), ("nov", "november"), ("dec", "december")), 1) for name in names}
_MONTH = r"(?:" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r")\b\.?"
_DAY = r"\d{1,2}(?:st|nd|rd|th)?"
_YEAR = r"(?:19|20)\d{2}(?!\d)"
_SEP = r"\s{0,3},?\s{0,3}"

_DATE = re.compile(
    r"(?<![\w/.-])(?:"
    r"(?P<iso>(?:19|20)\d{2}-\d{1,2}-\d{1,2})(?=\D|$)"
    r"|(?P<num>\d{1,2}[/.]\d{1,2}[/.](?:19|20)\d{2})(?!\d)"
    r"|(?P<d1>" + _DAY + r")\s{1,3}(?:of\s{1,3})?(?P<m1>" + _MONTH + r")(?:" + _SEP + r"(?P<y1>" + _YEAR + r"))?"
    r"|(?P<m2>" + _MONTH + r")\s{0,3}(?P<d2>" + _DAY + r")(?![\d:])(?:" + _SEP + r"(?P<y2>" + _YEAR + r"))?"
    r"|(?P<m3>" + _MONTH + r")\s{1,3}(?P<y3>" + _YEAR + r")"
    r")", re.I)

_ACTION = (r"apply|applying|applications?|nominate|nominations?|submit|submitted|submissions?|proposals?|abstracts?|papers?"
           r"|expressions?\s+of\s+interest|entries|register")

# Wording that ties a date to a deadline whatever the rest of the sentence says.
_CUE = re.compile(
    r"\b(?:deadlines?|last\s+(?:date|day)|due\s+(?:date|by|on|before)|(?:is|are|was|were|" + _ACTION + r")\s+due(?!\s+to\b)|target\s+date|closing\s+date"
    r"|application\s+(?:period|window)|submission\s+(?:period|window))\b", re.I)

# "by 1 May", "closes 1 May", "open until 1 May" count only when the words just
# before them are about applying. A library can be open until 1 May too.
_LIMIT = re.compile(
    r"\b(?:(?P<by>by|before|until|till|no\s+later\s+than|on\s+or\s+before)"
    r"|(?:open|accepted|extended)\s+(?:until|till|through|to)|clos(?:es?|ed|ing)(?:\s+(?:on|at|by))?)(?=[\s:(])", re.I)
_APPLYING = re.compile(r"\b(?:" + _ACTION + r")\b", re.I)
_SUBJECT = re.compile(r"\b(?:" + _ACTION + r"|deadlines?|calls?|rounds?|competitions?|funding|grants?|scholarships?|fellowships?|awards?|prizes?|schemes?)\b", re.I)
_DONE = re.compile(r"\b(?:published|reviewed|evaluated|funded|awarded|selected|notified|told|announced|presented|keep)\b", re.I)
# Words that may stand between "by" and the date itself.
_FILLER = re.compile(
    r"(?:[\s,:(]|\d{1,2}[:.]\d{2}|\d{1,2}\s?(?:am|pm)|\b(?:the|end|of|on|at|midnight|noon|am|pm|latest|time|(?:mon|tues|wednes|thurs|fri|satur|sun)day"
    r"|mon|tue|wed|thu|fri|sat|sun|gmt|utc|bst|cet|cest|est|edt|pst|pdt|et|pt|aoe)\b\.?|\))*", re.I)

# Wording that ties a date to something other than the end of the window.
_OTHER = re.compile(
    r"\b(?:open(?:s|ed|ing)?\s+(?:on|from|in|since)|opens|opened|launch(?:es|ed)?|start(?:s|ing|ed)?|begin(?:s|ning)?|began"
    r"|event|held|takes?\s+place|took\s+place|scheduled|notif\w+|told|announced|results?|published|posted|updated"
    r"|born|years?\s+old|or\s+younger|or\s+older|after|since|from|no\s+earlier\s+than|between|early\s+bird"
    r"|and\s+the\s+\w+\s+(?:is|are|will|runs))\b", re.I)

_RANGE = re.compile(r"\s{0,3}(?:-|–|—|to|until|through)\s{0,3}", re.I)
_LEFT_DAY = re.compile(r"\d\s{0,3}(?:-|–|—|to)\s{0,3}$", re.I)
_LIST = re.compile(r"\s{0,3}(?:,|;|/|or|and|,\s{0,3}and|,\s{0,3}or)\s{0,3}", re.I)
_EXTENDED = re.compile(r"\bextended\s+(?:until|till|through|to)\s*$", re.I)
_PERIOD = re.compile(
    r"\b(?:(?:application|submission)\s+(?:period|window)|accept\w*\s+(?:applications|proposals|submissions)\s+from"
    r"|(?:applications|proposals|submissions)\s+(?:are\s+)?(?:open|accepted)\s+from)\b", re.I)
_SEVERAL = re.compile(r"\bdeadlines\b", re.I)
_ANOTHER = re.compile(r"\s{0,3}(?:for\b[^,.;()]{0,60}?)?\s{0,3}(?:\(|,?\s{0,3}\b(?:and|or)\b|[;,/]?\s{0,3}(?:stage|round|phase|cycle|step)\b)", re.I)
_SENTENCE = re.compile(r"(?<=[a-z\d)\]][.!?])\s+(?=[A-Z])|[\r\n]+")
# Wording that denies or hedges a date. What counts depends on where it stands:
# "not" before a date denies it, while "late entries will not be read" after it does not.
_UNSETTLED = (r"tb[acd]|to\s+be\s+(?:confirmed|announced|decided|determined|advised|agreed|finali[sz]ed|fixed|set|settled|verified|approved)|unconfirmed|tentative(?:ly)?|provisional(?:ly)?|perhaps|maybe"
              r"|possibl[ey]|probabl[ey]|presumably|unofficial|rumou?red|pending|awaiting|preliminary|indicative|draft|under\s+(?:review|discussion|consideration|negotiation)|(?:if|once|until|when|unless)\s+(?:\w+\s+)?(?:confirmed|approved|announced|changed)"
              r"|subject\s+to\s+(?:\w+\s+)?(?:change|confirmation|approval|revision|review)")
_NOT_FINAL = (r"(?:not|n't|yet\s+to\s+be|never)\s+(?:been\s+)?(?:yet\s+)?(?:been\s+)?(?:final(?:i[sz]ed)?|fixed|confirmed|set|certain|sure|official|definite|definitive|guaranteed|settled|decided|announced)"
              r"|(?:may|might|could|can|will|likely\s+to)\s+(?:still\s+|yet\s+|well\s+)?(?:change|move|shift|vary|differ|be\s+(?:changed|moved|revised|adjusted|different|updated))")
# Broader wording that only counts next to a deadline date, never in the rest of the text.
_UNSURE = (_UNSETTLED + r"|" + _NOT_FINAL + r"|for\s+(?:now|the\s+(?:time\s+being|moment|present))|for\s+(?:\w+\s+)?(?:planning|guidance|illustration|reference|discussion|orientation)"
           r"|in\s+(?:principle|theory)|(?:suggest|estimat|guess|assum|speculat|approximat)\w*|projected|proposed|planned|intended|hoped|hopefully|expected\s+(?:date|deadline)|notional|placeholder"
           r"|open\s+to\s+(?:\w+\s+)?(?:change|revision|review|discussion|negotiation|adjustment|debate)|(?:may|might|could|can|will|likely\s+to)\s+(?:still\s+|yet\s+|well\s+|also\s+)?(?:slip|be\s+(?:postponed|delayed|brought\s+forward|extended|rescheduled|amended|altered))"
           r"|not\s+(?:\w+\s+){0,2}(?:confirmed|final|fixed|certain|agreed|approved|binding|official|published)|yet\s+to\s+be\s+\w+|(?:alleged|reported|apparent|supposed)ly|as\s+far\s+as|working\s+(?:date|deadline|assumption)"
           r"|(?:another|different|new|revised|later|earlier)\s+(?:date|day|deadline)\s+(?:is|may|might|could|will)|last\s+year(?:'s)?|unless|don't\s+know|do\s+not\s+know|no\s+guarantee|nothing\s+(?:is|has)|with\s+(?:caveats|reservations)|(?:we|they|organi[sz]ers?)\s+(?:may|might|could)|(?:we|they)\s+hope|to\s+be\s+(?:reviewed|reconsidered|checked|verified)|interim|conditional|in\s+all\s+likelihood|uncertain\w*|unverified|presumed|pencill?ed|aspirational|if\s+(?:all|funding|the|everything|things|there)|(?:we|I)\s+(?:hope|think|believe|understand)"
           r"|provided\s+(?:that|the)|at\s+the\s+time\s+of\s+writing|rumou?rs?|with\s+luck|used\s+to\s+be|supposed")
# A date that was given up, or replaced by one the text does not state.
_GIVEN_UP = (r"cancel\w*|withdrawn|postponed|suspended|abandoned|superseded|no\s+longer|(?:has|have|had|was|were|been|is|now)\s+(?:been\s+)?(?:moved|extended|changed|revised|pushed\s+back|brought\s+forward)")
_AFTER_DATE = re.compile(r"\b(?:" + _UNSURE + r"|" + _GIVEN_UP + r")\b", re.I)
# "The deadline is thought to be ...", "was wrongly given as ...", "had been ..."
_LINK = re.compile(r"\b(?:to\s+be|as|been(?!\s+(?:extended|moved|set|changed|fixed|confirmed|brought|pushed)\b)|wrongly|mistakenly|(?:confirmed|announced|published|decided|communicated)\s+(?:on|by|in|after|before|around))\b", re.I)
# Wording between "deadline" and its date, or earlier in the same clause.
_BEFORE_DATE = re.compile(r"\b(?:" + _UNSURE + r"|should\s+(?:fall|be)(?!\s+(?:submitted|received|sent|made|uploaded|e?mailed|completed|returned|addressed)\b)|would(?!\s+(?:like|you))|last\s+year|previously|formerly|originally|considering\s+an?|aim(?:s|ing)?|talks?\s+of|thought|said|website\s+gives)\b", re.I)
# These cast doubt from anywhere in the sentence with the date, or from the one before or
# after it, whatever punctuation stands between ...
_LOOSE = r"(?:un)?likely|expect(?:s|ed)?|anticipat\w+|forecast\w*|tentative|provisional|indicative|estimated?|planned|plan(?:s)?\s+to|proposed|intend(?:s|ed)?|hop(?:e|es|ed|ing)\s+to|projected"
_IN_SENTENCE = re.compile(
    r"\b(?:" + _UNSURE + r"|" + _LOOSE + r"|target\s+(?:deadline|date\s*[)\]])|deadline\s*[(\[]\s*target|(?:previous|former|past|old)\s+(?:\w+\s+)?(?:call|round|deadline|date|edition|cycle)|last\s+(?:call|round|edition|cycle)|original\s+(?:\w+\s+)?(?:deadline|date)|reserves?\s+the\s+right|previous\s+years?|var(?:y|ies)|pre-announcement"
    r"|(?:may|might|could|should|would)\s+(?:\w+\s+)?(?:open|close|end|launch|be\s+(?:open|due)))\b|\b(?-i:[Ee]st)\b|\bapprox\b|\b(?:ca|appr)\b|\+\s?/\s?-|\bw/c\b|[~\u2248\u00b1]", re.I)
# ... unless they are about something else: "results expected in March", "planned start".
_THINGS = r"start(?!-?\s?up)\w*|budgets?|funding|awards?|duration|salary|value|amount|projects?|research|costs?|numbers?|length|results?|notifications?|decisions?|outcomes?|impact|publication|work|activities|topics?|stud(?:y|ies)|interviews?|winners?"
_ELSEWHERE = re.compile(
    r"\b(?:" + _THINGS + r"|applicants?|candidates?|students?|you|who)\b[^.;:,()\d]{0,40}?\b(?:" + _LOOSE + r")\b|\b(?:" + _LOOSE + r")\s+(?:\w+\s+)?(?:" + _THINGS + r")\b", re.I)
# A phrase about the call or its dates is never "something else": "tentative project timeline",
# "expected that funding applications will close on ...".
_THE_CALL = re.compile(
    r"\b(?:calls?|appl(?:y|ications?)|proposals?|submi\w+|nominations?|entries|papers?|abstracts?|rounds?|competitions?|schemes?|opportunit(?:y|ies)|deadlines?|clos\w+|due|dates|(?<!start\s)(?<!decision\s)(?<!award\s)date|timelines?|timetables?|schedules?|calendars?|windows?|periods?)\b", re.I)
# "No applications before 1 May", "closed until 1 May": the date is when it opens.
_NOT_BEFORE = re.compile(r"\b(?:no|not|cannot|\w{2,6}n't|never|closed|unable|paused|suspended|on\s+hold|wait)\b[^.;:,]{0,80}\b(?:before|until|till)\s+(?:\w+\s+)?$", re.I)
# "Applications submitted before 1 May will not be considered": too early, not too late.
_BEFORE = re.compile(r"\bbefore\s+(?:\w+\s+)?$", re.I)
_TOO_EARLY = re.compile(r"\s+(?:(?:will|can)\s+(?:not\b|be\s+(?:rejected|returned|ignored))|cannot\b|can't\b|won't\b)", re.I)
# "Deadline: week of 11 May", "11 or 15 January 2027"
_LOOSE_DAY = re.compile(r"\bweek\s+(?:of|commencing|beginning|starting)\s+$|\b(?:early|mid|late)[\s-]+$|\d\s+(?:or|and|&)\s+$", re.I)
_NEXT = re.compile(r"\b(?:previous\s+years?|" + _UNSURE + r"|" + _LOOSE + r"|" + _GIVEN_UP + r"|(?:will|to)\s+(?:be\s+)?(?:announced|confirmed|published|follow)|(?:will|shall)\s+(?:confirm|announce)|(?:not|un)\s?sure|check\s+(?:back|again|the\s+(?:date|deadline|website|web\s+site|page))|reserves?\s+the\s+right)\b", re.I)
_DOUBT = re.compile(
    r"\b(?:" + _UNSETTLED + r"|not|never|may\s+be|might|could|likely|expected|estimated|anticipated|proposed|planned|approx(?:imately|imate)?|roughly|circa|unclear|unknown)\b"
    r"|n't\b|\b(?:about|around|near|c\.)\s*$|\?", re.I)
_DOUBT_AFTER = re.compile(
    r"\b(?:" + _UNSETTLED + r"|" + _NOT_FINAL + r"|(?:final|exact|confirmed|official|actual)\s+(?:\w+\s+){0,2}(?:will|to)\s+(?:be|follow)"
    r"|at\s+the\s+earliest|or\s+(?:thereabouts|so|later)|approx(?:imately|imate)?|roughly|we\s+(?:think|believe|expect)|unclear|unsure)\b", re.I)
_DOUBT_NEXT = re.compile(r"(?:\s{0,3}(?:(?:is|was)\s+)?(?:(?:the|a|an|our)\s+)?(?:\w+\s+){0,2}(?:deadline|closing\s+date)\b)?\s{0,3}(?:\?|[(\[,:–—-]{0,2}\s{0,3}(?:estimated|estimate|expected|proposed|planned|likely|guess)\b)", re.I)
_DOUBT_BEFORE = re.compile(
    r"\b(?:no|without|not\s+(?:a|the|yet))\s+(?:\w+\s+)?$"
    r"|\b(?:suggested|target|aspirational|hoped-for|hoped|intended|projected|assumed|working|internal|notional|nominal|placeholder|hypothetical|theoretical|guessed|example|sample|last\s+year's)\s+(?:\w+\s+){0,2}$"
    r"|\b(?:" + _UNSETTLED + r"|expected|estimated|anticipated|approximate|likely|proposed|planned|previous|former|old)\s+(?:\w+\s+){0,2}$"
    r"|\b(?:perhaps|maybe|possibly|probably|presumably|we\s+(?:think|believe|expect|guess)|(?:not|un)\s?sure|(?:if|once|until)\s+(?:confirmed|approved))\b[^.;!?]*$", re.I)
# "Dates are subject to change" elsewhere in the text casts doubt on the date found.
# "A deadline extension is possible" does not.
_DOUBT_ANYWHERE = re.compile(
    r"\b(?:dates?|deadlines?)\b(?!\s+extension)[^.;!?\n\d]{0,40}?\b(?!possibl|probabl)(?:" + _UNSETTLED + r"|" + _NOT_FINAL + r")\b", re.I)
# "Provisional timetable." right before the sentence with the date.
_DRAFT_HEADING = re.compile(
    r"\b(?:provisional|tentative|indicative|draft|preliminary|proposed|estimated|approximate)\s+(?:\w+\s+)?(?:call|version|timeline|timetable|schedule|calendar|dates|deadlines)\b"
    r"|\b(?:dates|timeline|timetable|schedule|calendar)\s{0,3}[(\[,:\u2013-]\s{0,3}(?:" + _UNSETTLED + r"|" + _LOOSE + r"|suggested|approximate)\b", re.I)
_PREVIOUS = re.compile(r"\b(?:" + _UNSETTLED + r"|" + _NOT_FINAL + r"|" + _LOOSE + r"|estimates|suggested|approximate|for\s+(?:guidance|planning))\b|\b(?-i:[Ee]st)\b", re.I)
# The sentence after the one with the date: "TBC.", "This may still move."
_ABOUT_DATE = re.compile(r"\W{0,3}(?:(?:this|that|it|these|please\s+note|note|(?:the|all|exact|final|actual)\s+(?:\w+\s+)?(?:date|deadline|day|timetable|schedule)s?|dates?|deadlines?)\b)", re.I)
# No list of doubtful words is complete. So a short remark that closes the sentence
# after a date ("..., awaiting sign-off.") must start like something known to be harmless.
_REMARK = re.compile(r"\s{0,3}(?:,|\(|\[|:|–|—|-)\s{0,3}([^.;!?()\[\]\n]{2,120})[)\]]?\s{0,3}(?:[.;!]|$)")
# The same without punctuation: "15 January 2027 as things stand". A capital letter
# usually starts the next label in a feed ("15 January 2027 Open to: students").
_TAIL = re.compile(r"\s{1,3}(?=[a-z]|I\s)([^.;!?()\[\]\n]{2,120})(?:[.;!?(\[\n]|$)")
_CLOCK = (r"(?:\d|a\.?m\b|p\.?m\b|(?:noon|midday|midnight|morning|evening|cob|eob|close\s+of\s+business|end\s+of\s+(?:the\s+)?day|gmt|utc|bst|cet|cest|est|edt|cst|pst|pdt|et|pt|ist|sast|cat|wat|eat|aoe"
          r"|anywhere\s+on\s+earth|(?:mon|tues|wednes|thurs|fri|satur|sun)day|local\s+time|brussels|\w+\s+time)\b)")
_HARMLESS = re.compile(
    r"(?:(?:and|the|all|at|by|before|until|in)\s+){0,3}(?:" + _CLOCK
    + r"|(?:annual(?:ly)?|yearly|every\s+year|sharp|firm|final|strict(?:ly)?|hard|extended|confirmed|new|updated)\s*$"
    r"|no\s+(?:exceptions?|later|late|further|(?:deadline\s+)?extensions?)\b|(?:not|nor)\s+(?:later|after|extendable|negotiable)\b"
    r"|(?:late|results?|notifications?|applications?|submissions?|proposals?|apply|submit|open\s+to|online|via|through|rolling|read\s+more|except|deadline|closing\s+date|(?:round|stage|phase)\s+\w+\s+opens)\b"
    r"|and\s+(?:the|you|we|all|an?)\s+\w+\s+\w+"
    r"|for\s+(?!now\b)|(?:with|after|when)\s+(?:results?|notifications?|interviews?|awards?|decisions?|which|an?\s+(?:new|next))\b)"
    r"|.*(?:\.\.\.|…)", re.I)
# Without punctuation the sentence itself may go on: "15 January 2027 and will not be extended".
_GOES_ON = re.compile(r"(?:and|or\s+(?:you|your|they|it)|to|for|if\s+(?:you|your|they|applying|applicants?)|will\s+(?:not\s+)?be|is|was|in|on\s+(?:the|this|our)|with|using|via|through|appeared\s+first\s+on|deadline|application|submission)\b", re.I)
# "No extensions are possible" settles the date; "possible" in it is not a doubt.
_NO_EXTENSION = re.compile(r"\bno\s+(?:\w+\s+)?extensions?\b[^.;!?]*", re.I)
# What a feed's own deadline field may hold besides the date.
_FIELD = re.compile(
    r"(?:[\s,:;()/.+T-]|\d{1,2}:\d{2}(?::\d{2}(?:\.\d+)?)?Z?|\d{1,4}|[ap]\.?m\b|(?:mon|tue|wed|thu|fri|sat|sun|(?:mon|tues|wednes|thurs|fri|satur|sun)day|noon|midday|midnight|utc|gmt|bst|cet|cest|est|edt|cst|cdt|mst|mdt|pst|pdt|et|pt|aoe"
    r"|anywhere\s+on\s+earth|(?:\w+\s+)?(?:local\s+)?time|deadline|closing\s+date|due|closes?|by|on|at|before|until|the|of|application|submission|final|extended)\b)*", re.I)
_KIND = re.compile(
    r"\s{0,3}(?:is|was)\s+(?:the|our|a|an)\s+((?:[\w-]+\s+){0,3}?)(?:deadline|closing\s+date)\b", re.I)
# "The hoped-for deadline": a lower-case word in front of "deadline" must be a known kind.
_MODIFIER = re.compile(r"\b(?:[Tt]he|[Oo]ur|[Aa]n?)\s+(?:next\s+|new\s+)?([a-z][\w-]*\s+)$")
_KNOWN_KIND = re.compile(
    r"(?:(?:application|admissions?|submission|proposal|abstract|paper|nomination|entry|registration|full|first|next|last|new|final|firm|hard|strict|official|absolute|extended|confirmed|general|online|cfp|grant|funding|call|only|fellowship|scholarship|award|prize|programme|program|competition|conference|workshop|upload|priority|early|second|third|original|annual|regular|standard|main|stated|published|internship|project|programmes|phd|studentship)\s+)*", re.I)
_NO_LIMIT = re.compile(r"\b(?:not\s+(?:\w+\s+){0,3}|(?:may|might|could|should|would|due\s+to|were\s+to|was\s+to|expected\s+to|likely\s+to|probably|possibly|perhaps|tentatively|provisionally)\s+)$", re.I)
# "15 January 2027 deadline", but not "Posted 1 May 2027 Deadline: 1 June 2027"
_DATE_FIRST = re.compile(
    r"\s{0,3}(?:(?:application|submission|proposal|abstract|paper|nomination|entry|final|cfp)\s+){0,2}(?:deadline|closing\s+date)\b(?!\s{0,3}[:–—-])", re.I)
_VARIES = re.compile(r"\b(?:mostly|usually|typically|varies|vary|each\s+year|every\s+year|expected\s+to)\b", re.I)


@dataclass(frozen=True)
class Deadline:
    """``date`` is set only when ``status`` is not "uncertain"."""
    status: str
    date: Optional[date]
    text: str


@dataclass(frozen=True)
class _Date:
    start: int
    end: int
    value: Optional[date]     # None when the year or day is missing or ambiguous
    month_only: bool = False


def _make(year, month, day) -> Optional[date]:
    try:
        return date(int(year), int(month), int(day))
    except ValueError:
        return None


def _dates(text: str) -> List[_Date]:
    out: List[_Date] = []
    for m in _DATE.finditer(text):
        value = None
        if m["iso"]:
            value = _make(*m["iso"].split("-"))
        elif m["num"]:
            a, b, year = re.split(r"[/.]", m["num"])
            if int(a) > 12: value = _make(year, b, a)
            elif int(b) > 12: value = _make(year, a, b)
            elif a == b: value = _make(year, a, b)
        else:
            for d, mon, y in (("d1", "m1", "y1"), ("d2", "m2", "y2")):
                if m[d] and m[y]:
                    value = _make(m[y], _MONTHS[m[mon].rstrip(".").lower()], re.match(r"\d+", m[d]).group())
        out.append(_Date(m.start(), m.end(), value, bool(m["m3"])))
        if len(out) >= MAX_DATES: break
    return out


def parse_date(value) -> Optional[date]:
    """Read a complete, unhedged date from a feed's own deadline field, or return None."""
    text = str(value or "").strip()[:200]
    found = _dates(text)
    if re.search(r"\b[Ee]st\b", text): return None   # "est." for estimated, not the time zone EST
    if len(found) == 1 and not _FIELD.fullmatch(text[:found[0].start] + " " + text[found[0].end:]): return None
    if len(found) != 1 or _DOUBT.search(text) or _DOUBT_AFTER.search(text) or _DOUBT_NEXT.match(text, found[0].end): return None
    return found[0].value


def _sentences(text: str):
    start = 0
    for m in _SENTENCE.finditer(text):
        if m.start() > start: yield text[start:m.start()]
        start = m.end()
    if start < len(text): yield text[start:]


def _limits(sentence: str):
    """Ends of the "by", "until", and "closes" wordings that are about applying."""
    for m in _LIMIT.finditer(sentence):
        before = re.split(r"[.;:!?]", sentence[max(0, m.start()-90):m.start()])[-1]
        about = None
        for about in (_APPLYING if m["by"] else _SUBJECT).finditer(before): pass
        starts_sentence = not m["by"] and not re.search(r"\w", before)
        if starts_sentence or (about and not _DONE.search(before[about.end():])): yield m


def _hedged(text: str) -> bool:
    """True when ``text`` has a doubt word that is not clearly about something other than the call."""
    def drop(m):
        rest = re.match(r"[^\s.;:,()]{0,30}(?:\s+[^\s.;:,()]{1,30}){0,4}", text[m.end():m.end()+130])[0]
        return m[0] if _THE_CALL.search(m[0]) or _THE_CALL.search(rest) else ""
    return bool(_IN_SENTENCE.search(_ELSEWHERE.sub(drop, text)))


def _doubtful(sentence: str, item: _Date, marks) -> bool:
    """True when the wording around a deadline date denies it or hedges it."""
    before_date = sentence[max(0, item.start-400):item.start]
    after = _DATE.split(sentence[item.end:item.end+250], maxsplit=1)[0]
    if _hedged(before_date) or _hedged(_NO_EXTENSION.sub("", after)): return True
    if _NOT_BEFORE.search(before_date) or (_BEFORE.search(before_date) and _TOO_EARLY.match(after)) or _LOOSE_DAY.search(before_date): return True
    after = _NO_EXTENSION.sub("", after)
    if _DOUBT_NEXT.match(after) or _DOUBT_AFTER.search(after) or _AFTER_DATE.search(after) or re.match(r"\W{0,5}\?", after): return True
    kind = _KIND.match(sentence, item.end)
    if kind and not _KNOWN_KIND.fullmatch(kind[1]): return True
    rest = kind.end() if kind else item.end
    remark = _REMARK.match(sentence, rest)
    if remark and not _HARMLESS.match(remark[1]): return True
    tail = _TAIL.match(sentence, rest)
    if tail and not (_HARMLESS.match(tail[1]) or _GOES_ON.match(tail[1])): return True
    left = [m for m in marks if m[1] and m[0] <= item.start]
    if not left: return bool(_DOUBT.search(sentence[max(0, item.start-60):item.start]))
    end, _, kind, start = left[-1]
    before = sentence[max(0, start-60):start]
    clause = re.split(r"[.;:!?|\n]", _DATE.split(sentence[max(0, start-120):start])[-1])[-1]
    if _BEFORE_DATE.search(clause) or _BEFORE_DATE.search(sentence[end:item.start]) or (kind == "cue" and _LINK.search(sentence[end:item.start])): return True
    modifier = _MODIFIER.search(clause)
    if kind == "cue" and modifier and not _KNOWN_KIND.fullmatch(modifier[1]): return True
    return bool(_DOUBT.search(sentence[end:item.start]) or _DOUBT_BEFORE.search(before) or (kind == "limit" and _NO_LIMIT.search(before)))


def _previous_doubts(sentence: str) -> bool:
    """True for "Provisional." or "Please note all dates are estimates." right before the sentence with the date."""
    about_date = len(sentence.split()) <= 5 or re.search(r"\b(?:date|deadline|timeline|timetable)s?\b", sentence[-200:], re.I)
    return bool(about_date and not re.search(r"\bextensions?\b", sentence, re.I) and _PREVIOUS.search(sentence[-200:]))


def _next_doubts(sentence: str) -> bool:
    """True for "TBC." or "This may still move." right after the sentence with the date."""
    if re.search(r"\bextensions?\b", sentence, re.I): return False   # the date itself stands
    words = len(sentence.split())
    about_date = _ABOUT_DATE.match(sentence) or words <= 5 or (words <= 12 and re.search(r"\b(?:dates?|deadlines?|call|this|it)\b", sentence, re.I))
    return bool(about_date and _NEXT.search(_ELSEWHERE.sub("", sentence[:200])))


def _in_sentence(sentence: str) -> List[_Date]:
    """Dates in this sentence that its wording marks as a deadline."""
    dates = _dates(sentence)
    # "The deadline for the September 2027 intake is 1 February 2027"
    dates = [d for d in dates if not d.month_only] or dates
    if not dates: return []
    marks = [(m.end(), True, "cue", m.start()) for m in _CUE.finditer(sentence)] + [(m.end(), True, "limit", m.start()) for m in _limits(sentence)]
    marks += [(m.end(), False, "other", m.start()) for m in _OTHER.finditer(sentence)]
    marks.sort(key=lambda x: x[0])
    hits: List[_Date] = []
    previous_hit = False
    for n, item in enumerate(dates):
        gap = sentence[dates[n-1].end:item.start] if n else ""
        joined = bool(n) and bool(_LIST.fullmatch(gap))
        ranged = bool(n) and bool(_RANGE.fullmatch(gap))
        left = [x for x in marks if x[0] <= item.start and (n == 0 or x[0] > dates[n-1].start)]
        is_deadline = False
        if ranged:
            # "January 18 - February 2, 2027": the window ends on the second date.
            before = sentence[:dates[n-1].start]
            if _PERIOD.search(before) and not _OTHER.search(before[_PERIOD.search(before).end():]):
                if previous_hit: hits.pop()
                is_deadline = True
            elif previous_hit: is_deadline = True
        elif left:
            is_deadline = left[-1][1] and item.start - left[-1][0] <= MAX_GAP and ";" not in sentence[left[-1][0]:item.start]
            if is_deadline and left[-1][2] == "limit": is_deadline = bool(_FILLER.fullmatch(sentence, left[-1][0], item.start))
            if is_deadline and _EXTENDED.search(sentence[:item.start]): hits = []
        elif previous_hit:
            # "15 January and 15 July", "31 January for Semester 1 and 4 July for Semester 2"
            is_deadline = joined or bool(_ANOTHER.match(gap)) or bool(_SEVERAL.search(sentence))
        if not is_deadline and not ranged:
            # "9 September 2026: deadline for submitting proposals"
            tail = sentence[item.end:item.end+40]
            if re.match(r"\s{0,3}(?:[:(–—-]|is|was)\s{0,3}(?:[\w-]+\s+){0,3}(?:deadline|closing\s+date)\b", tail, re.I): is_deadline = True
            first = None if left else _DATE_FIRST.match(sentence, item.end)
            if first:
                rest = sentence[first.end():dates[n+1].start] if n+1 < len(dates) else "."
                is_deadline = bool(re.search(r"[.;,()]", rest))
        if is_deadline and not ranged and item.value is not None and _LEFT_DAY.search(sentence[max(0, item.start-8):item.start]):
            item = _Date(item.start, item.end, None)
        if is_deadline and item.value is not None and _doubtful(sentence, item, marks): item = _Date(item.start, item.end, None)
        if is_deadline: hits.append(item)
        previous_hit = is_deadline
    if hits and _VARIES.search(sentence): return [_Date(h.start, h.end, None) for h in hits]
    return hits


def _snippet(sentence: str, hits: List[_Date]) -> str:
    start = max(0, hits[0].start - 60); end = min(len(sentence), hits[-1].end + 30)
    text = re.sub(r"\s+", " ", sentence[start:end]).strip()
    return ("..." if start else "") + text[:200] + ("..." if end < len(sentence) or len(text) > 200 else "")


def find_deadline(text: str) -> Optional[Deadline]:
    """Return the deadline stated in ``text``, an uncertain result, or None."""
    text = str(text or "")[:MAX_TEXT].replace("\u2019", "'")
    values = set(); incomplete = False; snippet = ""
    sentences = list(_sentences(text))
    for n, sentence in enumerate(sentences):
        hits = _in_sentence(sentence)
        if not hits: continue
        if n+1 < len(sentences) and _next_doubts(sentences[n+1]): incomplete = True
        # A draft timetable that repeats a date already stated firmly changes nothing.
        repeated = all(hit.value in values for hit in hits)
        if n and not repeated and (_previous_doubts(sentences[n-1]) or _DRAFT_HEADING.search(" ".join(sentences[max(0, n-4):n])[-200:])): incomplete = True
        if not snippet: snippet = _snippet(sentence, hits)
        for hit in hits:
            if hit.value is None: incomplete = True
            else: values.add(hit.value)
    if not snippet: return None
    if len(values) == 1 and not incomplete and not _DOUBT_ANYWHERE.search(text): return Deadline(FOUND, values.pop(), snippet)
    return Deadline(UNCERTAIN, None, snippet)
