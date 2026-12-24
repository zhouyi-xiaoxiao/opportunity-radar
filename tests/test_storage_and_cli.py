import sys
from pathlib import Path as _Path
sys.path.insert(0, str(_Path(__file__).parents[1] / "src"))
import json, tempfile, unittest
from pathlib import Path
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from datetime import date
from io import StringIO
from unittest import mock
from opportunity_radar.cli import main
from opportunity_radar.models import OpportunityItem, ScoredOpportunity
from opportunity_radar.storage import Store
from opportunity_radar.renderer import render_markdown, render_json
@contextmanager
def _patched(day):
 with mock.patch('opportunity_radar.scoring.date',day),mock.patch('opportunity_radar.storage.date',day,create=True): yield
class StorageCliTests(unittest.TestCase):
 def row(self,title='A',url='https://example.org/a'):
  return ScoredOpportunity(OpportunityItem(title,url,'Summary',source_id='s'),4,{'total':4},['reason'])
 def test_wal_and_upsert(self):
  with tempfile.TemporaryDirectory() as d:
   db=str(Path(d)/'x.sqlite'); s=Store(db); self.assertEqual(s.conn.execute('PRAGMA journal_mode').fetchone()[0],'wal'); self.assertTrue(s.upsert(self.row())); self.assertFalse(s.upsert(self.row())); self.assertEqual(len(s.list_items()),1); s.close()
 def test_status(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(str(Path(d)/'x')); s.upsert(self.row()); s.set_status('https://example.org/a','saved'); self.assertEqual(s.list_items()[0].item.title,'A'); s.set_status('https://example.org/a','dismissed'); self.assertEqual(s.list_items(),[]); self.assertEqual(len(s.list_items(True)),1)
 def test_renderers(self):
  from opportunity_radar.models import DigestReport
  r=DigestReport('now',[self.row()],1); self.assertIn('# Opportunity digest',render_markdown(r)); self.assertEqual(json.loads(render_json(r))['items'][0]['title'],'A')
 def test_cli_help(self): self.assertEqual(main(['--help']),0)
 def test_cli_demo(self):
  b=StringIO()
  with redirect_stdout(b): self.assertEqual(main(['demo']),0)
  self.assertIn('Open data fellowship',b.getvalue())
 def test_cli_scan_fixture(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d); feed=root/'feed.json'; feed.write_text(json.dumps({'items':[{'id':'1','title':'Research grant','url':'https://example.org/g'}]})); cfg=root/'cfg.json'; cfg.write_text(json.dumps({'sources':[{'id':'f','name':'fixture','url':feed.as_uri(),'format':'json'}]})); prof=root/'p.json'; prof.write_text(json.dumps({'keywords':{'research':3}})); db=root/'db.sqlite'; out=root/'o.md'; self.assertEqual(main(['scan','--config',str(cfg),'--profile',str(prof),'--db',str(db),'--output',str(out)]),0); self.assertIn('Research grant',out.read_text()); self.assertEqual(main(['list','--db',str(db)]),0)
 def test_cli_init(self):
  with tempfile.TemporaryDirectory() as d: self.assertEqual(main(['init-config','--directory',d]),0); self.assertTrue((Path(d)/'examples/sources.example.json').exists())
 def scan(self,root,sources,*extra):
  cfg=root/'cfg.json'; cfg.write_text(json.dumps({'sources':sources})); out,err=StringIO(),StringIO()
  with redirect_stdout(out),redirect_stderr(err): code=main(['scan','--config',str(cfg),'--db',str(root/'db.sqlite'),*extra])
  return code,out.getvalue(),err.getvalue()
 def feeds(self,root):
  good=root/'good.json'; good.write_text(json.dumps([{'title':'Research grant','url':'https://example.org/g'}])); bad=root/'bad.xml'; bad.write_text('<rss><broken>')
  return {'id':'good','name':'Good feed','url':good.as_uri(),'format':'json'},{'id':'bad','name':'Bad feed','url':bad.as_uri(),'format':'rss'}
 def test_parse_failure_is_reported_and_sets_exit_status(self):
  with tempfile.TemporaryDirectory() as d:
   good,bad=self.feeds(Path(d)); code,out,err=self.scan(Path(d),[good,bad])
   self.assertEqual(code,1); self.assertIn('## Source errors',out); self.assertIn('Bad feed: not well-formed XML',out); self.assertIn('Research grant',out); self.assertIn('Sources read: 1 of 2',out); self.assertIn('1 of 2 sources failed',err)
   code,out,err=self.scan(Path(d),[good]); self.assertEqual((code,err),(0,'')); self.assertNotIn('Source errors',out)
 def test_verbose_prints_one_line_per_source(self):
  with tempfile.TemporaryDirectory() as d:
   good,bad=self.feeds(Path(d)); _,_,err=self.scan(Path(d),[good,dict(bad,enabled=False),dict(bad,id='bad2')],'--verbose')
   self.assertIn('ok    good: 1 entries, 1 kept, 1 new',err); self.assertIn('error bad2: SourceError: not well-formed XML',err); self.assertNotIn('error bad:',err)
 def test_bad_arguments_are_explained(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d); err=StringIO()
   with redirect_stderr(err): self.assertEqual(main(['scan','--config',str(root/'missing.json'),'--db',str(root/'db.sqlite')]),2)
   self.assertIn('missing.json',err.getvalue()); self.assertFalse((root/'db.sqlite').exists())
   self.assertEqual(self.scan(root,[{'id':'x'}])[0],2)
 def test_init_config_keeps_edits(self):
  with tempfile.TemporaryDirectory() as d, redirect_stdout(StringIO()):
   path=Path(d)/'examples/profile.example.json'; main(['init-config','--directory',d]); original=path.read_text(); path.write_text('{}')
   self.assertEqual(main(['init-config','--directory',d]),0); self.assertEqual(path.read_text(),'{}')
   main(['init-config','--directory',d,'--force']); self.assertEqual(path.read_text(),original)
 def test_database_from_0_1_0_is_upgraded(self):
  import sqlite3
  with tempfile.TemporaryDirectory() as d:
   db=str(Path(d)/'old.sqlite'); c=sqlite3.connect(db)
   c.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, fingerprint TEXT UNIQUE NOT NULL, source_id TEXT, title TEXT NOT NULL, url TEXT NOT NULL, summary TEXT, published TEXT, deadline TEXT, kind TEXT, tags TEXT, score REAL DEFAULT 0, breakdown TEXT, reasons TEXT, status TEXT NOT NULL DEFAULT 'new', first_seen TEXT NOT NULL, last_seen TEXT NOT NULL)")
   c.execute("INSERT INTO items (fingerprint,title,url,status,first_seen,last_seen) VALUES ('f','Old','https://example.org/old','saved','2026','2026')"); c.commit(); c.close()
   with Store(db) as s:
    s.upsert(ScoredOpportunity(OpportunityItem('New','https://example.org/new',deadline_status='uncertain',deadline_text='Deadline: May'),1,{},[]))
    self.assertEqual([(x.item.title,x.item.deadline_text) for x in s.list_items()],[('New','Deadline: May'),('Old','')])
 def test_markdown_shows_where_a_deadline_came_from(self):
  from opportunity_radar.models import DigestReport
  text=lambda **k: render_markdown(DigestReport('now',[ScoredOpportunity(OpportunityItem('A','https://example.org/a',**k),1,{},[])]))
  self.assertIn('Deadline: 2027-01-15 (read from "Due 15 Jan 2027")',text(deadline='2027-01-15',deadline_status='text',deadline_text='Due 15 Jan 2027'))
  self.assertIn('Deadline: uncertain, check the page (text: "Due May")',text(deadline_status='uncertain',deadline_text='Due May')); self.assertNotIn('Deadline',text())
 def dated_scan(self,root,today,entries,**profile):
  """Scan ``entries`` into one database as if today were ``today``; return the report."""
  feed=root/'dated.json'; feed.write_text(json.dumps(entries)); prof=root/'p.json'; prof.write_text(json.dumps(dict({'keywords':{'research':3},'hide_past_deadlines':True},**profile)))
  with self.on(today): code,out,_=self.scan(root,[{'id':'f','url':feed.as_uri(),'format':'json'}],'--profile',str(prof))
  self.assertEqual(code,0); return out
 def on(self,today):
  class Day(date):
   @classmethod
   def today(cls): return cls.fromisoformat(today)
  return _patched(Day)
 def digest(self,root,today,*command):
  out=StringIO()
  with self.on(today),redirect_stdout(out): self.assertEqual(main([*(command or ('digest',)),'--db',str(root/'db.sqlite')]),0)
  return out.getvalue()
 grant={'title':'Research grant','url':'https://example.org/g','deadline':'2027-01-15'}
 other={'title':'Research prize','url':'https://example.org/p'}
 def test_entry_that_expires_between_two_scans_leaves_the_report(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d); self.assertIn('deadline in 5 day(s)',self.dated_scan(root,'2027-01-10',[self.grant,self.other]))
   out=self.dated_scan(root,'2027-02-10',[self.grant,self.other]); self.assertNotIn('Research grant',out); self.assertIn('Research prize',out)
   self.assertNotIn('Research grant',self.digest(root,'2027-02-10')); self.assertNotIn('Research grant',self.digest(root,'2027-02-10','list'))
   self.assertIn('3\tResearch grant',self.digest(root,'2027-02-10','list','--all'))
   with Store(str(root/'db.sqlite')) as s: row=next(x for x in s.list_items(True) if x.item.title=='Research grant'); self.assertIn('deadline passed',row.reasons); self.assertTrue(row.excluded)
 def test_entry_removed_from_the_feed_still_expires(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d); self.dated_scan(root,'2027-01-10',[self.grant,self.other]); self.assertIn('Research grant',self.digest(root,'2027-01-15')); self.assertNotIn('Research grant',self.digest(root,'2027-01-16'))
   self.assertNotIn('Research grant',self.dated_scan(root,'2027-02-10',[self.other]))
 def test_entry_stored_before_the_option_was_on_expires_too(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d); self.dated_scan(root,'2027-01-10',[self.grant],hide_past_deadlines=False)
   with Store(str(root/'db.sqlite')) as s: s.upsert(ScoredOpportunity(OpportunityItem('Research call','https://example.org/c',source_id='another',deadline='2027-01-15'),9,{},[])); s.conn.execute("UPDATE items SET deadline='Fri, 15 Jan 2027 23:59:00 +0000' WHERE source_id='f'"); s.conn.commit()
   out=self.dated_scan(root,'2027-02-10',[self.other]); self.assertNotIn('Research grant',out); self.assertIn('Research call',out)
 def test_expired_entry_stays_when_not_asked_to_hide(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d); self.dated_scan(root,'2027-01-10',[self.grant],hide_past_deadlines=False); out=self.dated_scan(root,'2027-02-10',[self.grant],hide_past_deadlines=False)
   self.assertIn('Research grant',out); self.assertIn('deadline passed',out); self.assertNotIn('day(s)',out)
 def test_status_survives_expiry_and_a_new_deadline_brings_the_entry_back(self):
  for status,command in (('saved','save'),('dismissed','dismiss')):
   with self.subTest(status=status),tempfile.TemporaryDirectory() as d:
    root=Path(d); self.dated_scan(root,'2027-01-10',[self.grant]); self.digest(root,'2027-01-10',command,self.grant['url']); self.dated_scan(root,'2027-02-10',[self.grant])
    with Store(str(root/'db.sqlite')) as s: self.assertEqual(s.conn.execute('SELECT status FROM items').fetchall()[0][0],status)
    self.assertEqual('Research grant' in self.dated_scan(root,'2027-02-11',[dict(self.grant,deadline='2027-03-01')]),status=='saved')
 def test_newly_excluded_entry_leaves_the_report(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d); self.dated_scan(root,'2027-01-10',[self.grant]); out=self.dated_scan(root,'2027-01-11',[dict(self.grant,title='Closed: research grant')],excluded_keywords=['closed']); self.assertNotIn('esearch grant',out)
 def test_entry_kept_by_one_source_is_not_hidden_by_another(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d); self.dated_scan(root,'2027-01-10',[self.grant])
   for entries in ([self.other,self.grant,dict(self.grant,deadline='2027-03-01')],[dict(self.grant,deadline='2027-03-01'),self.grant]): self.assertIn('Research grant',self.dated_scan(root,'2027-02-10',entries))
if __name__=='__main__': unittest.main()
