"""Mail, task rewards, free shop and automatic guild check-in."""
import copy
import logging
import time
from workflow import Workflow, StepTimeout
log=logging.getLogger('MaaMiXian')

class DailyWorkflow(Workflow):
    def __init__(self, context, params, root):
        super().__init__(context, params, root)
        self.claim_travel = params.get('claim_travel', True)

    def hit(self,name,image=None,overrides=None):
        result=self.ctx.run_recognition(name,image if image is not None else self.snapshot(),overrides)
        return result if result and result.hit else None

    def clear_reward(self,page):
        # The prompt can appear while the entrance animation still blocks clicks.
        # Recheck it after every blank click, including automatic guild rewards.
        self.step(['Daily.Reward',page],click=True)
        for _ in range(3):
            if not self.hit('Daily.Reward'):
                return
            self.step('Daily.Reward',click=True)
        raise StepTimeout('奖励层未关闭')

    def mail(self):
        self.step('Daily.MailOpen',click=True)
        self.step('Daily.MailClaim',click=True)
        time.sleep(.7)
        self.clear_reward('Daily.MailClear')
        return self.home()

    def claim_tab(self,tab,claim='Daily.TaskClaim',clear='Daily.TaskClear'):
        self.step(tab,click=True)
        try:
            self.step(claim,click=True)
        except StepTimeout:
            if self.ctx.tasker.stopping:raise
            log.info('%s 未发现全部领取，跳过该页',tab)
            return
        time.sleep(.8)
        if clear == 'Daily.TravelReady':
            if self.step(['Daily.Reward',clear]) == 'Daily.Reward':
                self.step('Daily.Reward',click=True)
                for _ in range(2):
                    if not self.hit('Daily.Reward'):
                        break
                    self.step('Daily.Reward',click=True)
            self.step(clear)
        else:
            self.clear_reward(clear)

    def rewards(self):
        self.step('Daily.TasksOpen',click=True)
        self.claim_tab('Daily.DailyTab')
        self.claim_tab('Daily.WeeklyTab')
        if self.claim_travel:
            self.home()
            self.step('Daily.TravelOpen',click=True)
            self.step('Daily.TravelReady')
            self.claim_tab('Daily.TravelTasks','Daily.TravelClaim','Daily.TravelReady')
            self.claim_tab('Daily.TravelRewards','Daily.TravelClaim','Daily.TravelReady')
        return self.home()

    def guild(self):
        if self.hit('Company.Ready'):
            self.home()
        self.step('Recruitment.VerifyHome')
        self.step(['Daily.GuildOpen','Daily.GuildOpenText'],click=True)
        # The completed marker belongs to the map underneath the delayed reward.
        # Give that overlay time to arrive before accepting the marker.
        time.sleep(2.5)
        name=self.step(['Daily.Reward','Daily.GuildDone'])
        if name=='Daily.Reward':
            self.clear_reward('Daily.GuildBack')
        self.step('Daily.GuildDone')
        deadline=time.monotonic()+8
        next_back=0
        while time.monotonic()<deadline:
            image=self.snapshot()
            if self.hit('Daily.Reward',image):
                self.clear_reward('Daily.GuildBack')
            elif self.hit('Recruitment.VerifyHome',image):
                return True
            elif time.monotonic()>=next_back and self.hit('Daily.GuildBack',image):
                self.step('Daily.GuildBack',click=True)
                next_back=time.monotonic()+1.5
            time.sleep(.2)
        raise StepTimeout('行会返回主页失败')

    def home(self):
        if self.hit('Company.Ready'):
            if self.hit('Daily.Reward'):
                self.step('Daily.Reward',click=True)
            self.step('Company.Back',click=True)
            self.step('Recruitment.VerifyHome')
            return True
        if self.hit('Daily.TravelBack'):
            if self.hit('Daily.Reward'):
                self.step('Daily.Reward',click=True)
            self.step('Daily.TravelBack',click=True)
            self.step('Recruitment.VerifyHome')
            return True
        # Guild has only a back arrow. Verify its header before using that arrow.
        if self.hit('Daily.GuildBack'):
            if self.hit('Daily.Reward'):self.clear_reward('Daily.GuildBack')
            self.step('Daily.GuildBack',click=True)
            self.step('Recruitment.VerifyHome')
            return True
        if self.hit('Daily.TaskClear'):
            if self.hit('Daily.Reward'):self.step('Daily.Reward',click=True)
            self.step('Daily.TaskHome',click=True)
            self.step('Recruitment.VerifyHome')
            return True
        previous_deadline = self.deadline
        try:
            return super().home()
        finally:
            self.deadline = previous_deadline

    def free_shop(self):
        self.step('Daily.ShopOpen',click=True)
        self.step('Daily.ShopGift',click=True)
        self.step('Daily.ShopCycle',click=True)
        self.step('Daily.FreeCard')
        result=self.hit('Daily.FreeCard')
        if not result:raise StepTimeout('未发现明确的免费商品')
        for item in result.filtered_results:
            x,y,w,h=item.box
            sold_roi=[max(240,x-60),max(490,y-150),min(220,1280-max(240,x-60)),140]
            if self.hit('Daily.SoldOut',overrides={'Daily.SoldOut':{'roi':sold_roi}}):
                log.info('免费商品售罄，跳过')
                continue
            old=self.nodes['Daily.FreeCard']
            node=copy.deepcopy(old);node['roi']=[max(240,x-5),max(645,y-5),w+10,min(h+10,720-max(645,y-5))]
            self.nodes['Daily.FreeCard']=node
            try:self.step('Daily.FreeCard',click=True)
            finally:self.nodes['Daily.FreeCard']=old
            # The confirmation uses a generic Purchase button: require the separate
            # modal price to be exactly FREE, then re-read it immediately on click.
            self.step('Daily.BuyButton')
            self.step('Daily.FreePrice')
            self.step('Daily.FreePrice',click=True)
            time.sleep(.8)
            self.clear_reward('Daily.ShopClear')
            return self.home()
        return self.home()
