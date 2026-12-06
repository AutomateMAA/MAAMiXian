import sys,unittest
from pathlib import Path
from unittest.mock import Mock,call,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'agent'))
from startup import StartupWorkflow
from workflow import StepTimeout


class StartupTests(unittest.TestCase):
    def flow(self,initial):
        w=StartupWorkflow.__new__(StartupWorkflow);page=[initial]
        w.nodes={'Startup.Launch':{'package':'com.cipaishe.laigu'}}
        w.snapshot=Mock(side_effect=lambda:page[0])
        matches={'notice':'Startup.NoticeReady','enter':'Startup.Enter','signin':'Startup.SignInReady','home':'Recruitment.VerifyHome'}
        w.hit=Mock(side_effect=lambda name,image:name==matches.get(image))
        w.launch=Mock(side_effect=lambda:page.__setitem__(0,'notice'))
        transitions={'Startup.NoticeClose':'enter','Startup.Enter':'signin','Startup.SignInClose':'home'}
        w.step=Mock(side_effect=lambda name,**kw:page.__setitem__(0,transitions[name]))
        return w,page

    def run_fast(self,w):
        ticks=iter(range(1000))
        with patch('startup.time.monotonic',side_effect=lambda:next(ticks)),patch('startup.time.sleep'):
            return w.startup()

    def test_cold_start_launches_once_and_only_clicks_known_pages(self):
        w,_=self.flow('desktop');self.assertTrue(self.run_fast(w))
        w.launch.assert_called_once()
        self.assertEqual(w.step.call_args_list,[call('Startup.NoticeClose',click=True),call('Startup.Enter',click=True),call('Startup.SignInClose',click=True)])

    def test_already_home_never_relaunches_or_clicks(self):
        w,_=self.flow('home');self.assertTrue(self.run_fast(w))
        w.launch.assert_not_called();w.step.assert_not_called()

    def test_bilibili_launches_selected_app_even_from_home(self):
        w,_=self.flow('home')
        w.nodes['Startup.Launch']['package']='com.cipaishe.wuhua.bilibili'
        self.assertTrue(self.run_fast(w))
        w.launch.assert_called_once()

    def test_signin_arriving_after_home_is_closed_before_completion(self):
        w,page=self.flow('home');captures=[0]
        def capture():
            captures[0]+=1
            if captures[0]==3:page[0]='signin'
            return page[0]
        w.snapshot=Mock(side_effect=capture)
        self.assertTrue(self.run_fast(w))
        w.step.assert_called_once_with('Startup.SignInClose',click=True)

    def test_unknown_page_times_out_without_guessing_close_buttons(self):
        w,_=self.flow('desktop');w.launch=Mock()
        with self.assertRaises(StepTimeout):self.run_fast(w)
        w.launch.assert_called_once();w.step.assert_not_called()

    def test_signin_reward_precedes_close_and_all_promotions_are_closed(self):
        w,page=self.flow('signin')
        pages={'signin':'Startup.SignInReady','reward':'Daily.Reward','promo1':'Startup.PromoClose',
               'promo2':'Startup.PromoClose','home':'Recruitment.VerifyHome'}
        captures=[0]
        def capture():
            captures[0]+=1
            if page[0]=='signin' and captures[0]>=3:page[0]='reward'
            return page[0]
        w.snapshot=Mock(side_effect=capture)
        w.hit=Mock(side_effect=lambda name,image:name==pages[image])
        def click(name,**kw):
            if name=='Daily.Reward':page[0]='signin_done';pages['signin_done']='Startup.SignInReady'
            elif name=='Startup.SignInClose':
                self.assertIn(call('Daily.Reward',click=True),w.step.call_args_list)
                page[0]='promo1'
            elif name=='Startup.PromoClose':page[0]='promo2' if page[0]=='promo1' else 'home'
        w.step=Mock(side_effect=click)
        self.assertTrue(self.run_fast(w))
        self.assertEqual(w.step.call_args_list,[call('Daily.Reward',click=True),call('Startup.SignInClose',click=True)]+[call('Startup.PromoClose',click=True)]*2)


if __name__=='__main__':unittest.main()
