"""Deterministic, explainable scoring."""
from __future__ import annotations
from datetime import date
from functools import lru_cache
from urllib.parse import urlsplit
from typing import Iterable, List, Optional
import re
from .deadlines import UNCERTAIN, parse_date
from .models import OpportunityItem, ScoredOpportunity, ScoringProfile

# Chinese, Japanese, and Korean text has no spaces between words, so a keyword
# next to one of these characters still counts as standing on its own.
_CJK = r"\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\uf900-\ufaff"
_LETTER = r"[^\W" + _CJK + r"]"

def _date(value):
    if not value: return None
    try: return date.fromisoformat(str(value)[:10])
    except (ValueError, TypeError): return parse_date(value)

@lru_cache(maxsize=1024)
def _pattern(key: str):
    """Whole-word pattern for a keyword; ``fund*`` matches any word starting with fund."""
    key = key.strip().lower()
    prefix = key.endswith("*"); key = key.rstrip("*").strip()
    if not key: return None
    body = r"[\s\-]+".join(re.escape(part) for part in re.split(r"[\s\-]+", key) if part) or re.escape(key)
    left = r"(?<!" + _LETTER + r")" if re.match(_LETTER, key[0]) else ""
    right = r"(?!" + _LETTER + r")" if re.match(_LETTER, key[-1]) and not prefix else ""
    return re.compile(left + body + right)

def keyword_matches(key: str, text: str) -> bool:
    """True when ``key`` occurs in ``text`` as whole words, ignoring case."""
    pattern = _pattern(key)
    return bool(pattern and pattern.search(text.lower()))

def score_item(item: OpportunityItem, profile: ScoringProfile, reference_date: Optional[date] = None) -> ScoredOpportunity:
    ref=reference_date or date.today(); blob=(item.title+" "+item.summary).lower(); reasons=[]; breakdown={}
    excluded=next((x for x in profile.excluded_keywords if keyword_matches(x,blob)), None)
    if excluded:
        return ScoredOpportunity(item, 0.0, {"excluded": 0.0}, [f"excluded keyword: {excluded}"], True)
    positive=0.0
    for key,weight in sorted(profile.keywords.items()):
        if keyword_matches(key,blob):
            positive += weight; reasons.append(f"keyword '{key}' ({weight:g})")
    breakdown["keywords"]=positive
    negative=0.0
    for key,weight in sorted(profile.negative_keywords.items()):
        if keyword_matches(key,blob):
            negative += weight; reasons.append(f"negative keyword '{key}' ({weight:g})")
    breakdown["negative_keywords"]=negative
    host=(urlsplit(item.url).hostname or "").lower()
    domain=max((weight for domain,weight in profile.domain_bonus.items() if host==domain or host.endswith("."+domain)), default=0.0)
    breakdown["domain_bonus"]=domain
    if domain: reasons.append(f"domain bonus ({domain:g})")
    urgency=0.0; past=False; dl=None if item.deadline_status==UNCERTAIN else _date(item.deadline)
    if dl:
        days=(dl-ref).days; breakdown["days_to_deadline"]=float(days)
        if 0 <= days <= profile.deadline_window_days:
            urgency=profile.deadline_urgency_weight * (profile.deadline_window_days-days+1)/(profile.deadline_window_days+1)
            reasons.append(f"deadline in {days} day(s) ({round(urgency,2):g})")
        elif days < 0: past=True; reasons.append("deadline passed")
    elif item.deadline_status==UNCERTAIN: reasons.append("deadline uncertain, no urgency boost")
    breakdown["deadline_urgency"]=urgency
    score=round(positive+negative+domain+urgency, 2); breakdown["total"]=score
    hide_after=dl.isoformat() if dl and profile.hide_past_deadlines else None
    return ScoredOpportunity(item, score, breakdown, reasons, score < profile.minimum_score or (past and profile.hide_past_deadlines), hide_after)

def rank(items: Iterable[OpportunityItem], profile: ScoringProfile, reference_date: Optional[date] = None) -> List[ScoredOpportunity]:
    rows=[score_item(x,profile,reference_date) for x in items]
    return sorted(rows,key=lambda x:(x.excluded,-x.score,x.item.deadline or "9999-99-99",x.item.title.casefold(),x.item.canonical_url()))
