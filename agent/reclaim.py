"""Play reclamation rounds or spend entries through early settlement."""

import json
import logging
import time

import numpy as np

from balanced import active_event
from daily import DailyWorkflow
from reclaim_board import SIZE, clear_lines, drag_target, read_board, read_piece, recovery_move
from workflow import StepTimeout

log = logging.getLogger('MaaMiXian')


def available_entries(image):
    """Classify the three lobby dots, returning None for ambiguous frames."""
    values = []
    for x in (578, 613, 648):
        dot = image[657:674, x - 8:x + 9, :3]
        glowing = ((dot[:, :, 1] >= 132) & (dot[:, :, 2] >= 132)).mean()
        dark = (dot.max(axis=2) <= 110).mean()
        if glowing >= .29:
            values.append(True)
        elif glowing <= .06 and dark >= .55:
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
        deadline = time.monotonic() + self.step_ms / 1000
        previous = None
        while time.monotonic() < deadline:
            image = self.snapshot()
            count = available_entries(image) if self.hit('Reclaim.Lobby', image) else None
            if count is not None and count == previous:
                return count
            previous = count
            time.sleep(.3)
        raise StepTimeout('垦荒体力点识别不稳定')

    def settle(self):
        self.step('Reclaim.Settle', click=True)
        state = self.step(['Reclaim.Result', 'Reclaim.ConfirmTitle'])
        if state == 'Reclaim.ConfirmTitle':
            self.step('Reclaim.Confirm', click=True)
            if self.step(['Reclaim.Result', 'Reclaim.Lobby']) == 'Reclaim.Lobby':
                return
        self.exit_result()

    def exit_result(self):
        self.step('Reclaim.Exit', click=True)
        if self.step(['Reclaim.Lobby', 'Daily.Reward']) == 'Daily.Reward':
            self.step('Daily.Reward', click=True)
            self.step('Reclaim.Lobby')

    def board_state(self):
        """Wait for the tray and board to stop changing after a placement."""
        previous = None
        reason = '未认出棋盘'
        deadline = time.monotonic() + self.step_ms / 1000
        while time.monotonic() < deadline:
            image = self.snapshot()
            if self.hit('Reclaim.Result', image):
                return 'result', 0, (), image
            if self.hit('Reclaim.Settle', image):
                board = read_board(image)
                tray = tuple(piece for slot in range(3) if (piece := read_piece(image, slot)))
                reason = ('棋盘有过多不确定格' if board is None else
                          '暂未识别到候选地块' if not tray else '棋盘或地块仍在变化')
                key = board, tuple((piece.slot, piece.cells) for piece in tray)
                if board is not None and tray and key == previous:
                    return 'board', board, tray, image
                previous = key
            else:
                previous = None
            time.sleep(.3)
        log.warning('垦荒棋盘读取超时：%s', reason)
        return 'unknown', 0, (), None

    def drag_piece(self, piece, row, col, retry):
        destination = drag_target(piece, row, col, retry)
        # Keep the entire touch gesture inside the framework. Splitting it
        # around a screenshot caused a native access violation on MuMu.
        self.remaining()
        result = self.ctx.run_task('Reclaim.Drag', {'Reclaim.Drag': {
            'begin': list(piece.source),
            'end': list(destination),
        }})
        if result is None or not result.status.succeeded:
            raise StepTimeout('垦荒地块拖动失败')
        time.sleep(.85)

    def play_high_score(self):
        self.step('Reclaim.Settle')  # Verify the board, without clicking settlement.
        state, board, tray, _ = self.board_state()
        misses = []
        moves = 0
        stagnant = 0
        reason = '棋盘读数未稳定'
        deadline = time.monotonic() + 900
        while state == 'board' and time.monotonic() < deadline:
            move = recovery_move(board, tray, misses)
            if move is None:
                # A manual placement or a refill may be in progress. Keep
                # reading the board while waiting for the natural result.
                time.sleep(.5)
                state, updated, next_tray, _ = self.board_state()
                if state != 'board':
                    break
                before = board, tuple((p.slot, p.cells) for p in tray)
                after = updated, tuple((p.slot, p.cells) for p in next_tray)
                if before != after:
                    board, tray = updated, next_tray
                    misses.clear()
                    stagnant = 0
                    log.info('等待结算期间棋盘已变化，继续规划垦荒落点')
                    continue
                stagnant += 1
                if stagnant >= 8:
                    reason = '未找到可靠落点'
                    break
                continue
            piece, row, col = move
            key = (piece.slot, row, col)
            retry = misses.count(key)
            self.drag_piece(piece, row, col, retry)
            state, updated, next_tray, _ = self.board_state()
            if state != 'board':
                break
            signature = lambda items: tuple((item.slot, item.cells) for item in items)
            if updated != board or signature(next_tray) != signature(tray):
                moves += 1
                stagnant = 0
                misses.clear()
                placed = sum(1 << ((row + r) * SIZE + col + c) for r, c in piece.cells)
                expected, lines = clear_lines(board | placed)
                if updated == expected:
                    log.info('垦荒第 %d 块：牌槽 %d，落点 %d 行 %d 列，消除 %d 行列',
                             moves, piece.slot + 1, row + 1, col + 1, lines)
                else:
                    log.info('放置后棋盘与预期不同，按实况重新规划')
            else:
                misses.append(key)
                log.info('牌槽 %d 拖到 %d 行 %d 列未改变棋盘，尝试其他落点或地块',
                         piece.slot + 1, row + 1, col + 1)
                if len(misses) >= 10:
                    reason = '连续放置未改变棋盘'
                    break
            board, tray = updated, next_tray
        if state == 'result':
            self.exit_result()
        else:
            if time.monotonic() >= deadline:
                reason = '达到单局运行时限'
            raise StepTimeout(f'垦荒高分模式已放置 {moves} 块：{reason}，保留当前对局')

    def reclaim(self):
        config = json.loads((self.root / 'resource/config/event_farming.json').read_text(encoding='utf-8'))
        if config['name'] != '山河有灵' or not active_event(config):
            log.info('山河有灵不在活动期，跳过垦荒拓野')
            return True
        image = self.snapshot()
        if self.hit('Reclaim.Result', image):
            self.exit_result()
        elif self.hit('Reclaim.ConfirmTitle', image):
            self.step('Reclaim.CancelSettle', click=True)
            if self.high_score:
                self.play_high_score()
            else:
                self.settle()
        elif self.hit('Reclaim.Settle', image):
            log.info('继续上次未完成的垦荒对局')
            if self.high_score:
                self.play_high_score()
            else:
                self.settle()
        elif not self.hit('Reclaim.Lobby', image):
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
