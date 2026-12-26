import sys,json,unittest
from pathlib import Path
from datetime import datetime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'agent'))
from balanced import choose_stage,active_event,BalancedWorkflow
from unittest.mock import Mock,patch
class BalanceTests(unittest.TestCase):
 def setUp(self):
  self.cfg=json.loads((Path(__file__).resolve().parents[1]/'resource/config/event_farming.json').read_text('utf-8'))
  self.counts={m['id']:100 for m in self.cfg['materials']}
 def test_missing_inventory_zero_is_prioritized(self):
  self.counts['gem']=0
  target,stage=choose_stage(self.counts,self.cfg['stages'],self.counts)
  self.assertEqual(target,'gem');self.assertIn('gem',self.cfg['stages'][stage])
 def test_each_material_routes_to_a_stage_that_drops_it(self):
  for key in self.counts:
   counts=dict(self.counts);counts[key]=1
   target,stage=choose_stage(counts,self.cfg['stages'],counts)
   self.assertEqual(target,key);self.assertIn(key,self.cfg['stages'][stage])
 def test_tied_stage_prefers_less_abundant_companion(self):
  self.counts.update(wax=0,seaweed=1,gem=90)
  stages={'11':['wax','seaweed'],'12':['wax','gem']}
  self.assertEqual(choose_stage(self.counts,stages,self.counts),('wax','11'))
 def test_gold_filter_excludes_lower_blue(self):
  self.counts['lacquer']=0;self.counts['mineral']=5
  keys=[m['id'] for m in self.cfg['materials'] if m['tier']=='gold']
  self.assertEqual(choose_stage(self.counts,self.cfg['stages'],keys)[0],'mineral')
 def test_event_start_and_end_boundaries(self):
  for date,result in [('2026-12-24T09:59:59+08:00',False),('2026-12-24T10:00:00+08:00',True),('2027-01-14T09:59:59+08:00',True),('2027-01-14T10:00:00+08:00',False)]:
   self.assertEqual(active_event(self.cfg,datetime.fromisoformat(date)),result)
 def test_review_scroll_and_verify(self):
  w=BalancedWorkflow(Mock(),{},Path(__file__).resolve().parents[1])
  w.step=Mock();w.swipe=Mock();w.matched=Mock(side_effect=[None,Mock()])
  with patch('balanced.active_event',return_value=True):w.navigate_event('07')
  self.assertEqual([c.args[0] for c in w.step.call_args_list[:4]],self.cfg['route'])
  w.swipe.assert_called_once_with([1072,528,1072,304])
  w.step.assert_called_with('Stamina.VerifyStage')
  pattern=w.nodes['Stamina.VerifyStage']['expected']
  self.assertRegex('寻仙 · 07',pattern)
  self.assertNotRegex('寻仙 · 17',pattern)
  with patch('balanced.active_event',return_value=True):
   with self.assertRaises(ValueError):w.navigate_event('13')
 def test_companion_changes_route(self):
  for key,a,b,first,second in [('gem','mineral','wax','09','12'),('silk','lacquer','nitride','05','08')]:
   counts=dict(self.counts);counts[key]=0
   for material,stage in [(a,first),(b,second)]:
    counts[a]=counts[b]=100;counts[material]=1
    self.assertEqual(choose_stage(counts,self.cfg['stages'],counts),(key,stage))
 def test_scans_once_then_spends_stamina_on_same_stage(self):
  w=BalancedWorkflow.__new__(BalancedWorkflow)
  w.cfg=self.cfg;w.tier='all';w.limit=0;w.reserve=0;w.completed=0
  counts=dict(self.counts,gem=0);w.inventory=Mock(return_value=counts)
  w.navigate=Mock();w.step=Mock();w.read_int=Mock(side_effect=[68,8]);w.read_cost=Mock(return_value=15)
  w.open_speed=Mock();w.configure_batch=Mock(side_effect=lambda desired,cost:desired)
  w.submit=Mock();w.finish_batch=Mock();w.home=Mock(return_value=True)
  with patch('balanced.active_event',return_value=True):self.assertTrue(w.balanced())
  w.inventory.assert_called_once();w.configure_batch.assert_called_once_with(4,15)
  self.assertEqual(w.completed,4);self.assertIn('gem',self.cfg['stages'][w.selected_stage])
if __name__=='__main__':unittest.main()
