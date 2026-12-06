import sys,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'agent'))
from workflow import run_workflow
class EntryParamsTests(unittest.TestCase):
 def test_null_empty_and_object_preserve_attach(self):
  for raw in ('null','', '{}'):
   with self.subTest(raw=raw),patch('balanced.BalancedWorkflow') as cls:
    cls.return_value.balanced.return_value=True
    ctx=Mock();ctx.get_node_data.return_value={'attach':{'farm_count':3,'balance_tier':'blue'}}
    self.assertTrue(run_workflow(ctx,SimpleNamespace(node_name='BalancedFarm',custom_action_param=raw),Path('.')))
    self.assertEqual(cls.call_args.args[1],{'farm_count':3,'balance_tier':'blue'})
if __name__=='__main__':unittest.main()
