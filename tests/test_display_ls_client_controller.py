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

class ExecutedEnvironment(unittest.TestCase):
 def test_request_does_not_establish_executed_flag(self):
  from run_display_ls_client import compare_executed_environment
  request={'command':['helper','--','XSIM_RUNTIME_HOST_INIT=0','HOME=actual']}
  process=dict(pid=5,birth='123',unix=1,environment_hex='00',environment=['XSIM_RUNTIME_HOST_INIT=1','HOME=actual'])
  result=compare_executed_environment(request,process)
  self.assertFalse(result['requested_environment_reached_exec'])
  self.assertEqual(result['differences'],{'XSIM_RUNTIME_HOST_INIT':dict(requested='0',executed=['1'])})
  process['environment']=['XSIM_RUNTIME_HOST_INIT=0','HOME=actual']
  self.assertTrue(compare_executed_environment(request,process)['requested_environment_reached_exec'])
 def test_duplicate_or_missing_values_do_not_pass(self):
  from run_display_ls_client import compare_executed_environment
  for env in ([],['X=0','X=1']):
   self.assertFalse(compare_executed_environment({'command':['--','X=0']},dict(pid=1,birth='2',unix=1,environment_hex='',environment=env))['requested_environment_reached_exec'])

 def test_proc_receipt_preserves_exact_bytes(self):
  import os
  from run_display_ls_client import executed_environment
  result=executed_environment(os.getpid())
  self.assertEqual(bytes.fromhex(result['environment_hex']),Path('/proc/self/environ').read_bytes())
