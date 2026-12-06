"""Spend available reclamation entries using the game's early settlement."""

import json
import logging
import time

import numpy as np

from balanced import active_event
from daily import DailyWorkflow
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
        self.step('Reclaim.Exit', click=True)
        if self.step(['Reclaim.Lobby', 'Daily.Reward']) == 'Daily.Reward':
            self.step('Daily.Reward', click=True)
            self.step('Reclaim.Lobby')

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
