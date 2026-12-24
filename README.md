# opportunity-radar

`opportunity-radar` reads public RSS, Atom, JSON, and HTML link-list pages, scores each entry against a keyword profile you write, and produces a ranked Markdown or JSON list. Every score comes with its reasons. It is meant for researchers and small teams who follow grants, fellowships, competitions, and calls for papers.

It runs on Python 3.9 or newer, uses only the standard library, and needs no account or API key.

## Quickstart

Run these from a checkout of this repository:

```bash
python -m pip install .
opportunity-radar init-config --directory .
opportunity-radar demo
opportunity-radar scan --config examples/sources.example.json --profile examples/profile.example.json --db radar.sqlite --output digest.md --verbose
opportunity-radar list --db radar.sqlite
opportunity-radar digest --db radar.sqlite --format json
```

`init-config` writes a source list and a neutral researcher profile to `examples/`. It leaves files you have edited alone unless you add `--force`. `demo` uses built-in data and makes no network request. `scan` requests each source once.

### Example output

From a run on 2026-12-24 with the default files. Each source prints one line:

```text
ok    ukri-opportunities: 20 entries, 20 kept, 20 new, 1.4s
ok    nsf-upcoming-due-dates: 7 entries, 7 kept, 7 new, 1.5s
ok    nsf-funding: 15 entries, 15 kept, 15 new, 0.5s
ok    msca: 10 entries, 9 kept, 9 new, 2.9s
ok    terra-viva-grants: 10 entries, 10 kept, 10 new, 2.2s
ok    opportunity-desk: 10 entries, 8 kept, 8 new, 1.6s
ok    opportunities-for-africans: 10 entries, 9 kept, 9 new, 0.6s
ok    codabench: 20 entries, 8 kept, 8 new, 1.1s
ok    wikicfp-ai: 20 entries, 3 kept, 3 new, 0.3s
ok    confs-tech-data: 29 entries, 5 kept, 5 new, 0.2s
ok    confs-tech-general: 18 entries, 1 kept, 1 new, 1.5s
ok    confs-tech-python: 3 entries, 2 kept, 0 new, 0.4s
```

`digest.md` had 95 entries. Its header and three of them, unedited. Entry 1, not shown, was a call that had closed in September: its page marks the date "(TBC)", so the deadline counted as uncertain and the entry was not hidden.

````markdown
# Opportunity digest

Generated: 2026-12-24T03:18:12+00:00

Sources read: 12 of 12

## Ranked opportunities

### 2. Tribal Colleges and Universities Program (TCUP) — 11.65

- URL: https://www.nsf.gov/funding/opportunities/tcup-tribal-colleges-universities-program/nsf21-595
- Source: nsf-upcoming-due-dates
- Deadline: 2027-01-11 (read from "Full Proposal Deadline Date: January 11, 2027 Small Grants for Research (SG...")
- Why: keyword 'grant*' (3); keyword 'research*' (3); domain bonus (2); deadline in 18 day(s) (3.65)

Full Proposal Deadline Date: January 11, 2027 Small Grants for Research (SGR) Program Guidelines: NSF 21-595 The Tribal Colleges and Universities Program (TCUP) provides awards to federally recognized1 Tribal Colleges and Universities, Alaska Native-serving institutions, and Native Hawaiian-serving ...

### 13. Commercialising Knowledge Assets Fund (CKAF) spring 2027 — 8

- URL: https://www.ukri.org/opportunity/commercialising-knowledge-assets-fund-ckaf-spring-2027
- Source: ukri-opportunities
- Why: keyword 'grant*' (3); keyword 'research*' (3); domain bonus (2)

UK registered government research organisations can apply for grants from £50,000 up to £250,000 to move viable public sector knowledge assets towards commercial readiness. This funding is provided by the Government Office for Technology Transfer (GOTT). Innovate UK

### 36. CityAI by CityJS Conference — 5.09

- URL: https://london.cityaiconf.org/
- Source: confs-tech-python
- Deadline: 2026-12-31
- Why: deadline in 7 day(s) (5.09)

Event: 2027-04-21 to 2027-04-23; London, U.K.
````

## Default sources

All of them are public and need no login. The terms and `robots.txt` of each were last checked on 2026-12-24; the source file records what was found, with a link. Check the terms yourself before republishing anything or scanning often.

| Id | What it lists | Terms |
|---|---|---|
| `ukri-opportunities` | UK research funding | mostly CC BY-NC-SA 4.0 |
| `nsf-upcoming-due-dates` | US National Science Foundation, next due dates | public feed, no limit stated |
| `nsf-funding` | US National Science Foundation, new programmes | public feed, no limit stated |
| `msca` | Marie Skłodowska-Curie Actions news and calls | CC BY 4.0 |
| `terra-viva-grants` | grants for environment, energy, and agriculture | no commercial copying |
| `opportunity-desk` | fellowships, scholarships, prizes | free information resource |
| `opportunities-for-africans` | scholarships, fellowships, contests | no terms page found |
| `codabench` | machine-learning competitions | non-commercial, with credit |
| `wikicfp-ai` | calls for papers in AI | CC BY-SA 3.0 |
| `confs-tech-data`, `confs-tech-general`, `confs-tech-python` | conference calls for talks | MIT |

WikiCFP asks for five seconds between requests, and the scanner does not pause between sources, so keep to one WikiCFP category per scan. The confs.tech files are per year; change `2027` in the address when needed. `opportunities-for-africans` can be switched off with `"enabled": false` if you only want sources with written terms.

## Deadlines

A deadline field in the feed is used when there is one. Otherwise the title and summary are searched for wording such as "Deadline:", "apply by", "closes on", or "open until" next to a date. These forms are read: `15 Jan 2027`, `January 15th, 2027`, `2027-01-15`, `15/01/2027`, and the same with a time or time zone beside them. The date is kept as written and not converted between time zones.

When the text mentions a deadline but not one clear date, the entry is marked `uncertain` and gets no urgency points. That covers a missing year, several rounds, a cancelled or postponed date, wording such as "may be", "suggested", "for now", or "subject to change" in the same sentence, "TBC" or "This may change" in the next one, a remark after the date that the reader does not recognise, and `03/04/2027`, which means different days in different countries.

The reader was measured on 191 sentences copied from public feeds (`tests/data/deadline_sentences.json`). A language model labelled them one at a time by reading them; no person has checked the labels independently.

| Set | Sentences | With a deadline date | Precision | Recall |
|---|---|---|---|---|
| development, used while writing the rules | 130 | 73 | 73/73 | 73/73 |
| held-out, 20 other sites | 61 | 35 | 31/34 (91%) | 31/35 (89%) |

Precision is how many of the returned dates were right; recall is how many of the labelled dates were returned. The held-out sentences were labelled before the reader was run on them, so that row is the one to expect on new sources. Later changes made denied, tentative, and cancelled dates uncertain and added two word orders; they came from code review, not from this set, and left the held-out row as it was. All three wrong dates were real deadlines for something else: sending questions or reference letters. Reproduce the numbers with `python tests/evaluate_deadlines.py --errors`.

Known limits:

- When in doubt the reader gives up a date rather than guess, so some clear dates are marked `uncertain`: "15 January 2027 (Round 1)", "(final deadline)", "(UK applicants)", or ", at the latest".
- Application periods written as "runs from October 1 to December 31, 2026" are missed.
- A deadline for something other than applying, such as sending questions, can be taken for the application deadline.
- Doubt expressed in words the reader does not know, or more than one sentence away from the date, can go unnoticed.
- Only English is covered.

Many feeds, UKRI and WikiCFP among them, do not put the deadline in the feed at all. Always confirm dates on the linked page.

## Scoring

- `keywords` and `negative_keywords` add their weight once when they occur in the title or summary.
- Keywords match whole words and ignore case: `data` does not match "database". End a keyword with `*` to match word beginnings: `fund*` matches "funding". A space also matches a hyphen, so `open source` finds "open-source". Next to Chinese, Japanese, or Korean characters no word boundary is needed.
- `excluded_keywords` drop an entry, as does a score below `minimum_score`.
- `domain_bonus` adds points for a site and its subdomains.
- A deadline within `deadline_window_days` adds up to `deadline_urgency_weight` points, more as it gets closer.
- `hide_past_deadlines` leaves out entries whose deadline has passed, including entries stored by earlier scans. Uncertain deadlines do not count as passed.

Scores are stored at scan time. `list` and `digest` show the stored values and do not recalculate them, except that entries expiring since the scan are left out when `hide_past_deadlines` was on.

## Your own sources

Each source has an `id`, a `url`, and a `format`: `rss`, `atom`, `json`, `html`, or `auto`. `name`, `enabled`, and `timeout` are optional. JSON may be a list or an object with `items`, `opportunities`, or `results`; if entries have an `id` but no address, set `url_template`, for example `https://example.org/contests/{id}/`. HTML pages yield their links. Relative links are resolved against the source address. `file://` addresses work for local files.

Do not commit private feed addresses or credentials.

## Errors and exit status

A source that cannot be fetched or parsed is listed under "Source errors" in the report, and the other sources are still read. `--verbose` prints one line per source to standard error.

| Status | Meaning |
|---|---|
| 0 | every enabled source was read |
| 1 | at least one source failed; the report was still written |
| 2 | wrong arguments, or a configuration file or database could not be used |

Responses over 6 MB and XML with entity declarations are refused.

## Storage

Results are kept in a local SQLite file, one row per address. `save` and `dismiss` take an address or database id, and that status survives later scans; dismissed entries are left out of reports. A stored entry that a later scan excludes, or that has expired with `hide_past_deadlines` on, stays in the file but leaves the reports, even if you saved it. `list --all` shows everything. The entry returns when a scan finds it with a new deadline.

## Upgrading from 0.1

Keywords used to match inside other words. If you relied on that, add `*`: `fund` no longer matches "funding", but `fund*` does. `scan` now exits with 1 when any source fails, not only when nothing was collected. Existing databases are upgraded when opened. See [CHANGELOG.md](CHANGELOG.md).

## Related repositories and author

- Author: [zhouyixiaoxiao.com](https://zhouyixiaoxiao.com/) · [GitHub](https://github.com/zhouyi-xiaoxiao) · [LinkedIn](https://www.linkedin.com/in/zhouyixiaoxiao/)
- Related repositories: [catchup-ledger](https://github.com/zhouyi-xiaoxiao/catchup-ledger), [apple-silicon-memory-governor](https://github.com/zhouyi-xiaoxiao/apple-silicon-memory-governor), [oss-portfolio-guardian](https://github.com/zhouyi-xiaoxiao/oss-portfolio-guardian), [tana-audit-harness](https://github.com/zhouyi-xiaoxiao/tana-audit-harness)
