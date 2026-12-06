"""Play reclamation rounds or spend entries through early settlement."""

import json
import logging
import time

import numpy as np

from balanced import active_event
from daily import DailyWorkflow
from reclaim_board import (
    SIZE, STEP, best_move, clear_lines, grid_center, pixel_bounds, read_board, read_piece,
)
from workflow import StepTimeout

log = logging.getLogger('MaaMiXian')


def available_entries(image):
    """Classify the three lobby dots, returning None for ambiguous frames."""
    values = []
    for x in (578, 613, 648):
        center = image[660:670, x - 5:x + 5, :3]
        brightness = float(np.median(center.max(axis=2)))
        if brightness >= 140:
            values.append(True)
        elif brightness <= 110:
            values.append(False)
        else:
            return None
    if values != sorted(values, reverse=True):
        return None
    return sum(values)


class ReclaimWorkflow(DailyWorkflow):
    def __init__(self, context, params, root):
        super().__init__(context, params, root)
        self.high_score = params.get('reclaim_mode') == 'high_score'

    def remaining_entries(self):
        self.step('Reclaim.Lobby')
        first = available_entries(self.snapshot())
        time.sleep(.3)
        second = available_entries(self.snapshot())
        if first != second or second is None:
            raise StepTimeout('垦荒体力点识别不稳定')
        return second

    def settle(self):
        self.step('Reclaim.Settle', click=True)
        state = self.step(['Reclaim.Result', 'Reclaim.ConfirmTitle'])
        if state == 'Reclaim.ConfirmTitle':
            self.step('Reclaim.Confirm', click=True)
            self.step('Reclaim.Result')
        self.exit_result()

    def exit_result(self):
        self.step('Reclaim.Exit', click=True)
        if self.step(['Reclaim.Lobby', 'Daily.Reward']) == 'Daily.Reward':
            self.step('Daily.Reward', click=True)
            self.step('Reclaim.Lobby')

    def board_state(self):
        """Wait for the tray and board to stop changing after a placement."""
        previous = None
        deadline = time.monotonic() + self.step_ms / 1000
        while time.monotonic() < deadline:
            image = self.snapshot()
            if self.hit('Reclaim.Result', image):
                return 'result', 0, (), image
            if self.hit('Reclaim.Settle', image):
                board = read_board(image)
                tray = tuple(piece for slot in range(3) if (piece := read_piece(image, slot)))
                key = board, tuple((piece.slot, piece.cells) for piece in tray)
                if board is not None and tray and key == previous:
                    return 'board', board, tray, image
                previous = key
            else:
                previous = None
            time.sleep(.3)
        return 'unknown', 0, (), None

    def drag_piece(self, piece, row, col, before, retry):
        controller = self.ctx.tasker.controller
        source_x, source_y = piece.source
        grab_row, grab_col = piece.grab
        dest_x, dest_y = grid_center(row + grab_row, col + grab_col)
        if not controller.post_touch_down(source_x, source_y).wait().succeeded:
            raise StepTimeout('未能拿起垦荒地块')
        try:
            probe_x, probe_y = 325, 385
            if not controller.post_touch_move(probe_x, probe_y).wait().succeeded:
                raise StepTimeout('垦荒地块拖动失败')
            time.sleep(.2)
            held = self.snapshot()
            # Measure the drag image off the board so row highlights do not
            # interfere. Its center need not coincide with the touch point.
            x0, y0 = 118, 181
            delta = np.abs(
                held[y0:590, x0:533, :3].astype(np.int16)
                - before[y0:590, x0:533, :3]
            )
            box = pixel_bounds(delta.max(axis=2) > 28, minimum=17)
            offset_x, offset_y = 0, (24 if retry % 2 == 0 else 0)
            if box is not None:
                x1, y1, x2, y2 = box
                width = (max(c for _, c in piece.cells) + 1) * STEP
                height = (max(r for r, _ in piece.cells) + 1) * STEP
                if abs(x2 - x1 - width) <= 15 and abs(y2 - y1 - height) <= 15:
                    offset_x = round(probe_x - (x0 + x1 + (grab_col + .5) * STEP))
                    offset_y = round(probe_y - (y0 + y1 + (grab_row + .5) * STEP))
            if abs(offset_x) > STEP or abs(offset_y) > STEP:
                raise StepTimeout('地块拖动偏移异常')
            if not controller.post_touch_move(dest_x + offset_x, dest_y + offset_y).wait().succeeded:
                raise StepTimeout('未能将地块移到棋盘')
            time.sleep(.32)
        finally:
            released = controller.post_touch_up().wait().succeeded
        if not released:
            raise StepTimeout('未能放下垦荒地块')
        time.sleep(.85)

    def play_high_score(self):
        self.step('Reclaim.Settle')  # Verify the board, without clicking settlement.
        state, board, tray, image = self.board_state()
        misses = []
        moves = 0
        deadline = time.monotonic() + 900
        while state == 'board' and time.monotonic() < deadline:
            move = best_move(board, tray, misses)
            if move is None:
                # The game shows the result automatically when no pieces fit.
                try:
                    self.step('Reclaim.Result')
                except StepTimeout:
                    if self.ctx.tasker.stopping:
                        raise
                else:
                    self.exit_result()
                    return
                break
            piece, row, col = move
            self.drag_piece(piece, row, col, image, len(misses))
            state, updated, next_tray, image = self.board_state()
            if state != 'board':
                break
            signature = lambda items: tuple((item.slot, item.cells) for item in items)
            if updated != board or signature(next_tray) != signature(tray):
                moves += 1
                misses.clear()
                placed = sum(1 << ((row + r) * SIZE + col + c) for r, c in piece.cells)
                expected, lines = clear_lines(board | placed)
                if updated == expected:
                    log.info('垦荒第 %d 块：牌槽 %d，落点 %d 行 %d 列，消除 %d 行列',
                             moves, piece.slot + 1, row + 1, col + 1, lines)
                else:
                    log.info('放置后棋盘与预期不同，按实况重新规划')
            else:
                misses.append((piece.slot, row, col))
                if len(misses) >= 4:
                    log.warning('连续放置未改变棋盘，停止拖动')
                    break
            board, tray = updated, next_tray
        if state == 'result':
            self.exit_result()
        else:
            log.info('垦荒高分模式结束，已确认放置 %d 块', moves)
            self.settle()

    def reclaim(self):
        config = json.loads((self.root / 'resource/config/event_farming.json').read_text(encoding='utf-8'))
        if config['name'] != '山河有灵' or not active_event(config):
            log.info('山河有灵不在活动期，跳过垦荒拓野')
            return True
        image = self.snapshot()
        if not self.hit('Reclaim.Lobby', image):
            if not self.hit('Balance.ShanheReady', image):
                self.step('Recruitment.VerifyHome')
                self.step('Balance.ShanheEntry', click=True)
                self.step('Balance.ShanheReady')
            self.step('Reclaim.Open', click=True)

        remaining = self.remaining_entries()
        log.info('垦荒拓野当前可用次数：%d', remaining)
        for _ in range(remaining):
            self.step('Reclaim.Start', click=True)
            if self.high_score:
                self.play_high_score()
            else:
                self.settle()
            updated = self.remaining_entries()
            if updated >= remaining:
                log.warning('垦荒体力未减少，停止继续开局')
                break
            remaining = updated
            if not remaining:
                break
        self.step('Reclaim.Back', click=True)
        self.step('Balance.ShanheReady')
        return True
