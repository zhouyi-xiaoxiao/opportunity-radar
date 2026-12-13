"""Digest renderers."""
from __future__ import annotations
import json
from .models import DigestReport, ScoredOpportunity

def render_json(report: DigestReport) -> str: return json.dumps(report.to_dict(), indent=2, sort_keys=True, ensure_ascii=False)
def render_markdown(report: DigestReport) -> str:
    lines=["# Opportunity digest", "", f"Generated: {report.generated_at}", ""]
    if report.errors: lines += ["## Source errors", ""] + [f"- {x}" for x in report.errors] + [""]
    if not report.items: lines += ["No matching opportunities were found.", ""]; return "\n".join(lines)
    lines += ["## Ranked opportunities", ""]
    for n,row in enumerate(report.items,1):
        i=row.item; lines += [f"### {n}. {i.title} — {row.score:g}", f"URL: {i.canonical_url()}"]
        if i.deadline: lines.append(f"Deadline: {i.deadline}")
        if i.summary: lines.append(i.summary)
        if row.reasons: lines.append("Why: " + "; ".join(row.reasons))
        lines.append("")
    return "\n".join(lines)
