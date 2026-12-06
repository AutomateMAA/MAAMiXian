"""Stamina farming: verified stage selection, bounded batches and affinity adjustment."""
import logging
import re
import time
from daily import DailyWorkflow
from workflow import StepTimeout

log = logging.getLogger('MaaMiXian')
MATERIALS = {
    'coin': ('冬谷币', '冬谷币', False),
    'gear': ('装备', '装备', False),
    'book': ('教材', '教材', False),
    'field': ('场域', '共振场域', False),
    'guard': ('宿卫', '宿卫的进阶', True),
    'mage': ('构术', '构术的进阶', True),
    'ranged': ('远击', '远击的进阶', True),
    'light': ('轻锐', '轻锐的进阶', True),
    'strategy': ('战略', '战略的进阶', True),
}


def plan_batch(energy, cost, reserve, remaining=None, game_max=None):
    if energy < 0 or cost <= 0 or reserve < 0:
        raise ValueError('体力、消耗或保留体力不合法')
    size = max(0, energy-reserve)//cost
    if remaining is not None:
        size = min(size, max(0, remaining))
    if game_max is not None:
        size = min(size, max(0, game_max))
    return size


def stage_click_box(box, assessment=False):
    x,y,w,h = box
    # Cultivation labels sit under their illustrations; assessment labels sit above.
    center_x = x+w//2
    center_y = y+h//2 + (90 if assessment else -55)
    return [center_x-12, center_y-10, 24, 20]


class FarmingWorkflow(DailyWorkflow):
    def __init__(self, context, params, root):
        super().__init__(context, params, root)
        self.material = str(params.get('material', 'coin'))
        if self.material not in MATERIALS:
            raise ValueError('不支持的刷取材料')
        self.label, self.prefix, self.assessment = MATERIALS[self.material]
        self.grade = str(params.get('farm_grade', 'highest'))
        if self.grade == 'highest':
            self.grade = '卯' if self.material == 'field' else '辰'
        if self.grade not in ('子丑寅卯' if self.material == 'field' else '子丑寅卯辰'):
            raise ValueError('该材料没有对应难度')
        self.limit = int(params.get('farm_count', 0))
        self.reserve = int(params.get('stamina_reserve', 0))
        if not 0 <= self.limit <= 999999 or not 0 <= self.reserve <= 9999:
            raise ValueError('刷取次数或保留体力超出范围')
        self.auto_adjust = bool(params.get('adjust_affinity', True))
        pattern = re.escape(self.prefix) + r'\s*[：:·.]\s*' + self.grade
        self.nodes['Stamina.StageTarget']['expected'] = pattern
        self.nodes['Stamina.VerifyStage']['expected'] = pattern
        self.nodes['Stamina.Category']['expected'] = '^' + self.label + '$'
        self.completed = 0

    def matched(self, name, image=None):
        return self.hit(name, image, {name:self.nodes[name]})

    def tap(self, x, y):
        self.remaining()
        if not self.ctx.tasker.controller.post_click(x, y).wait().succeeded:
            raise StepTimeout('点击刷取界面失败')
        time.sleep(max(.4, self.delay_ms/1000))

    def navigate(self):
        self.step('GeneralTraining.OpenTraining', click=True)
        self.step('Stamina.OpenBasic', click=True)
        self.step('Stamina.ListReady')
        selected = 'Stamina.AssessmentSelected' if self.assessment else 'Stamina.TrainingSelected'
        if not self.matched(selected):
            self.step('Stamina.AssessmentTab' if self.assessment else 'Stamina.TrainingTab', click=True)
            self.step(selected)
        self.step('Stamina.Category', click=True)
        # The fifth assessment card is clipped until the map is dragged left.
        for attempt in range(4):
            stage = self.matched('Stamina.StageTarget')
            if stage:
                if not stage.best_result:
                    raise ValueError('未取得关卡文字位置')
                node=self.nodes['Stamina.StageTarget']
                node['target']=stage_click_box(stage.best_result.box,self.assessment)
                log.info('选关文字=%s，图片点击区域=%s',stage.best_result.box,node['target'])
                try:
                    self.step('Stamina.StageTarget', click=True)
                finally:
                    node.pop('target',None)
                self.step('Stamina.VerifyStage')
                return
            if attempt == 3:
                break
            self.step('Stamina.ListReady')
            right = self.grade == '子' or (self.grade != '辰' and attempt % 2 == 1)
            points = (430,520,1100,520) if right else (1100,520,430,520)
            job = self.ctx.tasker.controller.post_swipe(*points,450).wait()
            if not job.succeeded:
                raise StepTimeout('拖动关卡列表失败')
            time.sleep(.6)
        raise StepTimeout(f'未找到指定关卡：{self.prefix}：{self.grade}')

    def read_cost(self):
        values=[]
        for _ in range(2):
            result=self.matched('Stamina.Cost')
            if not result or not result.best_result:
                raise ValueError('无法识别单次体力消耗')
            text=result.best_result.text.strip().replace('−','-')
            if not re.fullmatch(r'-?[0-9]+',text):
                raise ValueError('单次消耗不是可确认数字')
            values.append(abs(int(text)))
            time.sleep(.1)
        if values[0] != values[1] or values[0] <= 0:
            raise ValueError('单次体力消耗未稳定')
        return values[0]

    def configure_batch(self, desired, cost):
        current = self.read_int('Stamina.Count')
        if current != desired:
            self.step('Stamina.Maximum', click=True)
            maximum = self.read_int('Stamina.Count')
            desired = min(desired, maximum)
            current = maximum
        if not 1 <= desired <= 999:
            raise ValueError('游戏允许的速通次数不合法')
        for _ in range(1000):
            if current == desired:
                before = self.read_int('Stamina.Before')
                after = self.read_int('Stamina.After')
                if before-after != desired*cost or after < self.reserve:
                    raise ValueError('速通消耗与批次数量或保留体力不符，停止提交')
                log.info('本批速通=%s，体力=%s→%s，累计完成=%s',desired,before,after,self.completed)
                return desired
            self.step('Stamina.Minus' if current > desired else 'Stamina.Plus', click=True)
            next_count = self.read_int('Stamina.Count')
            if next_count != current + (-1 if current > desired else 1):
                raise ValueError('速通次数没有按预期变化')
            current = next_count
        raise StepTimeout('调整速通次数超时')

    def open_speed(self):
        # The first click can populate the team without opening the count dialog.
        # Recheck the actual dialog and original stage before another click.
        for attempt in range(3):
            if self.matched('Stamina.CountReady'):
                return
            self.step('Stamina.VerifyStage')
            self.step('Stamina.Speed',click=True)
            deadline=time.monotonic()+2
            while time.monotonic() < deadline:
                image=self.snapshot()
                if self.matched('Stamina.CountReady',image):
                    return
                time.sleep(.2)
            if not self.matched('Stamina.BattleReady') or not self.matched('Stamina.Speed'):
                raise StepTimeout('点击速通后进入未知界面，停止重试')
            log.info('速通次数窗口尚未打开，已尝试%s次',attempt+1)
        raise StepTimeout('速通按钮点击后未打开次数窗口')

    def submit(self, size, cost):
        adjusted = False
        self.step('Stamina.Confirm', click=True)
        for _ in range(4):
            state=self.step(['Stamina.FullAffinity','Stamina.Settling','Stamina.Finished'])
            if state != 'Stamina.FullAffinity':
                return
            if self.auto_adjust and not adjusted:
                self.step('Stamina.CancelAffinity', click=True)
                self.step('Stamina.Adjust', click=True)
                self.step('Stamina.AutoAdjust', click=True)
                self.step('Stamina.ConfirmAdjust', click=True)
                self.step('Stamina.CountReady')
                if self.read_int('Stamina.Count') != size:
                    raise ValueError('调整队伍后速通次数变化，停止提交')
                before=self.read_int('Stamina.Before');after=self.read_int('Stamina.After')
                if before-after != size*cost or after < self.reserve:
                    raise ValueError('调整队伍后速通消耗变化，停止提交')
                adjusted=True
                self.step('Stamina.Confirm', click=True)
            else:
                log.info('好感仍满或关闭自动调整，确认继续速通')
                self.step('Stamina.ContinueAffinity', click=True)
        raise StepTimeout('好感已满提示重复出现')

    def finish_batch(self):
        deadline=time.monotonic()+120
        while time.monotonic() < deadline:
            image=self.snapshot()
            if self.matched('Stamina.Finished',image):
                self.step('Stamina.Finish',click=True)
                self.step('Stamina.BattleReady')
                return
            if self.matched('Stamina.Settling',image):
                self.tap(1220,450)
            else:
                time.sleep(.25)
        raise StepTimeout('速通结算超时')

    def home(self):
        # Dismiss farming-specific dialogs before using the ordinary home icon.
        for _ in range(4):
            for name,action in [('Stamina.FullAffinity','Stamina.CancelAffinity'),
                                ('Stamina.AdjustReady','Stamina.CancelAdjust'),
                                ('Stamina.CountReady','Stamina.Cancel')]:
                if self.matched(name):
                    self.step(action,click=True)
                    break
            else:
                return super().home()
        return super().home()

    def farm(self):
        self.navigate()
        previous_energy=None
        while not self.limit or self.completed < self.limit:
            self.step('Stamina.VerifyStage')
            energy=self.read_int('Stamina.Energy')
            cost=self.read_cost()
            if previous_energy is not None and energy >= previous_energy:
                raise ValueError('结算后未确认体力减少，停止重复刷取')
            remaining=self.limit-self.completed if self.limit else None
            desired=plan_batch(energy,cost,self.reserve,remaining)
            if not desired:
                log.info('体力不足或已达到保留体力，完成速通共%s次',self.completed)
                return self.home()
            self.open_speed()
            size=self.configure_batch(desired,cost)
            self.submit(size,cost)
            self.finish_batch()
            self.completed += size
            previous_energy=energy
        log.info('达到设定速通次数：%s',self.completed)
        return self.home()
