# Changelog

## 0.2.0 (2026-12-24)

### Fixed

- `init-config` failed after `pip install .` because the example files were not part of the package. They now are.
- A malformed source was silently treated as empty. It is now listed under "Source errors" and changes the exit status.
- Relative links in RSS, Atom, JSON, and HTML sources are resolved; `<a href="page.html">` was dropped before.
- One entry with an invalid address no longer discards the whole source.
- Summaries no longer contain raw HTML.
- Feeds are requested at the configured address. The trailing slash and some query parameters used to be removed first.

### Added

- Twelve real public sources and a neutral researcher profile as the default configuration.
- Deadlines are read from titles and summaries. Unclear ones are marked `uncertain` and add no points.
- `scan --verbose`, `init-config --force`, `--version`, the `hide_past_deadlines` profile option (it also covers entries stored by earlier scans), and the `url_template` source option.
- The deadline field of confs.tech files (`cfpEndDate`) and the `results` list used by some web APIs are understood.
- Python 3.9 in the automated checks, and a step that runs the README commands with the installed package.

### Changed

- Keywords match whole words. Use `fund*` to match word beginnings. Chinese, Japanese, and Korean keywords still match anywhere.
- `scan` exits with 1 when any enabled source fails, and with 2 for unusable arguments or files.
- `init-config` keeps example files you have edited.
- The example files moved from `examples/` to `src/opportunity_radar/examples/`.
- Deadlines are stored as ISO dates; the original wording is kept in `deadline_text`.
- A stored entry that a later scan excludes is updated and left out of reports. It used to keep its old score and reasons.
- `list --all` includes excluded and expired entries as well as dismissed ones.
- Databases from 0.1.0 get four new columns when opened.

### Security

- XML entity declarations are refused, responses over 6 MB are an error, and only `http`, `https`, and `file` addresses are opened.
- HTML is scanned in linear time. `html.parser` in older Python versions took 22 seconds on a hostile 200 KB page.

## 0.1.0 (2026-12-13)

- First release.
