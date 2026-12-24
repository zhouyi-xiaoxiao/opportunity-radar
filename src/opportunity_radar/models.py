"""Typed data models for opportunity-radar."""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional
import hashlib, json

@dataclass(frozen=True)
class SourceSpec:
    id: str
    name: str
    url: str
    format: str = "auto"
    enabled: bool = True
    timeout: float = 15.0
    url_template: str = ""
    def __post_init__(self):
        if not self.id or not self.url: raise ValueError("source id and url are required")
    @classmethod
    def from_dict(cls, value: Dict[str, Any]) -> "SourceSpec":
        if not isinstance(value, dict) or not value.get("id") or not value.get("url"): raise ValueError("every source needs an id and a url")
        return cls(str(value["id"]), str(value.get("name", value["id"])), str(value["url"]), str(value.get("format", "auto")).lower(), bool(value.get("enabled", True)), float(value.get("timeout", 15.0)), str(value.get("url_template", "")))

@dataclass
class ScoringProfile:
    keywords: Dict[str, float] = field(default_factory=dict)
    negative_keywords: Dict[str, float] = field(default_factory=dict)
    excluded_keywords: List[str] = field(default_factory=list)
    domain_bonus: Dict[str, float] = field(default_factory=dict)
    deadline_window_days: int = 30
    deadline_urgency_weight: float = 8.0
    minimum_score: float = 0.0
    hide_past_deadlines: bool = False
    @classmethod
    def from_dict(cls, value: Dict[str, Any]) -> "ScoringProfile":
        return cls({str(k).lower(): float(v) for k,v in value.get("keywords", {}).items()}, {str(k).lower(): float(v) for k,v in value.get("negative_keywords", {}).items()}, [str(x).lower() for x in value.get("excluded_keywords", [])], {str(k).lower(): float(v) for k,v in value.get("domain_bonus", {}).items()}, int(value.get("deadline_window_days", 30)), float(value.get("deadline_urgency_weight", 8.0)), float(value.get("minimum_score", 0.0)), bool(value.get("hide_past_deadlines", False)))

@dataclass
class OpportunityItem:
    title: str
    url: str
    summary: str = ""
    source_id: str = ""
    published: Optional[str] = None
    deadline: Optional[str] = None
    kind: str = "opportunity"
    tags: List[str] = field(default_factory=list)
    external_id: Optional[str] = None
    deadline_status: str = ""   # "field", "text", "uncertain", or "" when no deadline was found
    deadline_text: str = ""     # the wording the deadline was read from
    def canonical_url(self) -> str:
        from .parsers import normalize_url
        return normalize_url(self.url)
    def fingerprint(self) -> str:
        value = "\x1f".join((self.title.strip().lower(), self.canonical_url(), self.summary.strip().lower()))
        return hashlib.sha256(value.encode()).hexdigest()
    def to_dict(self) -> Dict[str, Any]: return asdict(self)

@dataclass
class ScoredOpportunity:
    item: OpportunityItem
    score: float
    breakdown: Dict[str, float]
    reasons: List[str] = field(default_factory=list)
    excluded: bool = False
    hide_after: Optional[str] = None   # ISO date; reports leave the entry out once this day is over
    def to_dict(self) -> Dict[str, Any]:
        d = self.item.to_dict(); d.update(score=self.score, breakdown=self.breakdown, reasons=self.reasons, excluded=self.excluded); return d

@dataclass
class DigestReport:
    generated_at: str
    items: List[ScoredOpportunity]
    sources: int = 0
    errors: List[str] = field(default_factory=list)
    def to_dict(self) -> Dict[str, Any]: return {"generated_at": self.generated_at, "sources": self.sources, "errors": self.errors, "items": [x.to_dict() for x in self.items]}
