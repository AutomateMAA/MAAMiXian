"""Launch the installed game and handle recorded login/announcement/sign-in states."""
import logging
import time
from daily import DailyWorkflow
from workflow import StepTimeout

log=logging.getLogger('MaaMiXian')


class StartupWorkflow(DailyWorkflow):
    def __init__(self, context, params, root):
        super().__init__(context, params, root)
        if params.get('game_channel') == 'bilibili':
            self.nodes['Startup.Launch']['package'] = 'com.cipaishe.wuhua.bilibili'

    def launch(self):
        node=dict(self.nodes['Startup.Launch'],next=[],on_error=[])
        result=self.ctx.run_task('Startup.Launch',{'Startup.Launch':node})
        if result is None or not result.status.succeeded:
            raise StepTimeout('启动游戏失败，请检查模拟器连接及游戏是否安装')
        log.info('已发送游戏启动请求：%s',node['package'])

    def startup(self):
        known=['Daily.Reward','Startup.PromoClose','Startup.SignInReady','Startup.NoticeReady','Startup.Enter','Recruitment.VerifyHome']
        image=self.snapshot()
        if self.nodes['Startup.Launch']['package'] != 'com.cipaishe.laigu' or not any(
            self.hit(name,image) for name in known
        ):
            self.launch()
            time.sleep(2)
        deadline=time.monotonic()+180
        home_since=None
        next_enter=0
        signin_ready_at=None
        clicks={}
        while time.monotonic() < deadline:
            image=self.snapshot()
            # Check known overlays before the underlying homepage.
            action=None
            if self.hit('Daily.Reward',image):
                action='Daily.Reward'
            elif self.hit('Startup.SignInReady',image):
                # The calendar is visible before its automatic reward animation.
                if signin_ready_at is None:
                    signin_ready_at=time.monotonic()+3
                home_since=None
                if time.monotonic() >= signin_ready_at:
                    action='Startup.SignInClose'
            elif self.hit('Startup.PromoClose',image):
                action='Startup.PromoClose'
            elif self.hit('Startup.NoticeReady',image):
                action='Startup.NoticeClose'
            elif self.hit('Startup.Enter',image):
                home_since=None
                if time.monotonic() >= next_enter:
                    action='Startup.Enter'
                    next_enter=time.monotonic()+3
            elif self.hit('Recruitment.VerifyHome',image):
                if home_since is None:
                    home_since=time.monotonic()
                elif time.monotonic()-home_since >= 2:
                    log.info('启动完成：主页持续可见，已处理公告、签到奖励和推广弹窗')
                    return True
            else:
                home_since=None
            if action:
                home_since=None
                clicks[action]=clicks.get(action,0)+1
                if clicks[action] > (12 if action in ('Startup.Enter','Startup.PromoClose') else 5):
                    raise StepTimeout('启动页面重复出现：'+action)
                self.step(action,click=True)
                if action=='Startup.NoticeClose':
                    # Allow the announcement to finish closing before entering.
                    next_enter=time.monotonic()+1.5
                elif action=='Daily.Reward':
                    signin_ready_at=time.monotonic()+.8
                elif action=='Startup.SignInClose':
                    signin_ready_at=None
            time.sleep(.5)
        raise StepTimeout('启动游戏等待180秒后仍未确认主页，可能有尚未支持的登录或礼包弹窗')
