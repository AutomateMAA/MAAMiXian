import sys,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,call
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'agent'))
from farming import FarmingWorkflow,plan_batch,stage_click_box
from workflow import StepTimeout


class FarmingTests(unittest.TestCase):
    def test_batch_respects_energy_reserve_total_and_game_cap(self):
        self.assertEqual(plan_batch(98,30,0),3)
        self.assertEqual(plan_batch(98,30,20),2)
        self.assertEqual(plan_batch(98,30,0,1),1)
        self.assertEqual(plan_batch(980,30,0,None,10),10)
        self.assertEqual(plan_batch(29,30,0),0)
        self.assertEqual(plan_batch(20,10,21),0)
        with self.assertRaises(ValueError):plan_batch(100,0,0)

    def count_flow(self,readings):
        w=FarmingWorkflow.__new__(FarmingWorkflow);w.read_int=Mock(side_effect=readings);w.step=Mock()
        w.reserve=0;w.completed=0
        return w

    def test_already_one_does_not_press_max(self):
        w=self.count_flow([1,98,68]);self.assertEqual(w.configure_batch(1,30),1)
        w.step.assert_not_called()

    def test_maximum_is_capped_and_each_decrement_verified(self):
        w=self.count_flow([1,3,2,98,38]);self.assertEqual(w.configure_batch(2,30),2)
        self.assertEqual(w.step.call_args_list,[call('Stamina.Maximum',click=True),call('Stamina.Minus',click=True)])

    def test_inconsistent_spending_stops_submission(self):
        w=self.count_flow([1,98,38])
        with self.assertRaises(ValueError):w.configure_batch(1,30)

    def test_reserve_checked_in_final_popup(self):
        w=self.count_flow([1,98,68]);w.reserve=70
        with self.assertRaises(ValueError):w.configure_batch(1,30)

    def test_affinity_warning_adjusts_once_then_continues_if_still_full(self):
        w=FarmingWorkflow.__new__(FarmingWorkflow);w.auto_adjust=True;w.reserve=0
        w.step=Mock(side_effect=lambda name,**kw:states.pop(0) if isinstance(name,list) else None)
        states=['Stamina.FullAffinity','Stamina.FullAffinity','Stamina.Settling']
        w.read_int=Mock(side_effect=[2,71,11]);w.submit(2,30)
        calls=w.step.call_args_list
        self.assertEqual(calls.count(call('Stamina.AutoAdjust',click=True)),1)
        self.assertIn(call('Stamina.CancelAffinity',click=True),calls)
        self.assertIn(call('Stamina.ContinueAffinity',click=True),calls)

    def test_unlimited_counts_only_finished_batches(self):
        w=FarmingWorkflow.__new__(FarmingWorkflow);w.limit=0;w.reserve=0;w.completed=0
        w.navigate=Mock();w.step=Mock();w.read_int=Mock(side_effect=[98,38,8]);w.read_cost=Mock(return_value=30)
        w.open_speed=Mock();w.configure_batch=Mock(side_effect=[2,1]);w.submit=Mock();w.finish_batch=Mock();w.home=Mock(return_value=True)
        self.assertTrue(w.farm());self.assertEqual(w.completed,3);self.assertEqual(w.finish_batch.call_count,2)

    def test_missing_settlement_never_increments_total(self):
        w=FarmingWorkflow.__new__(FarmingWorkflow);w.limit=1;w.reserve=0;w.completed=0
        w.navigate=Mock();w.step=Mock();w.read_int=Mock(return_value=98);w.read_cost=Mock(return_value=30)
        w.open_speed=Mock();w.configure_batch=Mock(return_value=1);w.submit=Mock();w.finish_batch=Mock(side_effect=StepTimeout('结算超时'))
        with self.assertRaises(StepTimeout):w.farm()
        self.assertEqual(w.completed,0)

    def test_default_training_tab_is_not_clicked_again_and_fifth_swipes(self):
        w=FarmingWorkflow.__new__(FarmingWorkflow);w.assessment=False;w.grade='辰'
        stage=SimpleNamespace(best_result=SimpleNamespace(box=[972,338,143,30]))
        w.nodes={'Stamina.StageTarget':{}}
        w.step=Mock();w.matched=Mock(side_effect=[True,False,stage]);w.ctx=SimpleNamespace(tasker=SimpleNamespace(controller=Mock()))
        w.ctx.tasker.controller.post_swipe.return_value.wait.return_value.succeeded=True
        w.navigate()
        self.assertNotIn(call('Stamina.TrainingTab',click=True),w.step.call_args_list)
        w.ctx.tasker.controller.post_swipe.assert_called_once_with(1100,520,430,520,450)

    def test_stage_click_lands_inside_picture_instead_of_label(self):
        self.assertEqual(stage_click_box([940,556,173,32]),[1014,507,24,20])
        self.assertEqual(stage_click_box([1090,205,154,27],True),[1155,298,24,20])

    def test_field_rejects_nonexistent_fifth_stage(self):
        root=Path(__file__).resolve().parents[1]
        with self.assertRaises(ValueError):FarmingWorkflow(Mock(),{'material':'field','farm_grade':'辰'},root)
        self.assertEqual(FarmingWorkflow(Mock(),{'material':'field'},root).grade,'卯')

    def test_speed_dialog_already_open_does_not_click_underlying_button(self):
        w=FarmingWorkflow.__new__(FarmingWorkflow);w.matched=Mock(return_value=True);w.step=Mock()
        w.open_speed();w.step.assert_not_called()

    def test_speed_retries_only_after_rechecking_original_page(self):
        from unittest.mock import patch
        w=FarmingWorkflow.__new__(FarmingWorkflow);w.step=Mock();w.snapshot=Mock(return_value='image')
        opened=[False]
        def step(name,**kw):
            if w.step.call_args_list.count(call('Stamina.Speed',click=True))>=2:opened[0]=True
        w.step.side_effect=step
        w.matched=Mock(side_effect=lambda name,*args:opened[0] if name=='Stamina.CountReady' else True)
        ticks=iter(range(100))
        with patch('farming.time.monotonic',side_effect=lambda:next(ticks)),patch('farming.time.sleep'):
            w.open_speed()
        self.assertEqual(w.step.call_args_list.count(call('Stamina.Speed',click=True)),2)
        w.matched.assert_any_call('Stamina.BattleReady')


if __name__=='__main__':unittest.main()
