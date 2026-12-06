import sys,unittest,itertools
from pathlib import Path
from unittest.mock import Mock,call
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'agent'))
from company import CompanyWorkflow


class CompanyTests(unittest.TestCase):
    def flow(self):
        w=CompanyWorkflow.__new__(CompanyWorkflow)
        w.step=Mock();w.collect=Mock();w.machine=Mock();w.home=Mock(return_value=True)
        return w

    def test_each_switch_controls_only_its_own_collection(self):
        for resources,affinity,machine in itertools.product((False,True),repeat=3):
            with self.subTest(resources=resources,affinity=affinity,machine=machine):
                w=self.flow();w.collect_resources=resources;w.collect_affinity=affinity;w.use_machine=machine
                self.assertTrue(w.company())
                expected=[]
                if resources:expected.append(call('Company.Resources','Daily.Reward'))
                if affinity:expected.append(call('Company.Affinity','Company.AffinityReward'))
                self.assertEqual(w.collect.call_args_list,expected)
                self.assertEqual(w.machine.call_count,int(machine))
                if not any((resources,affinity,machine)):w.step.assert_not_called();w.home.assert_not_called()

    def machine_flow(self,has_gift=True,remaining=1):
        w=CompanyWorkflow.__new__(CompanyWorkflow);w.step=Mock();w.wait_optional=Mock(return_value=has_gift)
        w.read_int=Mock(return_value=remaining);w.dismiss=Mock()
        return w

    def test_no_gift_skips_coin(self):
        w=self.machine_flow(False);w.machine()
        w.read_int.assert_not_called();self.assertNotIn(call('Company.Coin',click=True),w.step.call_args_list)

    def test_zero_daily_attempts_closes_without_coin(self):
        w=self.machine_flow(remaining=0);w.machine()
        w.step.assert_any_call('Company.CloseMachine',click=True)
        self.assertNotIn(call('Company.Coin',click=True),w.step.call_args_list)

    def test_positive_daily_attempts_insert_only_once_and_dismiss(self):
        w=self.machine_flow(remaining=3);w.machine()
        self.assertEqual(w.step.call_args_list.count(call('Company.Coin',click=True)),1)
        w.dismiss.assert_called_once_with('Daily.Reward','Company.OfficeReady')

    def test_reward_is_retried_before_ready(self):
        w=CompanyWorkflow.__new__(CompanyWorkflow);w.step=Mock();w.hit=Mock(side_effect=[True,False,True])
        w.dismiss('Daily.Reward','Company.Ready')
        self.assertEqual(w.step.call_args_list,[call('Daily.Reward',click=True)]*2)


if __name__=='__main__':unittest.main()
