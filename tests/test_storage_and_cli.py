import sys
from pathlib import Path as _Path
sys.path.insert(0, str(_Path(__file__).parents[1] / "src"))
import json, tempfile, unittest
from pathlib import Path
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from opportunity_radar.cli import main
from opportunity_radar.models import OpportunityItem, ScoredOpportunity
from opportunity_radar.storage import Store
from opportunity_radar.renderer import render_markdown, render_json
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
if __name__=='__main__': unittest.main()
