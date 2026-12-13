"""Deterministic, explainable scoring."""
from __future__ import annotations
from datetime import date
from urllib.parse import urlsplit
from typing import Iterable, List, Optional
from .models import OpportunityItem, ScoredOpportunity, ScoringProfile

def _date(value):
    if not value: return None
    try: return date.fromisoformat(str(value)[:10])
    except (ValueError, TypeError): return None

def score_item(item: OpportunityItem, profile: ScoringProfile, reference_date: Optional[date] = None) -> ScoredOpportunity:
    ref=reference_date or date.today(); blob=(item.title+" "+item.summary).lower(); reasons=[]; breakdown={}
    excluded=next((x for x in profile.excluded_keywords if x in blob), None)
    if excluded:
        return ScoredOpportunity(item, 0.0, {"excluded": 0.0}, [f"excluded keyword: {excluded}"], True)
    positive=0.0
    for key,weight in sorted(profile.keywords.items()):
        if key in blob:
            positive += weight; reasons.append(f"keyword '{key}' ({weight:g})")
    breakdown["keywords"]=positive
    negative=0.0
    for key,weight in sorted(profile.negative_keywords.items()):
        if key in blob:
            negative += weight; reasons.append(f"negative keyword '{key}' ({weight:g})")
    breakdown["negative_keywords"]=negative
    host=(urlsplit(item.url).hostname or "").lower()
    domain=max((weight for domain,weight in profile.domain_bonus.items() if host==domain or host.endswith("."+domain)), default=0.0)
    breakdown["domain_bonus"]=domain
    if domain: reasons.append(f"domain bonus ({domain:g})")
    urgency=0.0; dl=_date(item.deadline)
    if dl:
        days=(dl-ref).days; breakdown["days_to_deadline"]=float(days)
        if 0 <= days <= profile.deadline_window_days:
            urgency=profile.deadline_urgency_weight * (profile.deadline_window_days-days+1)/(profile.deadline_window_days+1)
            reasons.append(f"deadline in {days} day(s) ({urgency:g})")
        elif days < 0: reasons.append("deadline passed")
    breakdown["deadline_urgency"]=urgency
    score=round(positive+negative+domain+urgency, 2); breakdown["total"]=score
    return ScoredOpportunity(item, score, breakdown, reasons, score < profile.minimum_score)

def rank(items: Iterable[OpportunityItem], profile: ScoringProfile, reference_date: Optional[date] = None) -> List[ScoredOpportunity]:
    rows=[score_item(x,profile,reference_date) for x in items]
    return sorted(rows,key=lambda x:(x.excluded,-x.score,x.item.deadline or "9999-99-99",x.item.title.casefold(),x.item.canonical_url()))
