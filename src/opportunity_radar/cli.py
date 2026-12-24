"""Command line interface."""
from __future__ import annotations
import argparse, json, sqlite3, sys, time
from datetime import datetime, timezone
from importlib.resources import files
from pathlib import Path
from . import __version__
from .models import DigestReport, ScoringProfile, SourceSpec
from .parsers import parse_bytes, parse_source
from .renderer import render_json, render_markdown
from .scoring import rank
from .storage import Store

EXAMPLES = ("sources.example.json", "profile.example.json")
_DEMO_RSS=b'''<rss version="2.0"><channel><title>Examples</title><item><title>Open data fellowship</title><link>https://example.org/fellowship</link><description>Research and community support.</description><deadline>2099-01-01</deadline></item><item><title>Sales promotion</title><link>https://example.org/sales</link><description>Sales only.</description></item></channel></rss>'''

def _example(name: str) -> str:
    return files(__package__).joinpath("examples", name).read_text(encoding="utf-8")

def _load(path):
    value=json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict): raise ValueError(f"{path} must hold a JSON object")
    return value
def _profile(path): return ScoringProfile.from_dict(_load(path)) if path else ScoringProfile(keywords={"research":4,"fellowship":3},negative_keywords={"sales":-8},excluded_keywords=["closed"])
def _report(store, errors=(), sources=0): return DigestReport(datetime.now(timezone.utc).isoformat(timespec="seconds"),store.list_items(),sources,list(errors))
def _write(report, args):
    text=render_json(report) if args.format=="json" else render_markdown(report)
    if args.output: Path(args.output).write_text(text+"\n",encoding="utf-8")
    else: print(text)

def cmd_demo():
    for row in rank(parse_bytes(_DEMO_RSS,"rss","demo"),_profile(None)): print(f"{row.score:g}\t{row.item.title}\t{row.item.url}")
    return 0

def cmd_init(args):
    dest=Path(args.directory)/"examples"; dest.mkdir(parents=True,exist_ok=True)
    for name in EXAMPLES:
        target=dest/name; text=_example(name)
        if target.exists() and target.read_text(encoding="utf-8")!=text and not args.force:
            print(f"kept your edited {target} (use --force to replace it)"); continue
        target.write_text(text,encoding="utf-8"); print(f"wrote {target}")
    return 0

def cmd_scan(args, store, specs, profile):
    """Read every enabled source once. Exit status 1 means at least one source failed."""
    errors=[]; new=0; wanted=set(); unwanted=[]; note=(lambda text: print(text,file=sys.stderr)) if args.verbose else (lambda text: None)
    for spec in specs:
        started=time.monotonic()
        try:
            rows=rank(parse_source(spec),profile); kept=[x for x in rows if not x.excluded]; added,_=store.upsert_many(kept); new+=added
            wanted.update(x.item.canonical_url() for x in kept); unwanted+=[x for x in rows if x.excluded]
            note(f"ok    {spec.id}: {len(rows)} entries, {len(kept)} kept, {added} new, {time.monotonic()-started:.1f}s")
        except Exception as exc:
            errors.append(f"{spec.name}: {exc}"); note(f"error {spec.id}: {type(exc).__name__}: {exc} ({spec.url})")
    # An entry kept earlier may have expired or be excluded now. It stays if any source still offers it.
    store.update_excluded(x for x in unwanted if x.item.canonical_url() not in wanted)
    if profile.hide_past_deadlines: store.hide_when_past(x.id for x in specs)
    store.record_run(len(specs),new,len(errors)); _write(_report(store,errors,len(specs)),args)
    if errors: print(f"{len(errors)} of {len(specs)} sources failed; see \"Source errors\" in the report",file=sys.stderr)
    return 1 if errors else 0

def _parser():
    ap=argparse.ArgumentParser(prog="opportunity-radar",description="Scan public opportunity sources and render an explainable digest")
    ap.add_argument("--version",action="version",version=f"%(prog)s {__version__}")
    sub=ap.add_subparsers(dest="command")
    p=sub.add_parser("init-config",help="write example configuration files"); p.add_argument("--directory",default="."); p.add_argument("--force",action="store_true",help="replace example files you have edited")
    p=sub.add_parser("scan",help="scan configured sources"); p.add_argument("--config",required=True); p.add_argument("--profile"); p.add_argument("--db",default="radar.sqlite"); p.add_argument("--output"); p.add_argument("--format",choices=["markdown","json"],default="markdown"); p.add_argument("--verbose",action="store_true",help="print one line per source, with parser errors, to standard error")
    p=sub.add_parser("list",help="list stored items"); p.add_argument("--db",default="radar.sqlite"); p.add_argument("--all",action="store_true",help="include dismissed, excluded, and expired items")
    p=sub.add_parser("dismiss",help="dismiss an item by URL or database id"); p.add_argument("identifier"); p.add_argument("--db",default="radar.sqlite")
    p=sub.add_parser("save",help="save an item by URL or database id"); p.add_argument("identifier"); p.add_argument("--db",default="radar.sqlite")
    p=sub.add_parser("digest",help="render stored items"); p.add_argument("--db",default="radar.sqlite"); p.add_argument("--format",choices=["markdown","json"],default="markdown"); p.add_argument("--output")
    p=sub.add_parser("demo",help="run an offline synthetic demonstration")
    return ap

def _run(args):
    if args.command=="demo": return cmd_demo()
    if args.command=="init-config": return cmd_init(args)
    if args.command=="scan":
        # Read both files before opening the database, so a typo leaves nothing behind.
        sources=_load(args.config).get("sources")
        if not isinstance(sources, list): raise ValueError(f"{args.config} needs a \"sources\" list")
        specs=[x for x in map(SourceSpec.from_dict, sources) if x.enabled]; profile=_profile(args.profile)
        with Store(args.db) as store: return cmd_scan(args,store,specs,profile)
    with Store(args.db) as store:
        if args.command in ("dismiss","save"): store.set_status(args.identifier,"dismissed" if args.command=="dismiss" else "saved")
        elif args.command=="list":
            for row in store.list_items(args.all): print(f"{row.score:g}\t{row.item.title}\t{row.item.url}")
        else: _write(_report(store),args)
    return 0

def main(argv=None):
    ap=_parser()
    try: args=ap.parse_args(argv)
    except SystemExit as exc: return int(exc.code or 0)
    if args.command is None: ap.print_help(); return 0
    try: return _run(args)
    except (OSError, ValueError, TypeError, AttributeError, sqlite3.Error) as exc:
        print(f"opportunity-radar: {type(exc).__name__}: {exc}",file=sys.stderr); return 2
if __name__ == "__main__": raise SystemExit(main())
