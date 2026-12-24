"""Digest renderers."""
from __future__ import annotations
import json
from .deadlines import FOUND, UNCERTAIN
from .models import DigestReport, OpportunityItem

SUMMARY_CHARS = 300

def _deadline_line(item: OpportunityItem) -> str:
    if item.deadline_status == UNCERTAIN: return f'Deadline: uncertain, check the page (text: "{item.deadline_text}")'
    if not item.deadline: return ""
    return f"Deadline: {item.deadline}" + (f' (read from "{item.deadline_text}")' if item.deadline_status == FOUND else "")

def _shorten(text: str) -> str:
    return text if len(text) <= SUMMARY_CHARS else text[:SUMMARY_CHARS].rsplit(" ", 1)[0] + " ..."

def render_json(report: DigestReport) -> str: return json.dumps(report.to_dict(), indent=2, sort_keys=True, ensure_ascii=False)
def render_markdown(report: DigestReport) -> str:
    lines=["# Opportunity digest", "", f"Generated: {report.generated_at}", ""]
    if report.sources: lines += [f"Sources read: {max(0, report.sources-len(report.errors))} of {report.sources}", ""]
    if report.errors: lines += ["## Source errors", ""] + [f"- {x}" for x in report.errors] + [""]
    if not report.items: lines += ["No matching opportunities were found.", ""]; return "\n".join(lines)
    lines += ["## Ranked opportunities", ""]
    for n,row in enumerate(report.items,1):
        i=row.item; lines += [f"### {n}. {i.title} — {row.score:g}", "", f"- URL: {i.canonical_url()}"]
        if i.source_id: lines.append(f"- Source: {i.source_id}")
        deadline=_deadline_line(i)
        if deadline: lines.append("- " + deadline)
        if row.reasons: lines.append("- Why: " + "; ".join(row.reasons))
        if i.summary: lines += ["", _shorten(i.summary)]
        lines.append("")
    return "\n".join(lines)
