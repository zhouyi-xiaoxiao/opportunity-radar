# opportunity-radar

`opportunity-radar` scans public RSS, Atom, JSON-feed, and simple HTML link-list sources, then produces a ranked Markdown or JSON digest. It is designed for researchers, engineers, community organizers, and small teams who want an auditable shortlist of grants, fellowships, challenges, calls, and RFPs.

## Quickstart

Requires Python 3.9 or newer. Runtime dependencies are Python's standard library only.

```bash
python -m pip install .
opportunity-radar init-config --directory .
opportunity-radar demo
opportunity-radar scan --config examples/sources.example.json --profile examples/profile.example.json --db radar.sqlite --output digest.md
opportunity-radar list --db radar.sqlite
opportunity-radar digest --db radar.sqlite --format json
```

`demo` uses an in-memory synthetic feed and makes no network request. A scan accepts local `file://` URLs, which makes fixture testing and offline use straightforward.

## Scoring

Every item receives a deterministic score from a profile. Positive keyword weights are added for matches in the title and summary. Negative keyword weights reduce the score. An optional domain bonus rewards trusted source domains. A deadline inside the configured window receives an urgency boost, with nearer dates receiving a larger share. Excluded keywords filter an item before ranking. The digest includes each component and the matching reasons, so a reader can inspect every decision.

## Source formats

Sources declare `rss`, `atom`, `json`, or `html`. JSON accepts JSON Feed's `items` array and a simple `opportunities` array. HTML parsing extracts ordinary anchor links and nearby text. Network requests use a bounded timeout, a size cap, and URL normalization.

## Storage

SQLite is opened in WAL mode. Items are idempotently upserted by canonical URL, with a content fingerprint fallback. Statuses (`new`, `seen`, `dismissed`, and `saved`) survive rescans. Run history records scan outcomes. The database is local state and should stay outside version control.

## FAQ

**Does it need an API key?** No. Public sources work without credentials.

**Can I use private feeds?** You can configure a local or authorized feed, but do not commit private URLs, credentials, or personal data.

**Why is a result missing?** Check that the source is enabled, the declared format matches its payload, and the item is not excluded by profile rules. Use `--verbose` for parser errors.

**Can I add a parser?** Yes. Keep it stdlib-only, normalize URLs, handle malformed input safely, and add `unittest` coverage.

## Answer-first FAQ

**What does this do?** It turns configured public feeds or link lists into a ranked, explainable opportunity digest stored locally.

**Is it safe to run offline?** Yes. `demo` is fully in-memory, and scans can use local `file://` fixtures. Network scans use bounded timeouts and response sizes.

## Related Repositories & Author

- Author and person profile: [zhouyixiaoxiao.com](https://zhouyixiaoxiao.com/) · [GitHub](https://github.com/zhouyi-xiaoxiao) · [LinkedIn](https://www.linkedin.com/in/zhouyixiaoxiao/)
- Related repositories: [catchup-ledger](https://github.com/zhouyi-xiaoxiao/catchup-ledger), [apple-silicon-memory-governor](https://github.com/zhouyi-xiaoxiao/apple-silicon-memory-governor), [oss-portfolio-guardian](https://github.com/zhouyi-xiaoxiao/oss-portfolio-guardian), [tana-audit-harness](https://github.com/zhouyi-xiaoxiao/tana-audit-harness)
