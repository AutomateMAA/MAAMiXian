import sys,unittest
from pathlib import Path
from unittest.mock import Mock,patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'agent'))
from balanced import BalancedWorkflow
from workflow import StepTimeout
class InventoryStabilityTests(unittest.TestCase):
 def flow(self):
  w=BalancedWorkflow.__new__(BalancedWorkflow);w.step_ms=5000;return w
 def test_waits_for_two_stable_intervals_after_motion(self):
  w=self.flow();frames=[np.full((720,1280,3),v,dtype=np.uint8) for v in (0,30,60,60,60)]
  w.snapshot=Mock(side_effect=frames)
  with patch('balanced.time.sleep'):
   self.assertIs(w.settled_inventory(),frames[-1])
  self.assertEqual(w.snapshot.call_count,5)
 def test_continuous_motion_never_accepted_as_readable(self):
  w=self.flow();n=[0]
  def capture():
   n[0]+=1;return np.full((720,1280,3),n[0]*20,dtype=np.uint8)
  w.snapshot=Mock(side_effect=capture)
  ticks=iter(range(20))
  with patch('balanced.time.sleep'),patch('balanced.time.monotonic',side_effect=lambda:next(ticks)):
   with self.assertRaises(StepTimeout):w.settled_inventory()
 def test_all_counts_confirmed_stops_before_another_swipe(self):
  w=self.flow();w.step=Mock();w.settled_inventory=Mock(return_value=np.zeros((720,1280,3),dtype=np.uint8));w.swipe=Mock()
  read=Mock(return_value=True)
  w.scroll_boundary(False,read)
  read.assert_called_once();w.swipe.assert_not_called()
if __name__=='__main__':unittest.main()
