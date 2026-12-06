import sys
from pathlib import Path
import unittest
from unittest.mock import Mock,call,patch
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'agent'))
from tea import TeaWorkflow
from tea_vision import choose_guest,choose_option,red_hearts
from workflow import StepTimeout
import numpy as np

class TeaTests(unittest.TestCase):
    def test_prefers_below_ten_independent_of_position(self):
        guests=[{'value':10,'box':[100,100,40,30]}, {'value':6,'box':[1000,200,40,30]}, {'value':4,'box':[450,300,40,30]}]
        self.assertEqual(choose_guest(guests)['value'],4)
        self.assertEqual(choose_guest(list(reversed(guests)))['value'],4)

    def test_all_ten_chooses_a_confirmed_guest(self):
        guests=[{'value':10,'box':[1100,220,40,30]}, {'value':10,'box':[350,320,40,30]}]
        self.assertIn(choose_guest(guests),guests)
        with self.assertRaises(ValueError):choose_guest([])

    def test_marked_option_and_bottom_fallback(self):
        options=[[883,133,49,40],[883,248,49,40],[883,362,49,40]]
        self.assertEqual(choose_option(options,[[1128,108,31,30]]),options[0])
        self.assertEqual(choose_option(options,[[1128,225,31,30]]),options[1])
        self.assertEqual(choose_option(options,[]),options[-1])
        self.assertEqual(choose_option(options[:2],[]),options[1])

    def flow(self, count, readings):
        w=TeaWorkflow.__new__(TeaWorkflow);w.tea_count=count
        w.step=Mock();w.read_int=Mock(side_effect=readings)
        return w

    def test_partial_count_stops_at_selected_value(self):
        w=self.flow(3,[1,7,7,6,5,4,3]);w.select_amount()
        clicks=[c.args[0] for c in w.step.call_args_list if c.kwargs.get('click')]
        self.assertEqual(clicks,['Tea.Maximum']+['Tea.Minus']*4+['Tea.ConfirmTea'])
        self.assertEqual(w.step.call_args_list[-1],call('Tea.ConfirmResult'))

    def test_daily_or_stock_limit_caps_the_batch(self):
        w=self.flow(7,[1,2,2]);w.select_amount()
        w.step.assert_any_call('Tea.ConfirmTea',click=True)
        self.assertNotIn(call('Tea.Minus',click=True),w.step.call_args_list)

    def test_unexpected_count_never_submits(self):
        w=self.flow(3,[1,7,7,2])
        with self.assertRaises(ValueError):w.select_amount()
        self.assertNotIn(call('Tea.ConfirmTea',click=True),w.step.call_args_list)

    def test_one_cup_already_selected_confirms_without_maximum(self):
        w=self.flow(1,[1]);w.select_amount()
        self.assertEqual(w.step.call_args_list,[call('Tea.ConfirmTea',click=True),call('Tea.ConfirmResult')])

    def test_exhausted_returns_home_without_brewing(self):
        w=TeaWorkflow.__new__(TeaWorkflow);w.step=Mock(return_value='Tea.Exhausted');w.home=Mock(return_value=True)
        self.assertTrue(w.tea());self.assertEqual(w.step.call_count,1);w.home.assert_called_once()

    def test_collapsed_first_tea_is_clicked_before_amount(self):
        w=TeaWorkflow.__new__(TeaWorkflow)
        w.step=Mock(side_effect=['Tea.FirstTea','Tea.FirstTea','Tea.Selector','Tea.Selector','Tea.Exhausted'])
        w.select_amount=Mock();w.home=Mock(return_value=True)
        self.assertTrue(w.tea())
        self.assertEqual(w.step.call_args_list[1],call('Tea.FirstTea',click=True))
        self.assertEqual(w.step.call_args_list[2],call('Tea.Selector'))
        w.select_amount.assert_called_once()

    def test_moving_guest_is_reacquired_after_missed_click(self):
        w=TeaWorkflow.__new__(TeaWorkflow);w.remaining=Mock(return_value=20000);w.delay_ms=100
        w.snapshot=Mock(side_effect=['before','moved','invite'])
        w.boxes=Mock(side_effect=lambda name,image: [[1,1,2,2]] if image=='invite' else [])
        w.guests=Mock(side_effect=[
            [{'value':5,'box':[100,100,40,30],'bubble':[140,125,58,45]}],
            [{'value':5,'box':[900,200,40,30],'bubble':[940,225,58,45]}]])
        controller=Mock();controller.post_click.return_value.wait.return_value.succeeded=True
        w.ctx=SimpleNamespace(tasker=SimpleNamespace(controller=controller))
        with patch('tea.time.sleep'):w.select_guest()
        self.assertEqual(controller.post_click.call_args_list,[call(169,147),call(969,247)])
        self.assertEqual(w.guests.call_count,2)

    def test_mask_does_not_treat_empty_room_as_guests(self):
        self.assertEqual(red_hearts(np.zeros((720,1280,3),dtype=np.uint8)),[])

    def test_dialogue_and_interlude_advance_without_text_recognition(self):
        w=TeaWorkflow.__new__(TeaWorkflow)
        w.snapshot=Mock(side_effect=['speech1','speech2','options','interlude1','interlude2','room'])
        w.boxes=Mock(side_effect=lambda name,image:
                     [[1,1,2,2]] if (name=='Tea.RoomReady' and image=='room') or
                     (name=='Tea.Options' and image=='options') else [])
        w.tap_dialogue=Mock();w.choose_dialogue=Mock();w.home=Mock(return_value=True)
        w.recognize=Mock(side_effect=AssertionError('不应识别台词或选项文本'))
        self.assertTrue(w.conversation())
        self.assertEqual(w.tap_dialogue.call_args_list,[call(1015,390)]*4)
        w.choose_dialogue.assert_called_once_with('options');w.home.assert_called_once()

    def test_dialogue_uses_bubble_and_heart_without_option_text(self):
        w=TeaWorkflow.__new__(TeaWorkflow);w.tap_dialogue=Mock()
        values={'Tea.Options':[[883,133,49,40],[883,248,49,40],[883,362,49,40]],
                'Tea.OptionHearts':[[1128,225,31,30]],'Tea.OptionHeartsAlt':[]}
        w.boxes=Mock(side_effect=lambda name,image:values[name])
        w.choose_dialogue('image');w.tap_dialogue.assert_called_once_with(1015,268)

if __name__=='__main__':unittest.main()
