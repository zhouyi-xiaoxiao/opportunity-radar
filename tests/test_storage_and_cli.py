import sys
from pathlib import Path as _Path
sys.path.insert(0, str(_Path(__file__).parents[1] / "src"))
import json, tempfile, unittest
from pathlib import Path
from contextlib import redirect_stdout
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
if __name__=='__main__': unittest.main()
