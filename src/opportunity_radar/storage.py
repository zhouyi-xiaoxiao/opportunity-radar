"""SQLite WAL persistence with idempotent URL/fingerprint upserts."""
from __future__ import annotations
import json, sqlite3
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Iterable, List, Optional
from .deadlines import UNCERTAIN, parse_date
from .models import OpportunityItem, ScoredOpportunity

class Store:
    def __init__(self, path: str = "radar.sqlite"):
        self.path=path; Path(path).parent.mkdir(parents=True,exist_ok=True) if Path(path).parent != Path('.') else None
        self.conn=sqlite3.connect(path); self.conn.row_factory=sqlite3.Row; self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript("""CREATE TABLE IF NOT EXISTS items (id INTEGER PRIMARY KEY, fingerprint TEXT UNIQUE NOT NULL, source_id TEXT, title TEXT NOT NULL, url TEXT NOT NULL, summary TEXT, published TEXT, deadline TEXT, kind TEXT, tags TEXT, score REAL DEFAULT 0, breakdown TEXT, reasons TEXT, status TEXT NOT NULL DEFAULT 'new', first_seen TEXT NOT NULL, last_seen TEXT NOT NULL); CREATE UNIQUE INDEX IF NOT EXISTS idx_items_url ON items(url); CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY, started_at TEXT NOT NULL, finished_at TEXT NOT NULL, source_count INTEGER, item_count INTEGER, error_count INTEGER);""")
        present={r[1] for r in self.conn.execute("PRAGMA table_info(items)")}
        for column in ("deadline_status TEXT","deadline_text TEXT","excluded INTEGER NOT NULL DEFAULT 0","hide_after TEXT"):  # databases written by 0.1.0 lack these
            if column.split()[0] not in present: self.conn.execute(f"ALTER TABLE items ADD COLUMN {column}")
        self.conn.commit()
    def close(self): self.conn.close()
    def __enter__(self): return self
    def __exit__(self,*args): self.close()
    def upsert(self, scored: ScoredOpportunity) -> bool:
        new=self._upsert(scored); self.conn.commit(); return new
    def _upsert(self, scored: ScoredOpportunity) -> bool:
        i=scored.item; now=datetime.now(timezone.utc).isoformat(); fp=i.fingerprint(); row=self.conn.execute("SELECT id FROM items WHERE fingerprint=? OR url=?",(fp,i.canonical_url())).fetchone()
        fields=(fp,i.source_id,i.title,i.canonical_url(),i.summary,i.published,i.deadline,i.kind,json.dumps(i.tags),scored.score,json.dumps(scored.breakdown),json.dumps(scored.reasons),i.deadline_status,i.deadline_text,int(scored.excluded),scored.hide_after)
        if row:
            self.conn.execute("UPDATE items SET fingerprint=?,source_id=?,title=?,url=?,summary=?,published=?,deadline=?,kind=?,tags=?,score=?,breakdown=?,reasons=?,deadline_status=?,deadline_text=?,excluded=?,hide_after=?,last_seen=? WHERE id=?",fields+(now,row[0])); new=False
        else:
            self.conn.execute("INSERT INTO items (fingerprint,source_id,title,url,summary,published,deadline,kind,tags,score,breakdown,reasons,deadline_status,deadline_text,excluded,hide_after,first_seen,last_seen) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",fields+(now,now)); new=True
        return new
    def upsert_many(self, rows: Iterable[ScoredOpportunity]) -> tuple[int,int]:
        n=u=0
        for row in rows:
            if self._upsert(row): n+=1
            else: u+=1
        self.conn.commit(); return n,u
    def update_excluded(self, rows: Iterable[ScoredOpportunity]) -> int:
        """Refresh entries that are already stored but no longer wanted. Unknown ones are not added."""
        n=0
        for row in rows:
            if self.conn.execute("SELECT 1 FROM items WHERE url=?",(row.item.canonical_url(),)).fetchone(): self._upsert(row); n+=1
        self.conn.commit(); return n
    def hide_when_past(self, source_ids: Iterable[str]) -> None:
        """Let entries of these sources that were stored without an expiry date expire as well."""
        wanted=set(source_ids)
        for r in self.conn.execute("SELECT id,source_id,deadline,deadline_status FROM items WHERE hide_after IS NULL AND deadline IS NOT NULL").fetchall():
            day=parse_date(r["deadline"]) if r["source_id"] in wanted and r["deadline_status"] != UNCERTAIN else None
            if day: self.conn.execute("UPDATE items SET hide_after=? WHERE id=?",(day.isoformat(),r["id"]))
        self.conn.commit()
    def set_status(self, identifier: str, status: str):
        if status not in {"new","seen","dismissed","saved"}: raise ValueError("invalid status")
        self.conn.execute("UPDATE items SET status=? WHERE id=? OR url=?",(status,identifier,identifier)); self.conn.commit()
    def list_items(self, include_dismissed=False) -> List[ScoredOpportunity]:
        """Stored entries, best first. By default without dismissed, excluded, and expired ones."""
        sql="SELECT * FROM items ORDER BY score DESC, title COLLATE NOCASE"; today=date.today().isoformat()
        out=[]
        for r in self.conn.execute(sql):
            hidden=bool(r["excluded"]) or bool(r["hide_after"] and r["hide_after"] < today)
            if not include_dismissed and (hidden or r["status"] == "dismissed"): continue
            i=OpportunityItem(r["title"],r["url"],r["summary"] or "",r["source_id"] or "",r["published"],r["deadline"],r["kind"] or "opportunity",json.loads(r["tags"] or "[]"),deadline_status=r["deadline_status"] or "",deadline_text=r["deadline_text"] or "")
            out.append(ScoredOpportunity(i,float(r["score"]),json.loads(r["breakdown"] or "{}"),json.loads(r["reasons"] or "[]"),hidden,r["hide_after"]))
        return out
    def record_run(self, source_count:int, item_count:int, error_count:int):
        now=datetime.now(timezone.utc).isoformat(); self.conn.execute("INSERT INTO runs (started_at,finished_at,source_count,item_count,error_count) VALUES (?,?,?,?,?)",(now,now,source_count,item_count,error_count)); self.conn.commit()
