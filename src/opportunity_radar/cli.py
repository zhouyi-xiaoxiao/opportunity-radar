"""Command line interface."""
from __future__ import annotations
import argparse, json, sys
from datetime import datetime, timezone
from pathlib import Path
from .models import DigestReport, OpportunityItem, ScoringProfile, SourceSpec
from .parsers import parse_source
from .renderer import render_json, render_markdown
from .scoring import rank
from .storage import Store

_DEMO_RSS=b'''<rss version="2.0"><channel><title>Examples</title><item><title>Open data fellowship</title><link>https://example.org/fellowship</link><description>Research and community support.</description><deadline>2099-01-01</deadline></item><item><title>Sales promotion</title><link>https://example.org/sales</link><description>Sales only.</description></item></channel></rss>'''

def _profile(path): return ScoringProfile.from_dict(json.loads(Path(path).read_text(encoding="utf-8"))) if path else ScoringProfile(keywords={"research":4,"fellowship":3},negative_keywords={"sales":-8},excluded_keywords=["closed"])
def _report(store, errors=(), sources=0): return DigestReport(datetime.now(timezone.utc).isoformat(),store.list_items(),sources,list(errors))
def cmd_demo(_):
    from .parsers import parse_bytes
    profile=_profile(None); rows=rank(parse_bytes(_DEMO_RSS,"rss","demo"),profile)
    for row in rows: print(f"{row.score:g}\t{row.item.title}\t{row.item.url}")
    return 0

def main(argv=None):
    ap=argparse.ArgumentParser(prog="opportunity-radar",description="Scan public opportunity sources and render an explainable digest")
    sub=ap.add_subparsers(dest="command")
    p=sub.add_parser("init-config",help="write example configuration files"); p.add_argument("--directory",default=".")
    p=sub.add_parser("scan",help="scan configured sources"); p.add_argument("--config",required=True); p.add_argument("--profile"); p.add_argument("--db",default="radar.sqlite"); p.add_argument("--output"); p.add_argument("--format",choices=["markdown","json"],default="markdown")
    p=sub.add_parser("list",help="list stored items"); p.add_argument("--db",default="radar.sqlite"); p.add_argument("--all",action="store_true")
    p=sub.add_parser("dismiss",help="dismiss an item by URL or database id"); p.add_argument("identifier"); p.add_argument("--db",default="radar.sqlite")
    p=sub.add_parser("save",help="save an item by URL or database id"); p.add_argument("identifier"); p.add_argument("--db",default="radar.sqlite")
    p=sub.add_parser("digest",help="render stored items"); p.add_argument("--db",default="radar.sqlite"); p.add_argument("--format",choices=["markdown","json"],default="markdown"); p.add_argument("--output")
    p=sub.add_parser("demo",help="run an offline synthetic demonstration")
    try:
        args=ap.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code or 0)
    if args.command is None: ap.print_help(); return 0
    if args.command=="demo": return cmd_demo(args)
    if args.command=="init-config":
        dest=Path(args.directory); (dest/"examples").mkdir(parents=True,exist_ok=True)
        for name in ("sources.example.json","profile.example.json"):
            src=Path(__file__).parents[2]/"examples"/name
            (dest/"examples"/name).write_text(src.read_text(encoding="utf-8"),encoding="utf-8")
        print(f"wrote example configuration to {dest/'examples'}"); return 0
    with Store(args.db) as store:
        if args.command in ("dismiss","save"):
            store.set_status(args.identifier,"dismissed" if args.command=="dismiss" else "saved"); return 0
        if args.command=="list":
            for row in store.list_items(args.all): print(f"{row.score:g}\t{row.item.title}\t{row.item.url}")
            return 0
        if args.command=="digest":
            report=_report(store); text=render_json(report) if args.format=="json" else render_markdown(report)
            if args.output: Path(args.output).write_text(text+"\n",encoding="utf-8")
            else: print(text)
            return 0
        cfg=json.loads(Path(args.config).read_text(encoding="utf-8")); profile=_profile(args.profile); errors=[]; count=0; specs=[SourceSpec.from_dict(x) for x in cfg.get("sources",[])]
        for spec in specs:
            if not spec.enabled: continue
            try:
                scored=[x for x in rank(parse_source(spec),profile) if not x.excluded]; n,_=store.upsert_many(scored); count+=n
            except Exception as exc: errors.append(f"{spec.name}: {exc}")
        store.record_run(len(specs),count,len(errors)); report=_report(store,errors,len(specs)); text=render_json(report) if args.format=="json" else render_markdown(report)
        if args.output: Path(args.output).write_text(text+"\n",encoding="utf-8")
        else: print(text)
        return 1 if errors and count==0 else 0
if __name__ == "__main__": raise SystemExit(main())
