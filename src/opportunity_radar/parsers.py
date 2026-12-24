"""Safe standard-library source parsers."""
from __future__ import annotations
from html import unescape
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode, urljoin
from urllib.request import Request, urlopen
from xml.parsers import expat
import json, re, xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple
from . import __version__
from .deadlines import GIVEN, UNCERTAIN, find_deadline, parse_date
from .models import OpportunityItem, SourceSpec

MAX_BYTES = 6_000_000
MAX_TITLE = 500
MAX_SUMMARY = 20_000
USER_AGENT = f"opportunity-radar/{__version__}"
JSON_LISTS = ("items", "opportunities", "results")
JSON_DEADLINES = ("deadline", "cfpEndDate", "closing_date", "close_date")

class SourceError(ValueError):
    """A source could not be read as the format it declares."""

def normalize_url(url: str, base: str = "") -> str:
    url = urljoin(base, str(url).strip())
    p = urlsplit(url)
    if p.scheme not in ("http", "https", "file"): return url
    host = p.hostname.lower() if p.hostname else ""
    port = p.port
    netloc = host
    if p.username: netloc = p.netloc
    elif port and not ((p.scheme == "http" and port == 80) or (p.scheme == "https" and port == 443)): netloc = f"{host}:{port}"
    query = urlencode(sorted((k,v) for k,v in parse_qsl(p.query, keep_blank_values=True) if k.lower() not in {"utm_source","utm_medium","utm_campaign","utm_term","utm_content","ref"}))
    path = p.path or ("" if p.scheme == "file" else "/")
    if path != "/": path = path.rstrip("/")
    return urlunsplit((p.scheme.lower(), netloc, path, query, ""))

def fetch(url: str, timeout: float = 15.0) -> Tuple[bytes, str]:
    # Request the address as configured. Dropping a trailing slash or a query
    # parameter here would cost the site a redirect or fetch a different page.
    url = str(url).strip().split("#", 1)[0]; scheme = urlsplit(url).scheme.lower()
    if scheme == "file":
        from urllib.request import url2pathname
        with open(url2pathname(urlsplit(url).path), "rb") as handle: data, kind = handle.read(MAX_BYTES + 1), ""
    elif scheme in ("http", "https"):
        req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/atom+xml, application/json, text/html;q=0.9"})
        with urlopen(req, timeout=max(0.1, min(float(timeout), 60.0))) as response:
            data, kind = response.read(MAX_BYTES + 1), response.headers.get_content_type()
    else: raise SourceError(f"unsupported address scheme {scheme or '(none)'!r}; use http, https, or file")
    if len(data) > MAX_BYTES: raise SourceError(f"response is larger than {MAX_BYTES:,} bytes")
    return data, kind

_TAG = re.compile(r"<(/?)([A-Za-z][A-Za-z0-9]*)(?:[\s/][^<>]*)?>|<[!?][^<>]*>")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")

def plain_text(value: Any, limit: int = MAX_SUMMARY) -> str:
    """Drop markup and control characters. Linear in the input, unlike html.parser on old Pythons."""
    raw = str(value or "")[:limit * 4]; out = []; pos = 0; skip = ""
    for m in _TAG.finditer(raw):
        if not skip: out.append(raw[pos:m.start()])
        pos = m.end(); name = (m[2] or "").lower()
        if name in ("script", "style"): skip = "" if m[1] else (skip or name)
        elif name in ("p", "br", "div", "li", "ul", "ol", "tr", "td", "th", "table", "h1", "h2", "h3", "h4", "h5", "h6"): out.append(" ")
    if not skip: out.append(raw[pos:])
    text = _CONTROL.sub("", unescape("".join(out)))
    return re.sub(r"\s+", " ", text).strip()[:limit]

def _raw(node: Any) -> str: return "".join(node.itertext()) if node is not None else ""
def _name(node: Any) -> str: return node.tag.rsplit("}",1)[-1].lower() if isinstance(node.tag, str) else ""
def _find(node: Any, names: Tuple[str,...]) -> Any:
    for name in names:
        for child in node:
            if _name(child) == name: return child
    return None

def _root(data: bytes) -> Any:
    """Parse XML, refusing entity declarations before any of them can be expanded."""
    def refuse(name, *_): raise SourceError(f"XML entity declarations are not accepted ({str(name)[:40]!r})")
    guard = expat.ParserCreate(); guard.EntityDeclHandler = refuse
    try: guard.Parse(data, True)
    except expat.ExpatError as exc: raise SourceError(f"not well-formed XML: {exc}") from exc
    return ET.fromstring(data)

def _link(value: str, base: str) -> str:
    """Absolute http(s) address for an entry, or "" when it is not one. Without a base, relative links are kept."""
    value = str(value or "").strip()
    if not value: return ""
    try:
        url = urljoin(base, value); normalize_url(url); scheme = urlsplit(url).scheme.lower()
        allowed = ("http", "https", "file") if base.lower().startswith("file:") else ("http", "https")
        return url if scheme in allowed or not (scheme or base) else ""
    except ValueError: return ""

def _with_deadline(item: OpportunityItem, given: Any = None) -> OpportunityItem:
    """Fill the deadline from the feed's own field, else from the title and summary."""
    given = plain_text(given, 200)
    if given:
        when = parse_date(given)
        item.deadline = when.isoformat() if when else None
        item.deadline_status = GIVEN if when else UNCERTAIN; item.deadline_text = given
        return item
    found = find_deadline(item.title + "\n" + item.summary)
    if found:
        item.deadline = found.date.isoformat() if found.date else None
        item.deadline_status = found.status; item.deadline_text = found.text
    return item

def _rss_items(root: Any, source_id: str, base: str) -> List[OpportunityItem]:
    out=[]
    for n in root.iter():
        if _name(n) != "item": continue
        def val(*names): return _raw(_find(n, names)).strip()
        link = val("link") or next((x.attrib.get("href","") for x in n if _name(x)=="link"), "")
        title, link = plain_text(val("title"), MAX_TITLE), _link(link, base)
        if title and link: out.append(_with_deadline(OpportunityItem(title, link, plain_text(val("description","summary","content","encoded")), source_id, val("pubdate","published","date") or None, tags=["rss"]), val("deadline")))
    return out

def _atom_items(root: Any, source_id: str, base: str) -> List[OpportunityItem]:
    out=[]
    for n in root.iter():
        if _name(n) != "entry": continue
        def val(name): return _raw(_find(n,(name,))).strip()
        links=[x.attrib for x in n if _name(x)=="link" and x.attrib.get("href")]
        best=next((x["href"] for x in links if x.get("rel","alternate")=="alternate"), links[0]["href"] if links else "")
        title, link = plain_text(val("title"), MAX_TITLE), _link(best, base)
        if title and link: out.append(_with_deadline(OpportunityItem(title, link, plain_text(val("summary") or val("content")), source_id, val("published") or val("updated") or None, tags=["atom"]), val("deadline")))
    return out

def parse_rss(data: bytes, source_id: str = "", base: str = "") -> List[OpportunityItem]:
    return _rss_items(_root(data), source_id, base)

def parse_atom(data: bytes, source_id: str = "", base: str = "") -> List[OpportunityItem]:
    return _atom_items(_root(data), source_id, base)

def _xml_items(data: bytes, source_id: str, base: str) -> List[OpportunityItem]:
    """RSS or Atom, decided by the document rather than by the configured label."""
    root=_root(data); kind=_name(root)
    if kind == "feed": return _atom_items(root, source_id, base)
    rows=_rss_items(root, source_id, base)
    if not rows and kind not in ("rss", "rdf"): raise SourceError(f"root element <{kind[:40]}> is not RSS or Atom")
    return rows

def _event_line(row: Dict[str, Any]) -> str:
    """Short summary for conference lists, which carry dates and a place but no description."""
    dates=" to ".join(str(row[k]) for k in ("startDate","endDate") if row.get(k))
    place=", ".join(str(row[k]) for k in ("city","country") if row.get(k)) or ("online" if row.get("online") else "")
    return "Event: " + "; ".join(x for x in (dates, place) if x) if dates else ""

def _json_url(row: Dict[str, Any], template: str) -> str:
    if template and row.get("id") is not None and re.fullmatch(r"[\w.-]{1,100}", str(row["id"])): return template.replace("{id}", str(row["id"]))
    return str(row.get("url") or row.get("external_url") or row.get("link") or "")

def parse_json_feed(data: bytes, source_id: str = "", base: str = "", url_template: str = "") -> List[OpportunityItem]:
    try: payload=json.loads(data.decode("utf-8-sig", "replace"))
    except RecursionError: raise SourceError("JSON is nested too deeply") from None
    except ValueError as exc: raise SourceError(f"not valid JSON: {exc}") from exc
    rows=next((payload[k] for k in JSON_LISTS if k in payload), None) if isinstance(payload, dict) else payload
    if not isinstance(rows, list): raise SourceError("JSON has no list under " + ", ".join(repr(k) for k in JSON_LISTS))
    out=[]
    for r in rows:
        if not isinstance(r,dict): continue
        title, link = plain_text(r.get("title") or r.get("name"), MAX_TITLE), _link(_json_url(r, url_template), base)
        if not title or not link: continue
        tags=r.get("tags"); tags=[str(x) for x in tags] if isinstance(tags, list) else []
        summary=plain_text(r.get("summary") or r.get("description") or r.get("content_text") or r.get("content_html")) or _event_line(r)
        published=r.get("date_published") or r.get("published")
        item=OpportunityItem(title,link,summary,source_id,str(published) if isinstance(published,str) else None,kind=str(r.get("kind") or "opportunity"),tags=tags,external_id=str(r.get("id")) if r.get("id") else None)
        out.append(_with_deadline(item, next((r[k] for k in JSON_DEADLINES if r.get(k)), None)))
    return out

_ANCHOR = re.compile(r"<(/?)a(?=[\s/>])([^<>]*)>|<!--|</?(?:script|style)\b[^<>]*>", re.I)
_HREF = re.compile(r"""(?<![\w-])href\s{0,5}=\s{0,5}(?:"([^"]*)"|'([^']*)'|([^\s"'<>]+))""", re.I)

def _anchors(text: str) -> List[Tuple[str, str]]:
    """(text, href) pairs. A plain scanner: html.parser is quadratic on hostile input before Python 3.13.6."""
    rows=[]; href=None; start=0; pos=0; skip=False
    while True:
        m=_ANCHOR.search(text, pos)
        if not m: return rows
        pos=m.end(); token=m[0].lower()
        if token=="<!--":
            end=text.find("-->", pos)
            if end<0: return rows
            pos=end+3; continue
        if token.startswith(("<script","<style","</script","</style")): skip=not token.startswith("</"); continue
        if skip: continue
        if m[1]:
            if href is not None:
                label=plain_text(text[start:m.start()], MAX_TITLE)
                if label: rows.append((label, href))
            href=None
        else:
            h=_HREF.search(m[2]); href=unescape(h[1] or h[2] or h[3] or "").strip() if h else None; start=pos

def parse_html(data: bytes, source_id: str = "", base: str = "") -> List[OpportunityItem]:
    out=[]
    for label, href in _anchors(data.decode("utf-8","replace")):
        if not href or href.startswith("#"): continue
        link=_link(href, base) if base else href
        if link and (base or link.startswith(("http://","https://","/"))): out.append(_with_deadline(OpportunityItem(label,link,"",source_id,tags=["html"])))
    return out

def _parse(data: bytes, fmt: str, source_id: str, base: str, url_template: str) -> List[OpportunityItem]:
    f=fmt.lower()
    if f in ("rss","atom"): return _xml_items(data,source_id,base)
    if f in ("json","json-feed"): return parse_json_feed(data,source_id,base,url_template)
    if f=="html": return parse_html(data,source_id,base)
    if f!="auto": raise SourceError(f"unknown format {fmt!r}; use rss, atom, json, html, or auto")
    if data.lstrip(b"\xef\xbb\xbf \t\r\n").startswith((b"<", b"\xff\xfe", b"\xfe\xff")): return _xml_items(data,source_id,base)
    return parse_json_feed(data,source_id,base,url_template)

def parse_bytes(data: bytes, fmt: str = "auto", source_id: str = "", base: str = "", strict: bool = False, url_template: str = "") -> List[OpportunityItem]:
    """Parse a payload. With ``strict`` a malformed payload raises SourceError; otherwise it yields no items."""
    try: return _parse(data, fmt, source_id, base, url_template)
    except (SourceError, ET.ParseError, ValueError, TypeError, RecursionError, LookupError) as exc:
        if not strict: return []
        if isinstance(exc, SourceError): raise
        raise SourceError(f"{type(exc).__name__}: {exc}") from exc

def parse_source(spec: SourceSpec) -> List[OpportunityItem]:
    data,_=fetch(spec.url,spec.timeout); return parse_bytes(data,spec.format,spec.id,spec.url,True,spec.url_template)
