import sys
from pathlib import Path
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'agent'))
from planner import Plan, integer
from workflow import run_workflow, StepTimeout


class PlanningTests(unittest.TestCase):
    def test_disabled_never_authorizes_acceleration(self):
        p = Plan(False, 0)
        self.assertEqual(p.batch(9, 1), 4)
        with self.assertRaises(ValueError):
            p.validate_cost(1, 9)

    def test_ticket_and_accelerator_remainders(self):
        for remaining in (1, 2, 3):
            self.assertEqual(Plan(True, 0).batch(100, remaining), remaining)
            self.assertEqual(Plan(False).batch(remaining), remaining)
        self.assertEqual(Plan(True, 0).batch(0, 7), 0)

    def test_zero_limit_only_counts_verified_success(self):
        p = Plan(True, 0)
        p.acknowledge(5, 1, 4)
        self.assertTrue(p.can_accelerate())
        p.acknowledge(1, 0, 1)
        self.assertEqual(p.rounds, 2)
        with self.assertRaises(ValueError):
            p.validate_cost(1, 0)

    def test_finite_limit_has_no_extra_round(self):
        p = Plan(True, 2)
        p.acknowledge(12, 8, 4)
        p.acknowledge(8, 4, 4)
        self.assertFalse(p.can_accelerate())
        with self.assertRaises(ValueError):
            p.acknowledge(4, 0, 4)
        self.assertEqual(p.rounds, 2)
        self.assertEqual(p.batch(8, 1), 4)  # Final normal dispatch.

    def test_failed_consumption_is_not_counted(self):
        p = Plan(True, 1)
        for before, after, cost in [(7, 7, 4), (7, 2, 4), (2, 0, 4)]:
            with self.assertRaises(ValueError):
                p.acknowledge(before, after, cost)
        self.assertEqual(p.rounds, 0)

    def test_ambiguous_ocr_does_not_turn_into_resource_count(self):
        for value in ('1.7万', 'O', '-1', '12/4', '4道具'):
            with self.assertRaises(ValueError):
                integer(value)
        self.assertEqual(integer('1,751'), 1751)

    def test_training_timeout_recovers_and_returns_queue_success(self):
        from unittest.mock import patch
        ctx = Mock()
        ctx.tasker.stopping = False
        ctx.get_node_data.return_value = {}
        argv = Mock(node_name='GeneralTraining', custom_action_param='{}')
        with patch('workflow.Workflow') as cls:
            cls.return_value.training.side_effect = StepTimeout('统一召回')
            cls.return_value.home.return_value = True
            self.assertTrue(run_workflow(ctx, argv, Path('.')))
            cls.return_value.home.assert_called_once()

    def test_failed_recovery_remains_failure(self):
        from unittest.mock import patch
        ctx = Mock()
        ctx.tasker.stopping = False
        ctx.get_node_data.return_value = {}
        argv = Mock(node_name='GeneralTraining', custom_action_param='{}')
        with patch('workflow.Workflow') as cls:
            cls.return_value.training.side_effect = StepTimeout('超时')
            cls.return_value.home.return_value = False
            self.assertFalse(run_workflow(ctx, argv, Path('.')))


class QueueRoutingTests(unittest.TestCase):
    def workflow(self, counts):
        from workflow import Workflow
        w = Workflow.__new__(Workflow)
        w.queue_counts = Mock(return_value=counts)
        w.open_queue = Mock()
        w.choose_batch = Mock(return_value=4)
        w.step = Mock()
        return w

    def test_existing_queue_never_clicks_start(self):
        for counts in [(4, 0), (0, 4), (1, 2)]:
            w = self.workflow(counts)
            self.assertTrue(w.handle_start())
            w.open_queue.assert_called_once()
            w.choose_batch.assert_not_called()
            w.step.assert_not_called()

    def test_empty_queue_requires_count_dialog_after_one_start(self):
        from unittest.mock import call
        w = self.workflow((0, 0))
        self.assertTrue(w.handle_start())
        self.assertEqual(w.step.call_args_list, [call('Recruitment.Start', click=True),
                                                call('Recruitment.ResumeCount')])

    def test_missing_dialog_does_not_repeat_start(self):
        from unittest.mock import call
        w = self.workflow((0, 0))
        w.step.side_effect = [None, StepTimeout('数量弹窗未出现')]
        with self.assertRaises(StepTimeout):
            w.handle_start()
        self.assertEqual(w.step.call_count, 2)
        w.open_queue.assert_not_called()

    def test_unreadable_queue_stops_without_clicking(self):
        w = self.workflow((0, 0))
        w.queue_counts.side_effect = ValueError('人数无法识别')
        with self.assertRaises(ValueError):
            w.handle_start()
        w.step.assert_not_called()
        w.choose_batch.assert_not_called()

class TrainingCollectionTests(unittest.TestCase):
    def replay(self, rewards, confirmation=False, resume=False):
        from workflow import Workflow
        w = Workflow.__new__(Workflow)
        w.home = Mock(return_value=True)
        states = ([] if resume else ['CollectAll']) + (['ConfirmCollection'] if confirmation else [])
        states += ['DismissReward'] * (max(1,rewards) if confirmation else rewards) + ['DispatchAll', 'Confirm']
        clicks = []

        def step(names, click=False):
            names = [names] if isinstance(names, str) else names
            current = 'GeneralTraining.' + states[0]
            if current not in names:
                raise StepTimeout('当前页面未出现预期按钮')
            if click:
                clicks.append(current)
                states.pop(0)
            return current

        w.step = Mock(side_effect=step)
        return w, clicks

    def test_collect_reward_then_dispatch(self):
        w, clicks = self.replay(1)
        self.assertTrue(w.training())
        self.assertEqual(clicks, ['GeneralTraining.' + name for name in
                                 ['CollectAll', 'DismissReward', 'DispatchAll', 'Confirm']])
        w.home.assert_called_once()

    def test_collect_without_reward_overlay_then_dispatch(self):
        w, clicks = self.replay(0)
        self.assertTrue(w.training())
        self.assertEqual(clicks, ['GeneralTraining.' + name for name in
                                 ['CollectAll', 'DispatchAll', 'Confirm']])

    def test_collection_dialog_before_reward_and_dispatch(self):
        w, clicks = self.replay(1, confirmation=True)
        self.assertTrue(w.training())
        self.assertEqual(clicks, ['GeneralTraining.' + name for name in
                                 ['CollectAll', 'ConfirmCollection', 'DismissReward', 'DispatchAll', 'Confirm']])

    def test_resume_from_collection_dialog(self):
        w, clicks = self.replay(0, confirmation=True, resume=True)
        self.assertTrue(w.training())
        self.assertEqual(clicks, ['GeneralTraining.' + name for name in
                                 ['ConfirmCollection', 'DismissReward', 'DispatchAll', 'Confirm']])

    def test_unknown_screen_after_collect_does_not_repeat_click(self):
        w, clicks = self.replay(0)
        original = w.step.side_effect

        def step(names, click=False):
            if clicks:
                raise StepTimeout('领取后界面无法识别')
            return original(names, click)

        w.step.side_effect = step
        with self.assertRaises(StepTimeout):
            w.training()
        self.assertEqual(clicks, ['GeneralTraining.CollectAll'])
        w.home.assert_not_called()


if __name__ == '__main__':
    unittest.main()
