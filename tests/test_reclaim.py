import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'agent'))
from reclaim import ReclaimWorkflow, available_entries
from reclaim_board import COLS, ROWS, Piece, best_move, clear_lines, drag_target, grid_center, placements, read_board, recovery_move
from workflow import StepTimeout


class ReclaimTests(unittest.TestCase):
    def test_high_score_keeps_playing_past_fifteen_minutes(self):
        workflow = ReclaimWorkflow.__new__(ReclaimWorkflow)
        workflow.step = Mock()
        workflow.drag_piece = Mock()
        workflow.exit_result = Mock()
        piece = Piece(0, ((0, 0),), (1138, 175))
        workflow.board_state = Mock(side_effect=[
            ('board', 0, (piece,), None),
            ('board', 1, (piece,), None),
            ('result', 0, (), None),
        ])
        with patch('reclaim.time.monotonic', side_effect=[0, 1, 901, 902]):
            workflow.play_high_score()
        self.assertEqual(workflow.drag_piece.call_count, 2)
        workflow.exit_result.assert_called_once()

    def test_drag_target_centers_preview_even_when_grabbed_at_edge(self):
        elbow = Piece(0, ((0, 2), (1, 2), (2, 0), (2, 1), (2, 2)), (1168, 175))
        self.assertEqual(drag_target(elbow, 4, 3, 0), (705, 578))
        self.assertEqual(drag_target(elbow, 4, 3, 1), (705, 554))

    def test_drag_target_at_board_edges_matches_measured_preview(self):
        zigzag = Piece(0, ((0, 0), (0, 1), (1, 1), (1, 2)), (1140, 161))
        rectangle = Piece(1, ((0, 0), (0, 1), (1, 0), (1, 1), (2, 0), (2, 1)), (1126, 379))
        corner = Piece(2, ((0, 0), (0, 1), (1, 1)), (1127, 568))
        for piece, row, col, destination in (
            (zigzag, 0, 0, (516, 285)),
            (rectangle, 0, 5, (800, 326)),
            (corner, 6, 0, (485, 663)),
        ):
            with self.subTest(piece=piece):
                self.assertEqual(drag_target(piece, row, col, 0), destination)

    def test_manual_placement_during_no_move_wait_can_resume_round(self):
        workflow = ReclaimWorkflow.__new__(ReclaimWorkflow)
        workflow.step = Mock()
        workflow.settle = Mock()
        workflow.exit_result = Mock()
        workflow.drag_piece = Mock()
        piece = Piece(1, ((0, 0), (0, 1), (1, 0), (1, 1), (2, 0), (2, 1)), (1126, 379))
        workflow.board_state = Mock(side_effect=[
            ('board', (1 << 64) - 1, (piece,), None),
            ('board', 0, (piece,), None),
            ('result', 0, (), None),
        ])
        with patch('reclaim.time.sleep'):
            workflow.play_high_score()
        workflow.drag_piece.assert_called_once()
        workflow.exit_result.assert_called_once()
        workflow.settle.assert_not_called()

    def test_dark_centers_on_planted_tiles_do_not_invalidate_board(self):
        image = np.full((720, 1280, 3), 94, dtype=np.uint8)
        for col in range(3, 8):
            x, y = grid_center(7, col)
            image[y - 23:y + 24, x - 23:x + 24] = [38, 147, 86]
            image[y - 15:y + 16, x - 15:x + 16] = [41, 62, 50]
        self.assertEqual(read_board(image), 0b11111000 << 56)

    def test_dots_count_only_certain_left_aligned_entries(self):
        image = np.full((720, 1280, 3), 70, dtype=np.uint8)
        self.assertEqual(available_entries(image), 0)
        for number, x in enumerate((578, 613, 648), 1):
            image[660:670, x - 5:x + 5] = 220
            self.assertEqual(available_entries(image), number)
        image[660:670, 573:583] = 70
        self.assertIsNone(available_entries(image))

    def test_lobby_waits_for_two_matching_reads_after_animation(self):
        workflow = ReclaimWorkflow.__new__(ReclaimWorkflow)
        workflow.step_ms = 5000
        workflow.step = Mock()
        workflow.hit = Mock(return_value=True)
        workflow.snapshot = Mock(return_value=np.zeros((720, 1280, 3)))
        with patch('reclaim.available_entries', side_effect=[None, 1, 2, 2]), patch('reclaim.time.sleep'):
            self.assertEqual(workflow.remaining_entries(), 2)
        self.assertEqual(workflow.snapshot.call_count, 4)

    def test_stops_when_settlement_did_not_reduce_entries(self):
        workflow = ReclaimWorkflow.__new__(ReclaimWorkflow)
        workflow.root = ROOT
        workflow.high_score = False
        workflow.snapshot = Mock()
        workflow.hit = Mock(side_effect=lambda name, _: name == 'Reclaim.Lobby')
        workflow.step = Mock()
        workflow.settle = Mock()
        workflow.remaining_entries = Mock(side_effect=[3, 3])
        with patch('reclaim.json.loads', return_value={'name': '山河有灵'}), patch('reclaim.active_event', return_value=True):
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

    def test_count_mode_repeats_until_lobby_entries_are_empty(self):
        workflow = ReclaimWorkflow.__new__(ReclaimWorkflow)
        workflow.root = ROOT
        workflow.high_score = False
        workflow.snapshot = Mock()
        workflow.hit = Mock(side_effect=lambda name, _: name == 'Reclaim.Lobby')
        workflow.step = Mock()
        workflow.settle = Mock()
        workflow.remaining_entries = Mock(side_effect=[2, 1, 0])
        with patch('reclaim.json.loads', return_value={'name': '山河有灵'}), patch('reclaim.active_event', return_value=True):
            self.assertTrue(workflow.reclaim())
        self.assertEqual(workflow.settle.call_count, 2)
        self.assertEqual(workflow.step.call_args_list, [
            call('Reclaim.Start', click=True),
            call('Reclaim.Start', click=True),
            call('Reclaim.Back', click=True),
            call('Balance.ShanheReady'),
        ])

    def test_clear_intersecting_row_and_column_together(self):
        board = ROWS[0] | COLS[0] | (1 << 9)
        self.assertEqual(clear_lines(board), (1 << 9, 2))

    def test_planner_can_place_small_piece_first_to_make_room(self):
        board = ROWS[0] ^ 1
        single = Piece(0, ((0, 0),), (0, 0))
        bar = Piece(1, tuple((0, col) for col in range(5)), (0, 0))
        piece, row, col = best_move(board, (single, bar))
        self.assertEqual((piece.slot, row, col), (0, 0, 0))
        mask = next(mask for r, c, mask in placements(piece.cells) if (r, c) == (row, col))
        self.assertEqual(board & mask, 0)

    def test_failed_preferred_placement_switches_to_other_piece(self):
        rows = ('##..#..#', '##.#####', '#.####.#', '..#.##.#',
                '##..##.#', '###.....', '#.......', '##...###')
        board = sum(1 << (r * 8 + c) for r, line in enumerate(rows)
                    for c, cell in enumerate(line) if cell == '#')
        elbow = Piece(0, ((0, 2), (1, 2), (2, 0), (2, 1), (2, 2)), (0, 0))
        zigzag = Piece(2, ((0, 0), (0, 1), (1, 1), (1, 2)), (0, 0))
        piece, row, col = recovery_move(board, (elbow, zigzag), [])
        self.assertEqual(piece.slot, 0)
        next_piece, next_row, next_col = recovery_move(board, (elbow, zigzag), [(piece.slot, row, col)])
        self.assertEqual(next_piece.slot, 2)
        mask = next(m for r, c, m in placements(next_piece.cells) if (r, c) == (next_row, next_col))
        self.assertEqual(board & mask, 0)

    def test_high_score_runs_instead_of_immediate_settlement(self):
        workflow = ReclaimWorkflow.__new__(ReclaimWorkflow)
        workflow.root = ROOT
        workflow.high_score = True
        workflow.snapshot = Mock()
        workflow.hit = Mock(side_effect=lambda name, _: name == 'Reclaim.Lobby')
        workflow.step = Mock()
        workflow.settle = Mock()
        workflow.play_high_score = Mock()
        workflow.remaining_entries = Mock(side_effect=[1, 0])
        with patch('reclaim.json.loads', return_value={'name': '山河有灵'}), patch('reclaim.active_event', return_value=True):
            self.assertTrue(workflow.reclaim())
        workflow.play_high_score.assert_called_once()
        workflow.settle.assert_not_called()

    def test_drag_posts_single_native_swipe(self):
        workflow = ReclaimWorkflow.__new__(ReclaimWorkflow)
        workflow.remaining = Mock()
        workflow.ctx = Mock()
        piece = Piece(0, ((0, 0),), (1138, 175))
        with patch('reclaim.time.sleep'):
            workflow.drag_piece(piece, 0, 0, 0)
        workflow.ctx.run_task.assert_called_once_with('Reclaim.Drag', {'Reclaim.Drag': {
            'begin': [1138, 175], 'end': [453, 243],
        }})
        self.assertEqual(workflow.ctx.tasker.controller.mock_calls, [])

    def test_high_score_keeps_game_open_when_board_read_times_out(self):
        workflow = ReclaimWorkflow.__new__(ReclaimWorkflow)
        workflow.step = Mock()
        workflow.settle = Mock()
        piece = Piece(0, ((0, 0),), (1138, 175))
        workflow.board_state = Mock(side_effect=[
            ('board', 0, (piece,), None), ('unknown', 0, (), None),
        ])
        workflow.drag_piece = Mock()
        with self.assertRaisesRegex(StepTimeout, '保留当前对局'):
            workflow.play_high_score()
        workflow.drag_piece.assert_called_once()
        workflow.settle.assert_not_called()

    def test_high_score_cancels_existing_early_settlement_dialog(self):
        workflow = ReclaimWorkflow.__new__(ReclaimWorkflow)
        workflow.root = ROOT
        workflow.high_score = True
        workflow.snapshot = Mock()
        workflow.hit = Mock(side_effect=lambda name, _: name == 'Reclaim.ConfirmTitle')
        workflow.step = Mock()
        workflow.play_high_score = Mock()
        workflow.remaining_entries = Mock(return_value=0)
        with patch('reclaim.json.loads', return_value={'name': '山河有灵'}), patch('reclaim.active_event', return_value=True):
            self.assertTrue(workflow.reclaim())
        workflow.step.assert_any_call('Reclaim.CancelSettle', click=True)
        self.assertNotIn(call('Reclaim.Confirm', click=True), workflow.step.call_args_list)
        workflow.play_high_score.assert_called_once()
