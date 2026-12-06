"""Tea task: detect UI states, read guest hearts, and choose visible dialogue rows."""
import copy
import logging
import time
from workflow import Workflow, StepTimeout
from planner import integer
from tea_vision import red_hearts, choose_guest, choose_option

log = logging.getLogger('MaaMiXian')


class TeaWorkflow(Workflow):
    def __init__(self, context, params, root):
        super().__init__(context, params, root)
        self.tea_count = int(params.get('tea_count', 7))
        if not 1 <= self.tea_count <= 7:
            raise ValueError('饮茶次数必须为1至7')

    def recognize(self, name, image=None, override=None):
        return self.ctx.run_recognition(name, image if image is not None else self.snapshot(), override)

    def boxes(self, name, image):
        result = self.recognize(name, image)
        return [list(item.box) for item in result.filtered_results] if result and result.hit else []

    def click_at(self, name, target, roi=None):
        original = self.nodes[name]
        node = copy.deepcopy(original)
        node['action'] = 'Click'
        if target is None:
            node.pop('target', None)
        else:
            node['target'] = target
        if roi is not None:
            node['roi'] = roi
        self.nodes[name] = node
        try:
            self.step(name, click=True)
        finally:
            self.nodes[name] = original

    def select_amount(self):
        current = self.read_int('Tea.SelectedCount')
        log.info('饮茶次数: 设置=%s, 当前=%s', self.tea_count, current)
        if current == self.tea_count:
            self.step('Tea.ConfirmTea', click=True)
            self.step('Tea.ConfirmResult')
            return
        self.step('Tea.Maximum', click=True)
        available = self.read_int('Tea.SelectedCount')
        if not 1 <= available <= 7:
            raise ValueError('无法确认游戏允许的饮茶次数')
        target = min(self.tea_count, available)
        for _ in range(8):
            current = self.read_int('Tea.SelectedCount')
            if current == target:
                self.step('Tea.ConfirmTea', click=True)
                self.step('Tea.ConfirmResult')
                return
            if not target < current <= 7:
                raise ValueError('饮茶次数未按预期变化，停止提交')
            self.step('Tea.Minus', click=True)
        raise StepTimeout('饮茶次数调整超时')

    def guests(self, image):
        bubbles = self.boxes('Tea.GuestBubbles', image)
        guests = []
        for box in red_hearts(image):
            x,y,w,h = box
            nearby = [b for b in bubbles if 15 <= b[0]-x <= 85 and 5 <= b[1]-y <= 65]
            if not nearby:
                continue
            crop = [x+5,y+3,w-10,h-3]
            result = self.recognize('Tea.GuestNumbers', image, {'Tea.GuestNumbers':
                                    {'roi':crop,'only_rec':True}})
            if result and result.hit and result.best_result:
                value = integer(result.best_result.text)
                if 0 <= value <= 10:
                    guests.append({'value':value,'box':box,'bubble':min(nearby,key=lambda b:abs(b[0]-x-48))})
        return guests

    def select_guest(self):
        deadline = time.monotonic() + self.remaining()/1000
        while time.monotonic() < deadline:
            image = self.snapshot()
            if self.boxes('Tea.Invite', image):
                return
            guests = self.guests(image)
            if guests:
                chosen = choose_guest(guests)
                x,y,w,h = chosen['bubble']
                log.info('饮茶选择红心=%d，交互气泡=%s', chosen['value'], chosen['bubble'])
                # Click the bubble recognized in this capture without a second wait
                # on stale coordinates. If it moved, reacquire hearts and bubbles.
                self.remaining()
                job = self.ctx.tasker.controller.post_click(x+w//2, y+h//2).wait()
                if not job.succeeded:
                    raise StepTimeout('点击器者气泡失败')
                time.sleep(max(.35, self.delay_ms/1000))
                continue
            time.sleep(.25)
        raise StepTimeout('未找到红心数字和交互气泡相对应的器者')

    def tap_dialogue(self, x, y):
        self.remaining()
        if not self.ctx.tasker.controller.post_click(x, y).wait().succeeded:
            raise StepTimeout('点击饮茶对话失败')
        time.sleep(max(.4, self.delay_ms/1000))

    def choose_dialogue(self, image):
        options = self.boxes('Tea.Options', image)
        hearts = self.boxes('Tea.OptionHearts', image) + self.boxes('Tea.OptionHeartsAlt', image)
        chosen = choose_option(options, hearts)
        x,y,w,h = chosen
        log.info('饮茶对话：选项数=%d，红心标记=%d，选择行y=%d',len(options),len(hearts),y)
        self.tap_dialogue(1015, y+h//2)

    def conversation(self):
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            image = self.snapshot()
            if self.boxes('Tea.RoomReady', image):
                return self.home()
            if self.boxes('Tea.Options', image):
                self.choose_dialogue(image)
            else:
                # The caller has verified the tea conversation. Tap through text
                # and the three-round interlude, rechecking bubbles before each tap.
                self.tap_dialogue(1015, 390)
        raise StepTimeout('饮茶对话总等待超时')

    def tea(self):
        states = ['Tea.ExhaustedToast','Tea.Selector','Tea.FirstTea','Tea.ConfirmResult','Tea.Invite',
                  'Tea.GuestBubbles','Tea.TalkReady','Tea.Exhausted','Tea.OpenTea',
                  'Tea.OpenRoom','Tea.Company']
        for _ in range(10):
            name = self.step(states)
            if name in ('Tea.ExhaustedToast','Tea.Exhausted'):
                log.info('今日饮茶次数已用完，返回主页')
                return self.home()
            if name == 'Tea.Selector':
                self.select_amount()
            elif name == 'Tea.FirstTea':
                self.step(name, click=True)
                self.step('Tea.Selector')
            elif name == 'Tea.ConfirmResult':
                self.step(name, click=True)
                self.step('Tea.GuestBubbles')
                self.select_guest()
                self.step('Tea.Invite', click=True)
                self.step('Tea.TalkReady')
                return self.conversation()
            elif name == 'Tea.GuestBubbles':
                self.select_guest()
                self.step('Tea.Invite', click=True)
                self.step('Tea.TalkReady')
                return self.conversation()
            elif name == 'Tea.Invite':
                self.step(name, click=True)
                self.step('Tea.TalkReady')
                return self.conversation()
            elif name == 'Tea.TalkReady':
                return self.conversation()
            elif name == 'Tea.OpenTea':
                self.step(name, click=True)
                self.step(['Tea.Selector','Tea.FirstTea','Tea.ExhaustedToast'])
            else:
                self.step(name, click=True)
        raise StepTimeout('饮茶页面切换达到上限')
