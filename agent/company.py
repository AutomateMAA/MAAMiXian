"""Optional company collections and one daily barter-machine coin insertion."""
import logging
import time
from daily import DailyWorkflow
from workflow import StepTimeout

log = logging.getLogger('MaaMiXian')


class CompanyWorkflow(DailyWorkflow):
    def __init__(self, context, params, root):
        super().__init__(context, params, root)
        self.collect_resources = bool(params.get('collect_resources', True))
        self.collect_affinity = bool(params.get('collect_affinity', True))
        self.use_machine = bool(params.get('use_machine', True))

    def wait_optional(self, name, seconds=3):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if self.hit(name):
                return True
            time.sleep(.2)
        return False

    def dismiss(self, reward, ready):
        self.step(reward, click=True)
        for _ in range(4):
            if self.hit(reward):
                self.step(reward, click=True)
            elif self.hit(ready):
                return
            else:
                time.sleep(.25)
        raise StepTimeout('派遣公司奖励弹层未关闭')

    def collect(self, action, reward):
        self.step(action, click=True)
        if self.wait_optional(reward, 4):
            self.dismiss(reward, 'Company.Ready')
        else:
            log.info('%s 未出现领取奖励，可能暂无可领取内容', action)
            self.step('Company.Ready')

    def machine(self):
        self.step('Company.Office', click=True)
        self.step('Company.OfficeReady')
        if not self.wait_optional('Company.Gift', 2):
            log.info('易物机没有礼物标记，跳过')
            return
        self.step('Company.Gift', click=True)
        self.step('Company.Coin')
        remaining = self.read_int('Company.MachineRemaining')
        if remaining <= 0:
            log.info('易物机今日次数已用完，关闭窗口')
            self.step('Company.CloseMachine', click=True)
            self.step('Company.OfficeReady')
            return
        # One insertion only, even if the game exposes multiple attempts.
        self.step('Company.Coin', click=True)
        self.step('Daily.Reward')
        self.dismiss('Daily.Reward', 'Company.OfficeReady')

    def home(self):
        if self.hit('Company.OfficeReady'):
            if self.hit('Daily.Reward'):
                self.dismiss('Daily.Reward', 'Company.OfficeReady')
            if self.hit('Company.CloseMachine'):
                self.step('Company.CloseMachine', click=True)
            self.step('Company.OfficeBack', click=True)
            self.step('Company.Ready')
        if self.hit('Company.Ready'):
            if self.hit('Company.AffinityReward'):
                self.dismiss('Company.AffinityReward', 'Company.Ready')
            if self.hit('Daily.Reward'):
                self.dismiss('Daily.Reward', 'Company.Ready')
            self.step('Company.Back', click=True)
            self.step('Recruitment.VerifyHome')
            return True
        return super().home()

    def company(self):
        log.info('派遣公司开关：收取资源=%s，获取感应=%s，博行易物机=%s',
                 self.collect_resources,self.collect_affinity,self.use_machine)
        if not any((self.collect_resources, self.collect_affinity, self.use_machine)):
            log.info('派遣公司三个开关均已关闭，跳过')
            return True
        self.step('Tea.Company', click=True)
        self.step('Company.Ready')
        if self.collect_resources:
            self.collect('Company.Resources', 'Daily.Reward')
        if self.collect_affinity:
            self.collect('Company.Affinity', 'Company.AffinityReward')
        if self.use_machine:
            self.machine()
        return self.home()
