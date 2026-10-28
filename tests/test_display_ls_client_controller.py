import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from run_display_ls_client import caller_environment, no_rendezvous_plan, Plan
class Scope(unittest.TestCase):
 def test_only_caller_flag_changes(self):
  source={'XSIM_RUNTIME_HOST_INIT':'1','HOME':'actual','DYLD_INSERT_LIBRARIES':'frozen'}
  result=caller_environment(source)
  self.assertEqual(source['XSIM_RUNTIME_HOST_INIT'],'1')
  self.assertEqual({k for k in source if source[k]!=result[k]}, {'XSIM_RUNTIME_HOST_INIT'})
  self.assertEqual([x for x in result.items() if x[0]=='XSIM_RUNTIME_HOST_INIT'], [('XSIM_RUNTIME_HOST_INIT','0')])
 def test_finite_contract(self):
  p=no_rendezvous_plan('/mnt/DATA/xsim-linux-cache/display-l10-prefix','/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/parent.plist')
  self.assertIsNone(p['register']);self.assertIsNone(p['unregister']);self.assertEqual(len(p['jobs']),6)
