"""Safe standard-library source parsers."""
from __future__ import annotations
from html.parser import HTMLParser
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode, urljoin
from urllib.request import Request, urlopen
import json, re, xml.etree.ElementTree as ET
from typing import Any, Dict, List, Tuple
from .models import OpportunityItem, SourceSpec

MAX_BYTES = 6_000_000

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
    clean = normalize_url(url)
    if clean.startswith("file://"):
        from pathlib import Path
        return Path(urlsplit(clean).path).read_bytes()[:MAX_BYTES], ""
    req = Request(clean, headers={"User-Agent": "opportunity-radar/0.1", "Accept": "application/rss+xml, application/atom+xml, application/json, text/html;q=0.9"})
    with urlopen(req, timeout=max(0.1, min(float(timeout), 60.0))) as response:
        return response.read(MAX_BYTES), response.headers.get_content_type()

def _text(node: Any) -> str:
    return re.sub(r"\s+", " ", "".join(node.itertext())).strip() if node is not None else ""
def _find(node: Any, names: Tuple[str,...]) -> Any:
    for child in list(node):
        if child.tag.rsplit("}",1)[-1].lower() in names: return child
    return None

def parse_rss(data: bytes, source_id: str = "") -> List[OpportunityItem]:
    root = ET.fromstring(data); out=[]
    for n in root.iter():
        if n.tag.rsplit("}",1)[-1].lower() != "item": continue
        def val(*names):
            x = _find(n, tuple(x.lower() for x in names)); return _text(x)
        link = val("link") or (next((x.attrib.get("href","") for x in list(n) if x.tag.rsplit("}",1)[-1].lower()=="link"), ""))
        if val("title") and link: out.append(OpportunityItem(val("title"), link, val("description","summary","content"), source_id, val("pubdate","published") or None, val("deadline") or None, tags=["rss"]))
    return out

def parse_atom(data: bytes, source_id: str = "") -> List[OpportunityItem]:
    root=ET.fromstring(data); out=[]
    for n in root.iter():
        if n.tag.rsplit("}",1)[-1].lower() != "entry": continue
        def val(name): return _text(_find(n,(name,)))
        links=[x.attrib.get("href","") for x in list(n) if x.tag.rsplit("}",1)[-1].lower()=="link"]
        if val("title") and links: out.append(OpportunityItem(val("title"), links[0], val("summary") or val("content"), source_id, val("published") or val("updated") or None, val("deadline") or None, tags=["atom"]))
    return out

def parse_json_feed(data: bytes, source_id: str = "") -> List[OpportunityItem]:
    payload=json.loads(data.decode("utf-8", "replace")); rows=(payload.get("items", payload.get("opportunities", [])) if isinstance(payload, dict) else payload); out=[]
    for r in rows:
        if not isinstance(r,dict): continue
        link=r.get("url") or r.get("external_url") or r.get("link")
        title=r.get("title") or r.get("name")
        if title and link: out.append(OpportunityItem(str(title),str(link),str(r.get("summary") or r.get("description") or ""),source_id,r.get("date_published") or r.get("published"),r.get("deadline"),str(r.get("kind") or "opportunity"),list(r.get("tags") or []),str(r.get("id")) if r.get("id") else None))
    return out

class _Links(HTMLParser):
    def __init__(self): super().__init__(); self.rows=[]; self.href=None; self.buf=[]
    def handle_starttag(self, tag, attrs):
        if tag.lower()=="a": self.href=dict(attrs).get("href"); self.buf=[]
    def handle_data(self, data):
        if self.href is not None: self.buf.append(data)
    def handle_endtag(self, tag):
        if tag.lower()=="a" and self.href is not None:
            text=re.sub(r"\s+"," "," ".join(self.buf)).strip();
            if text and self.href: self.rows.append((text,self.href))
            self.href=None; self.buf=[]

def parse_html(data: bytes, source_id: str = "", base: str = "") -> List[OpportunityItem]:
    p=_Links(); p.feed(data.decode("utf-8","replace")); return [OpportunityItem(t,urljoin(base,h),"",source_id,tags=["html"]) for t,h in p.rows if h.startswith(("http://","https://","/"))]

def parse_bytes(data: bytes, fmt: str = "auto", source_id: str = "", base: str = "") -> List[OpportunityItem]:
    f=fmt.lower()
    try:
        if f in ("rss",): return parse_rss(data,source_id)
        if f in ("atom",): return parse_atom(data,source_id)
        if f in ("json","json-feed"): return parse_json_feed(data,source_id)
        if f=="html": return parse_html(data,source_id,base)
        s=data.lstrip()
        if s.startswith(b"<"):
            root=ET.fromstring(data); tag=root.tag.rsplit("}",1)[-1].lower(); return parse_atom(data,source_id) if tag=="feed" else parse_rss(data,source_id)
        return parse_json_feed(data,source_id)
    except (ET.ParseError, ValueError, TypeError, json.JSONDecodeError): return []

def parse_source(spec: SourceSpec) -> List[OpportunityItem]:
    data,_=fetch(spec.url,spec.timeout); return [x for x in parse_bytes(data,spec.format,spec.id,spec.url) if x.url]
