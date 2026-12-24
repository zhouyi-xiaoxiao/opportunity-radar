import sys
from pathlib import Path as _Path
sys.path.insert(0, str(_Path(__file__).parents[1] / "src"))
import unittest
from datetime import date, timedelta
from opportunity_radar.models import OpportunityItem, ScoringProfile
from opportunity_radar.scoring import score_item, rank
class ScoringTests(unittest.TestCase):
 def profile(self): return ScoringProfile(keywords={'research':4,'open source':3},negative_keywords={'sales':-8},excluded_keywords=['closed'],domain_bonus={'example.org':2},deadline_window_days=30,deadline_urgency_weight=8)
 def item(self,**kw): return OpportunityItem(kw.pop('title','Research open source'),kw.pop('url','https://example.org/a'),kw.pop('summary',''),**kw)
 def test_positive(self):
  x=score_item(self.item(),self.profile(),date(2026,1,1)); self.assertEqual(x.score,9); self.assertIn("keyword 'research' (4)",x.reasons)
 def test_negative(self): self.assertEqual(score_item(self.item(title='Sales'),self.profile()).score,-6)
 def test_exclusion(self): self.assertTrue(score_item(self.item(title='Closed research'),self.profile()).excluded)
 def test_domain(self): self.assertEqual(score_item(self.item(),self.profile()).breakdown['domain_bonus'],2)
 def test_deadline_boost(self):
  x=score_item(self.item(deadline='2026-01-11'),self.profile(),date(2026,1,1)); self.assertGreater(x.breakdown['deadline_urgency'],0)
 def test_deadline_outside(self):
  x=score_item(self.item(deadline='2026-03-01'),self.profile(),date(2026,1,1)); self.assertEqual(x.breakdown['deadline_urgency'],0)
 def test_past_reason(self): self.assertIn('deadline passed',score_item(self.item(deadline='2025-01-01'),self.profile(),date(2026,1,1)).reasons)
 def test_deterministic_tie(self):
  xs=rank([self.item(title='Z'),self.item(title='A',url='https://example.org/b')],self.profile(),date(2026,1,1)); self.assertEqual(xs[0].item.title,'A')
 def test_case_insensitive(self): self.assertGreater(score_item(self.item(title='RESEARCH'),self.profile()).score,0)
 def test_empty(self): self.assertEqual(score_item(self.item(title='Plain',url='https://other.test/x'),ScoringProfile()).score,0)
 def test_breakdown_total(self):
  x=score_item(self.item(),self.profile()); self.assertEqual(x.breakdown['total'],x.score)
 def test_keywords_match_whole_words(self):
  score=lambda key,title: score_item(self.item(title=title),ScoringProfile(keywords={key:1})).breakdown['keywords']
  for key,title in (('data','Open database'),('fund','Refund policy'),('ai','Maintain a chair'),('grant','Immigrants')): self.assertEqual(score(key,title),0,(key,title))
  for key,title in (('data','Open data, now'),('AI','AI-safety call'),('open source','Open-source  prize'),('fund*','New funding'),('c++','A C++ contest'),('data','DATA')): self.assertEqual(score(key,title),1,(key,title))
 def test_chinese_keywords_match_inside_text(self):
  score=lambda key,title: score_item(self.item(title=title),ScoringProfile(keywords={key:1})).breakdown['keywords']
  for key,title in (('奖学金','2027年奖学金申请'),('ai','面向AI研究的资助'),('データ','オープンデータ助成')): self.assertEqual(score(key,title),1,(key,title))
 def test_exclusion_uses_whole_words(self):
  self.assertFalse(score_item(self.item(title='Disclosed research'),self.profile()).excluded)
 def test_empty_keyword_matches_nothing(self):
  self.assertEqual(score_item(self.item(url='https://other.test/x'),ScoringProfile(keywords={'':5,'*':5})).score,0)
 def test_tags_survive(self): self.assertEqual(self.item(tags=['x']).tags,['x'])
if __name__=='__main__': unittest.main()
