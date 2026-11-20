import unittest
from unittest.mock import patch
from tools import build_token_server as b,run_token_lifetime as r
class ToolTests(unittest.TestCase):
 def test_invalid_build(self):
  with self.assertRaises(ValueError):b.build('wide')
 def test_invalid_run(self):
  with self.assertRaises(ValueError):r.run('r1','wide')
 def test_other_owner(self):
  with patch.object(r.subprocess,'check_output',side_effect=['xsim-other\nxsim-clean-token-claude\n','COMMAND\ndarlingserver\n']):
   self.assertEqual(r.other_live(),['xsim-other'])
 def test_crash_observer_command(self):
  out,argv=r.crash_observer('r3')
  self.assertEqual(out,b.ROOT/'r3-crash')
  self.assertEqual(argv[:4],['docker','exec','--user','root'])
  self.assertIn(r.CONTAINER,argv)
  self.assertEqual(argv[-3:],[str(r.OBSERVER/'tools/icon_crash_launch_observer.py'),str(out),'3'])
