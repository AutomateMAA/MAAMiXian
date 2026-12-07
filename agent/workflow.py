"""Run Pipeline steps with bounded waits; keep decisions separate from image assets."""
import copy
import json
import logging
import time
from pathlib import Path
from planner import Plan, integer

log = logging.getLogger('MaaMiXian')


class StepTimeout(RuntimeError):
    pass


class Workflow:
    def __init__(self, context, params, root):
        self.ctx = context
        self.root = root
        self.nodes = {}
        for path in (root / 'resource/pipeline').glob('*.json'):
            self.nodes.update(json.loads(path.read_text(encoding='utf-8-sig')))
        self.step_ms = int(params.get('step_timeout_ms', 5000))
        self.delay_ms = int(params.get('click_delay_ms', 500))
        total = int(params.get('total_timeout_s', 0))
        if not 1000 <= self.step_ms <= 300000 or not 100 <= self.delay_ms <= 5000 or total < 0:
            raise ValueError('执行设置超出允许范围')
        self.deadline = time.monotonic() + total if total else None
        self.plan = Plan(bool(params.get('speedup', False)), int(params.get('speedup_rounds', 0)))
        if self.plan.limit < 0:
            raise ValueError('加速次数不能为负')
        self.pending = None
        self.batch = None
        self.result_clicks = 0
        self.reward_clicks = 0

    def remaining(self):
        if self.ctx.tasker.stopping:
            raise StepTimeout('用户已停止任务')
        if self.deadline is None:
            return self.step_ms
        value = min(self.step_ms, int((self.deadline - time.monotonic()) * 1000))
        if value <= 0:
            raise StepTimeout('任务总超时')
        return value

    def snapshot(self):
        self.remaining()
        job = self.ctx.tasker.controller.post_screencap().wait()
        if not job.succeeded:
            raise StepTimeout('获取截图失败')
        return job.get()

    def step(self, names, click=False):
        names = [names] if isinstance(names, str) else names
        overrides = {'Agent.Wait': {'recognition': 'DirectHit', 'action': 'DoNothing',
                     'next': names, 'on_error': [], 'timeout': self.remaining(), 'rate_limit': 250,
                     'pre_delay': 0, 'post_delay': 0}}
        for name in names:
            node = copy.deepcopy(self.nodes[name])
            node.update(next=[], on_error=[], max_hit=1000000)
            if click:
                if node.get('action') != 'Click':
                    raise ValueError(f'节点不是点击动作: {name}')
                if name != 'Recruitment.Skip':
                    node['pre_delay'] = max(200, node.get('pre_delay', 0))
                    minimum = node.get('post_delay', 0) if name in ('GeneralTraining.Confirm', 'Recruitment.CloseResult') else 0
                    node['post_delay'] = max(self.delay_ms, minimum)
            else:
                node.update(action='DoNothing', pre_delay=0, post_delay=0)
                node.pop('pre_wait_freezes', None)
                node.pop('repeat', None)
            overrides[name] = node
        result = self.ctx.run_task('Agent.Wait', overrides)
        if result is None or not result.status.succeeded:
            raise StepTimeout('等待界面超时: ' + ', '.join(names))
        matched = next((n.name for n in reversed(result.nodes) if n.name in names and n.completed), None)
        if matched is None:
            raise StepTimeout('未取得识别结果')
        log.info('界面节点: %s', matched)
        return matched

    def read_int(self, name):
        # Two independent captures must agree before any resource expenditure.
        values = []
        for _ in range(2):
            image = self.snapshot()
            result = self.ctx.run_recognition(name, image)
            if result is None or not result.hit or result.best_result is None:
                raise ValueError('数字识别失败: ' + name)
            values.append(integer(result.best_result.text))
            time.sleep(.1)
        if values[0] != values[1]:
            raise ValueError('数字尚未稳定: ' + name)
        return values[0]

    def counts(self):
        tickets = self.read_int('Recruitment.ReadTickets')
        accelerators = self.read_int('Recruitment.ReadAccelerators') if self.plan.enabled else 0
        log.info('征集道具=%d, 加速道具=%d, 已加速轮数=%d', tickets, accelerators, self.plan.rounds)
        return tickets, accelerators

    def choose_batch(self):
        tickets, accelerators = self.counts()
        self.batch = self.plan.batch(tickets, accelerators)
        log.info('本批征集数量=%d', self.batch)
        return self.batch

    def queue_counts(self):
        running = self.read_int('Recruitment.ReadRunningCount')
        completed = self.read_int('Recruitment.ReadCompletedCount')
        if not 0 <= running <= 4 or not 0 <= completed <= 4 or running + completed > 4:
            raise ValueError('无法确认队列人数，停止点击开始征集')
        log.info('队列人数: 征集中=%d, 已完成=%d', running, completed)
        return running, completed

    def open_queue(self):
        self.step('Recruitment.OpenQueue', click=True)
        # Verify the queue page appeared; never treat clicking the arrow as success.
        self.step(['Recruitment.Collect', 'Recruitment.Running'])

    def handle_start(self):
        running, completed = self.queue_counts()
        if running + completed:
            log.info('已有征集队列，先点击右侧箭头进入队列页')
            self.open_queue()
            return True
        if not self.choose_batch():
            log.info('征集道具已用完')
            return False
        self.step('Recruitment.Start', click=True)
        # Require the actual count dialog before continuing, avoiding repeated Start clicks.
        self.step('Recruitment.ResumeCount')
        return True

    def verify_dispatch(self, target):
        deadline = time.monotonic() + self.remaining() / 1000
        while time.monotonic() < deadline:
            name = self.step(['Recruitment.Running', 'Recruitment.Start'])
            if name == 'Recruitment.Running':
                return
            running, completed = self.queue_counts()
            if running + completed >= target:
                self.open_queue()
                return
            # Do not click Start again while the server is updating the queue count.
            time.sleep(.25)
        raise StepTimeout('提交后未确认征集队列，停止重复开始')

    def select_count(self):
        target = self.batch if self.batch is not None else self.choose_batch()
        if not target:
            self.step('Recruitment.CancelCount', click=True)
            return False
        for _ in range(9):
            current = self.read_int('Recruitment.ReadSelectedCount')
            if not 1 <= current <= 4:
                raise ValueError('弹窗征集数量超出 1~4')
            if current == target:
                # Re-read before submitting, never infer selection from number of clicks.
                if self.read_int('Recruitment.ReadSelectedCount') != target:
                    raise ValueError('提交前数量发生变化')
                self.step('Recruitment.ConfirmCount', click=True)
                self.verify_dispatch(target)
                self.batch = None
                return True
            self.step('Recruitment.Plus' if current < target else 'Recruitment.Minus', click=True)
        raise StepTimeout('无法调整征集数量')

    def accelerate(self):
        if not self.plan.can_accelerate():
            return False
        available = self.read_int('Recruitment.ReadAccelerators')
        if available == 0:
            log.info('加速道具已用完')
            return False
        self.step('Recruitment.AccelerateAll', click=True)
        self.step('Recruitment.AccelerationDialog')
        cost = self.read_int('Recruitment.ReadAccelerationCost')
        if cost > available:
            log.info('一键加速要求 %d 个道具，库存只有 %d，取消', cost, available)
            self.step('Recruitment.CancelAcceleration', click=True)
            return False
        self.plan.validate_cost(cost, available)
        self.step('Recruitment.ConfirmAcceleration', click=True)
        self.pending = (available, cost)
        # Wait for actual completed results. Do not confirm acceleration a second time.
        self.step('Recruitment.Collect')
        after = self.read_int('Recruitment.ReadAccelerators')
        self.plan.acknowledge(available, after, cost)
        self.pending = None
        log.info('加速成功，第 %d 轮，消耗 %d，剩余 %d', self.plan.rounds, cost, after)
        return True

    def recruitment(self):
        states = ['Recruitment.ResumeCount', 'Recruitment.DismissReward', 'Recruitment.CloseResult',
                  'Recruitment.AccelerationDialog', 'Recruitment.Collect', 'Recruitment.Running',
                  'Recruitment.QueueFull', 'Recruitment.Start', 'Recruitment.Skip', 'Recruitment.Open']
        while True:
            name = self.step(states)
            if name == 'Recruitment.Open':
                self.step(name, click=True)
            elif name == 'Recruitment.Collect':
                self.result_clicks = self.reward_clicks = 0
                self.step(name, click=True)
                self.step(['Recruitment.Skip', 'Recruitment.CloseResult', 'Recruitment.DismissReward', 'Recruitment.Start'])
            elif name == 'Recruitment.Skip':
                self.step(name, click=True)
            elif name == 'Recruitment.CloseResult':
                self.result_clicks += 1
                if self.result_clicks > 3:
                    raise StepTimeout('结果确认重试达到上限')
                self.step(name, click=True)
            elif name == 'Recruitment.DismissReward':
                self.reward_clicks += 1
                if self.reward_clicks > 3:
                    raise StepTimeout('奖励弹层重试达到上限')
                self.step(name, click=True)
            elif name == 'Recruitment.QueueFull':
                log.info('OCR识别到征集队列已满，切换到队列页')
                self.open_queue()
            elif name == 'Recruitment.Start':
                if not self.handle_start():
                    break
            elif name == 'Recruitment.ResumeCount':
                if not self.select_count():
                    break
            elif name == 'Recruitment.AccelerationDialog':
                # An unconfirmed dialog from a previous run has no trusted cost snapshot.
                self.step('Recruitment.CancelAcceleration', click=True)
                if not self.plan.can_accelerate():
                    break
            elif name == 'Recruitment.Running':
                if not self.accelerate():
                    break
        return self.home()

    def training(self):
        states = ['GeneralTraining.ConfirmCollection', 'GeneralTraining.DismissReward', 'GeneralTraining.CollectAll',
                  'GeneralTraining.DispatchAll', 'GeneralTraining.Confirm',
                  'GeneralTraining.OpenCourse', 'GeneralTraining.OpenTraining']
        reward_clicks = 0
        for _ in range(12):
            name = self.step(states)
            self.step(name, click=True)
            if name == 'GeneralTraining.Confirm':
                return self.home()
            if name == 'GeneralTraining.CollectAll':
                # Require the reward prompt or a changed button before proceeding.
                # Never repeatedly collect while the reward animation is playing.
                self.step(['GeneralTraining.ConfirmCollection', 'GeneralTraining.DismissReward',
                           'GeneralTraining.DispatchAll'])
            elif name == 'GeneralTraining.ConfirmCollection':
                # A reward layer may leave the map visible underneath. Its first
                # click must dismiss the layer, never count as opening dispatch.
                self.step('GeneralTraining.DismissReward', click=True)
                for _ in range(3):
                    after = self.step(['GeneralTraining.DismissReward', 'GeneralTraining.DispatchAll'])
                    if after == 'GeneralTraining.DispatchAll':
                        break
                    self.step('GeneralTraining.DismissReward', click=True)
                else:
                    raise StepTimeout('外勤奖励层点击后仍未关闭')
            elif name == 'GeneralTraining.DispatchAll':
                self.step('GeneralTraining.Confirm')
            elif name == 'GeneralTraining.DismissReward':
                reward_clicks += 1
                if reward_clicks >= 3:
                    self.step('GeneralTraining.DispatchAll')
        raise StepTimeout('通识外勤状态切换达到上限')

    def home(self):
        # Give recovery its own bounded budget even when the main deadline expired.
        self.deadline = time.monotonic() + min(self.step_ms / 1000, 20)
        states = ['Recruitment.VerifyHome', 'Recruitment.ResumeCount',
                  'Recruitment.AccelerationDialog', 'Recruitment.DismissReward',
                  'Recruitment.CloseResult', 'Recruitment.Home']
        for _ in range(6):
            name = self.step(states)
            if name == 'Recruitment.VerifyHome':
                return True
            if name == 'Recruitment.ResumeCount':
                self.step('Recruitment.CancelCount', click=True)
            elif name == 'Recruitment.AccelerationDialog':
                self.step('Recruitment.CancelAcceleration', click=True)
            else:
                self.step(name, click=True)
        return False


def run_workflow(context, argv, root):
    workflow = None
    try:
        data = context.get_node_data(argv.node_name) or {}
        params = dict(data.get('attach', {}))
        custom_params = json.loads(argv.custom_action_param or '{}')
        if custom_params is None:
            custom_params = {}
        if not isinstance(custom_params, dict):
            raise ValueError('任务参数必须是对象：' + argv.node_name)
        params.update(custom_params)
        if argv.node_name == 'StartUp':
            from startup import StartupWorkflow
            workflow = StartupWorkflow(context, params, root)
            return workflow.startup()
        if argv.node_name == 'BalancedFarm':
            from balanced import BalancedWorkflow
            workflow = BalancedWorkflow(context, params, root)
            return workflow.balanced()
        if argv.node_name == 'EventReclaim':
            from reclaim import ReclaimWorkflow
            workflow = ReclaimWorkflow(context, params, root)
            return workflow.reclaim()
        if argv.node_name == 'StaminaFarm':
            from farming import FarmingWorkflow
            workflow = FarmingWorkflow(context, params, root)
            return workflow.farm()
        if argv.node_name == 'CompanyCollect':
            from company import CompanyWorkflow
            workflow = CompanyWorkflow(context, params, root)
            return workflow.company()
        if argv.node_name in ('Mail', 'TaskRewards', 'FreeShop', 'Guild'):
            from daily import DailyWorkflow
            workflow = DailyWorkflow(context, params, root)
            return {'Mail': workflow.mail, 'TaskRewards': workflow.rewards,
                    'FreeShop': workflow.free_shop, 'Guild': workflow.guild}[argv.node_name]()
        if argv.node_name == 'Tea':
            from tea import TeaWorkflow
            workflow = TeaWorkflow(context, params, root)
            return workflow.tea()
        workflow = Workflow(context, params, root)
        if argv.node_name == 'GeneralTraining':
            return workflow.training()
        if argv.node_name == 'Recruitment':
            return workflow.recruitment()
        log.error('未注册的任务入口：%s', argv.node_name)
        return False
    except Exception as exc:
        log.warning('当前任务跳过: %s', exc, exc_info=True)
        if argv.node_name == 'StartUp':
            log.error('启动未完成，保留当前页面供检查')
            return False
        if argv.node_name == 'EventReclaim':
            log.error('垦荒未完成，保留当前页面供检查')
            return False
        if workflow is None or context.tasker.stopping:
            return False
        try:
            recovered = workflow.home()
            log.info('恢复主页=%s；恢复成功后继续客户端下一项任务', recovered)
            return recovered
        except Exception:
            log.exception('无法恢复主页，保留失败状态')
            return False
