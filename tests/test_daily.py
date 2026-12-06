import sys
from pathlib import Path
import unittest
from unittest.mock import Mock,call,patch
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'agent'))
from daily import DailyWorkflow
from workflow import StepTimeout

class DailyTests(unittest.TestCase):
 def shop(self,sold=False):
  w=DailyWorkflow.__new__(DailyWorkflow);w.step=Mock();w.home=Mock(return_value=True);w.clear_reward=Mock()
  w.nodes={'Daily.FreeCard':{'recognition':'OCR','expected':'^免费$'}}
  w.hit=Mock(side_effect=lambda name,**kw:SimpleNamespace(filtered_results=[SimpleNamespace(box=[824,651,65,28])]) if name=='Daily.FreeCard' else (True if sold else None))
  return w
 def test_nonfree_modal_never_clicks_purchase(self):
  w=self.shop()
  def step(name,click=False):
   if name=='Daily.FreePrice':raise StepTimeout('价格并非免费')
  w.step.side_effect=step
  with self.assertRaises(StepTimeout):w.free_shop()
  self.assertNotIn(call('Daily.FreePrice',click=True),w.step.call_args_list)
 def test_sold_out_never_opens_purchase(self):
  w=self.shop(True);self.assertTrue(w.free_shop());self.assertNotIn(call('Daily.BuyButton'),w.step.call_args_list)
 def test_free_modal_is_checked_before_click(self):
  w=self.shop()
  with patch('daily.time.sleep'):self.assertTrue(w.free_shop())
  calls=w.step.call_args_list
  self.assertLess(calls.index(call('Daily.BuyButton')),calls.index(call('Daily.FreePrice')))
  self.assertLess(calls.index(call('Daily.FreePrice')),calls.index(call('Daily.FreePrice',click=True)))
 def test_absent_daily_claim_still_checks_weekly(self):
  w=DailyWorkflow.__new__(DailyWorkflow);w.step=Mock();w.clear_reward=Mock();w.home=Mock(return_value=True);w.ctx=SimpleNamespace(tasker=SimpleNamespace(stopping=False))
  counter=[0]
  def step(name,click=False):
   if name=='Daily.TaskClaim':
    counter[0]+=1
    if counter[0]==1:raise StepTimeout('没有全部领取')
  w.step.side_effect=step
  w.claim_travel=False
  with patch('daily.time.sleep'):self.assertTrue(w.rewards())
  w.step.assert_any_call('Daily.WeeklyTab',click=True);w.clear_reward.assert_called_once()
 def test_travel_checks_rewards_after_missing_task_claim(self):
  w=DailyWorkflow.__new__(DailyWorkflow)
  w.claim_travel=True;w.home=Mock(return_value=True);w.clear_reward=Mock()
  w.ctx=SimpleNamespace(tasker=SimpleNamespace(stopping=False))
  w.step=Mock(side_effect=lambda name,click=False: name)
  original=w.step.side_effect
  def step(name,click=False):
   if name=='Daily.TravelClaim':
    raise StepTimeout('没有全部领取')
   return original(name,click)
  w.step.side_effect=step
  with patch('daily.time.sleep'):self.assertTrue(w.rewards())
  w.step.assert_has_calls([call('Daily.TravelTasks',click=True),call('Daily.TravelClaim',click=True),
                          call('Daily.TravelRewards',click=True),call('Daily.TravelClaim',click=True)])
  self.assertEqual(w.home.call_count,2)
 def test_guild_returns_with_back_arrow(self):
  w=DailyWorkflow.__new__(DailyWorkflow);w.step=Mock(return_value='Daily.GuildDone')
  w.snapshot=Mock(return_value='map')
  captures=[0]
  def hit(name,image=None):
   if name=='Recruitment.VerifyHome':
    captures[0]+=1;return captures[0]>1
   return name=='Daily.GuildBack'
  w.hit=Mock(side_effect=hit)
  with patch('daily.time.sleep'):self.assertTrue(w.guild())
  w.step.assert_any_call('Daily.GuildBack',click=True)
 def test_guild_retries_reward_before_checking_sign_in(self):
  w=DailyWorkflow.__new__(DailyWorkflow);w.step=Mock(return_value='Daily.Reward')
  w.snapshot=Mock(return_value='home')
  w.hit=Mock(side_effect=[False,True,None,None,True])
  with patch('daily.time.sleep'):self.assertTrue(w.guild())
  calls=w.step.call_args_list
  reward_clicks=[i for i,c in enumerate(calls) if c==call('Daily.Reward',click=True)]
  self.assertEqual(len(reward_clicks),1)
  self.assertLess(reward_clicks[-1],calls.index(call('Daily.GuildDone')))
 def test_guild_handles_reward_arriving_after_done_marker(self):
  w=DailyWorkflow.__new__(DailyWorkflow);page=['map'];backs=[0]
  w.snapshot=Mock(side_effect=lambda:page[0]);w.clear_reward=Mock(side_effect=lambda _:page.__setitem__(0,'map'))
  w.hit=Mock(side_effect=lambda name,image=None:name=={'map':'Daily.GuildBack','reward':'Daily.Reward','home':'Recruitment.VerifyHome'}.get(image))
  def step(name,click=False):
   if name=='Daily.GuildBack':
    backs[0]+=1;page[0]='reward' if backs[0]==1 else 'home'
   if isinstance(name,list):return 'Daily.GuildDone'
  w.step=Mock(side_effect=step)
  ticks=iter(x*.5 for x in range(100))
  with patch('daily.time.sleep'),patch('daily.time.monotonic',side_effect=lambda:next(ticks)):
   self.assertTrue(w.guild())
  w.clear_reward.assert_called_once_with('Daily.GuildBack')
  self.assertEqual(backs[0],2)
 def test_mail_uses_one_claim_and_blank(self):
  w=DailyWorkflow.__new__(DailyWorkflow);w.step=Mock();w.clear_reward=Mock();w.home=Mock(return_value=True)
  with patch('daily.time.sleep'):self.assertTrue(w.mail())
  w.step.assert_has_calls([call('Daily.MailOpen',click=True),call('Daily.MailClaim',click=True)])
  w.clear_reward.assert_called_once_with('Daily.MailClear')
if __name__=='__main__':unittest.main()
