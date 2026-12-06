import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'agent'))
from reclaim import ReclaimWorkflow, available_entries


class ReclaimTests(unittest.TestCase):
    def test_dots_count_only_certain_left_aligned_entries(self):
        image = np.full((720, 1280, 3), 70, dtype=np.uint8)
        self.assertEqual(available_entries(image), 0)
        for number, x in enumerate((578, 613, 648), 1):
            image[660:670, x - 5:x + 5] = 220
            self.assertEqual(available_entries(image), number)
        image[660:670, 573:583] = 70
        self.assertIsNone(available_entries(image))

    def test_stops_when_settlement_did_not_reduce_entries(self):
        workflow = ReclaimWorkflow.__new__(ReclaimWorkflow)
        workflow.root = ROOT
        workflow.snapshot = Mock()
        workflow.hit = Mock(return_value=True)
        workflow.step = Mock()
        workflow.settle = Mock()
        workflow.remaining_entries = Mock(side_effect=[3, 3])
        with patch('reclaim.active_event', return_value=True):
            self.assertTrue(workflow.reclaim())
        workflow.settle.assert_called_once()
        self.assertEqual(workflow.step.call_args_list, [
            call('Reclaim.Start', click=True),
            call('Reclaim.Back', click=True),
            call('Balance.ShanheReady'),
        ])

    def test_settlement_confirmation_is_only_clicked_when_detected(self):
        workflow = ReclaimWorkflow.__new__(ReclaimWorkflow)
        workflow.step = Mock(side_effect=[None, 'Reclaim.Result', None, 'Reclaim.Lobby'])
        workflow.settle()
        self.assertNotIn(call('Reclaim.Confirm', click=True), workflow.step.call_args_list)
        workflow.step.assert_any_call('Reclaim.Exit', click=True)
