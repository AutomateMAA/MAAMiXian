"""Inventory-driven event farming; ordinary stages intentionally unsupported."""
import json
import logging
import re
import time
from datetime import datetime
import numpy as np
from farming import FarmingWorkflow
from workflow import StepTimeout

log=logging.getLogger('MaaMiXian')

def active_event(cfg, now=None):
    now=now or datetime.now().astimezone()
    return cfg.get('enabled',False) and datetime.fromisoformat(cfg['start'])<=now<datetime.fromisoformat(cfg['end'])

def choose_stage(counts, stages, candidates):
    available={k:counts[k] for k in candidates if any(k in drops for drops in stages.values())}
    if not available:raise ValueError('没有可刷取材料')
    target=min(available,key=lambda k:(available[k],k))
    options=[s for s,drops in stages.items() if target in drops]
    stage=min(options,key=lambda s:(sum(counts[k] for k in stages[s]),s))
    return target,stage

class BalancedWorkflow(FarmingWorkflow):
    def __init__(self,context,params,root):
        super().__init__(context,dict(params,material='coin'),root)
        self.cfg=json.loads((root/'resource/config/event_farming.json').read_text('utf-8'))
        self.tier=params.get('balance_tier','all')
        if self.tier not in ('all','gold','blue'):raise ValueError('均衡设置不合法')

    def swipe(self,points):
        self.remaining()
        if not self.ctx.tasker.controller.post_swipe(*points,900).wait().succeeded:raise StepTimeout('拖动失败')
        time.sleep(1)

    def settled_inventory(self):
        deadline=time.monotonic()+self.step_ms/1000
        previous=None;stable=0
        while time.monotonic()<deadline:
            image=self.snapshot()
            crop=image[112:680,345:1230].astype(np.int16)
            stable=stable+1 if previous is not None and np.mean(np.abs(crop-previous))<.8 else 0
            if stable>=2:return image
            previous=crop
            time.sleep(.3)
        raise StepTimeout('资源列表仍在移动，停止翻页和读数')

    def home(self):
        deadline=self.deadline
        try:
            if self.matched("Balance.DepotReady"):
                self.step("Balance.DepotHome",click=True)
                self.step("Recruitment.VerifyHome")
                return True
            return super().home()
        finally:
            self.deadline=deadline

    def scroll_boundary(self,up,read=None):
        previous=None;stable=0
        for _ in range(24):
            self.step('Balance.DepotReady')
            image=self.settled_inventory()
            if read and read(image):
                log.info('全部材料数量已确认，停止翻页')
                return
            crop=image[112:665,345:1230].astype(np.int16)
            stable=stable+1 if previous is not None and np.mean(np.abs(crop-previous))<1.8 else 0
            if stable>=2:return
            previous=crop
            self.swipe((850,290,850,530) if up else (850,530,850,290))
        raise StepTimeout('未确认资源列表边界，不将遗漏图标当作0')

    def inventory(self):
        self.step('Balance.Depot',click=True)
        self.step('Balance.Resources',click=True)
        self.scroll_boundary(True)
        counts={};seen=set()
        def read(image):
            for material in self.cfg['materials']:
                key=material['id'];match=self.matched('Balance.Item.'+key,image)
                if not match or not match.best_result:continue
                x,y,w,h=match.best_result.box
                if y+108>680:continue  # partially clipped quantity is read on the next page
                seen.add(key)
                roi=[x+46,y+82,58,26]
                override={'Balance.Count':dict(self.nodes['Balance.Count'],roi=roi)}
                values=[]
                for shot in (image,self.snapshot()):
                    # Reconfirm the icon in this position to avoid numbers from moving rows.
                    fixed={'Balance.Item.'+key:dict(self.nodes['Balance.Item.'+key],roi=[x-2,y-2,w+4,h+4])}
                    if not self.hit('Balance.Item.'+key,shot,fixed):break
                    result=self.hit('Balance.Count',shot,override)
                    if not result or not result.best_result:break
                    text=result.best_result.text.strip().removeprefix("-")
                    if not re.fullmatch('[0-9]+',text):break
                    values.append(int(text))
                if len(values)==2 and values[0]==values[1]:
                    if key in counts and counts[key]!=values[0]:raise ValueError('库存数量不稳定：'+material['name'])
                    counts[key]=values[0]
                    log.info('库存确认：%s=%s，图标位置=%s',material['name'],values[0],[x,y,w,h])
        def read_page(image):
            before=set(counts)
            read(image)
            for _ in range(2):
                if not seen-counts.keys():break
                log.info('当前页有数量未确认，等待稳定后重新读取')
                read(self.settled_inventory())
            log.info('本页新增确认：%s', '，'.join(m['name']+'='+str(counts[m['id']])
                     for m in self.cfg['materials'] if m['id'] in counts and m['id'] not in before) or '无')
            log.info('尚未确认材料：%s', '、'.join(m['name'] for m in self.cfg['materials'] if m['id'] not in counts) or '无')
            return len(counts)==len(self.cfg['materials'])
        self.scroll_boundary(False,read_page)
        if not seen:raise ValueError('未识别到任何目标材料，不能把整页识别失败当作全为0')
        unreadable=seen-counts.keys()
        if unreadable:raise ValueError('材料数量无法确认：'+','.join(sorted(unreadable)))
        for material in self.cfg['materials']:counts.setdefault(material['id'],0)
        log.info('完整库存：%s',{m['name']:counts[m['id']] for m in self.cfg['materials']})
        self.home()
        return counts

    def navigate_event(self,stage):
        cfg=self.cfg
        if not active_event(cfg):raise StepTimeout('活动未开始或已经结束，普通关均衡暂不支持')
        self.step(cfg['entry_node'],click=True);self.step(cfg['ready_node'])
        self.step(cfg['battle_node'],click=True);self.step(cfg['map_node'])
        if cfg.get('tab_node') and not self.matched(cfg['selected_node']):
            self.step(cfg['tab_node'],click=True)
        self.step(cfg['selected_node'])
        pattern=re.escape(cfg['stage_prefix'])+r'\s*[·•・.：:]?\s*0?'+str(int(stage))+r'(?!\d)'
        node=self.nodes[cfg['stage_node']];node['expected']=pattern
        self.nodes['Stamina.VerifyStage']['expected']=pattern
        for attempt in range(cfg.get('max_stage_swipes',12)+1):
            hit=self.matched(cfg['stage_node'])
            if hit and hit.best_result:
                x,y,w,h=hit.best_result.box
                if x+w<=1250:
                    self.step(cfg['stage_node'],click=True)
                    self.step('Stamina.VerifyStage');return
            if attempt==cfg.get('max_stage_swipes',12):break
            self.step(cfg['map_node'])
            self.swipe((1080,370,320,370) if attempt<8 else (320,370,1080,370))
        raise StepTimeout('未找到活动关卡：'+stage)

    def navigate(self):
        self.navigate_event(self.selected_stage)

    def balanced(self):
        if not active_event(self.cfg):
            log.info('活动不在有效期内；普通关均衡暂不支持，跳过');return True
        counts=self.inventory()
        candidates=[m['id'] for m in self.cfg['materials'] if self.tier=='all' or m['tier']==self.tier]
        target,self.selected_stage=choose_stage(counts,self.cfg['stages'],candidates)
        log.info('本次任务固定目标=%s，库存=%s，活动关卡=%s',target,counts[target],self.selected_stage)
        return self.farm()
