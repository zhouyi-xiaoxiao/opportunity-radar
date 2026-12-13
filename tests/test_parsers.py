import sys
from pathlib import Path as _Path
sys.path.insert(0, str(_Path(__file__).parents[1] / "src"))
import unittest, json
from opportunity_radar.parsers import *

RSS=b'''<rss><channel><item><title>Grant</title><link>https://example.org/a/?utm_source=x</link><description>Open data</description><pubDate>Tue, 01 Jan 2025 00:00:00 GMT</pubDate></item></channel></rss>'''
ATOM=b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Fellowship</title><link href="https://example.org/f"/><summary>Research</summary><updated>2025-01-01</updated></entry></feed>'''
class ParserTests(unittest.TestCase):
 def test_rss(self):
  x=parse_rss(RSS,"r"); self.assertEqual(len(x),1); self.assertEqual(x[0].title,"Grant"); self.assertEqual(x[0].source_id,"r")
 def test_atom(self): self.assertEqual(parse_atom(ATOM)[0].url,"https://example.org/f")
 def test_json_feed(self):
  x=parse_json_feed(json.dumps({"items":[{"id":"1","title":"A","url":"https://example.org/a","summary":"S"}]}).encode(),"j"); self.assertEqual(x[0].external_id,"1")
 def test_opportunities_array(self): self.assertEqual(len(parse_json_feed(b'{"opportunities":[{"name":"A","link":"https://example.org/a"}]}')),1)
 def test_html(self): self.assertEqual(parse_html(b'<a href="/x">Link</a>',"h","https://example.org/page")[0].url,"https://example.org/x")
 def test_malformed_xml(self): self.assertEqual(parse_bytes(b'<rss><broken>','auto'),[])
 def test_auto_rss(self): self.assertEqual(len(parse_bytes(RSS)),1)
 def test_auto_atom(self): self.assertEqual(len(parse_bytes(ATOM)),1)
 def test_normalize_tracking(self): self.assertEqual(normalize_url('HTTPS://Example.org/a/?utm_source=x&b=2'),'https://example.org/a?b=2')
 def test_normalize_fragment(self): self.assertEqual(normalize_url('https://example.org/a#part'),'https://example.org/a')
 def test_normalize_port(self): self.assertEqual(normalize_url('https://example.org:443/a'),'https://example.org/a')
 def test_empty_html(self): self.assertEqual(parse_html(b'<p>x</p>'),[])
 def test_size_safe_json(self): self.assertEqual(parse_json_feed(b'[]'),[])
if __name__=='__main__': unittest.main()
