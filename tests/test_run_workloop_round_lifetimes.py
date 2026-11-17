import unittest
from tools.run_workloop_round_lifetimes import JOBS, problems
class ScheduleTests(unittest.TestCase):
    def valid(self):
        return dict(times={},result={'reason':'second-boot Settings first frame','exit_code':0},initializers={'SpringBoard':['ready_mask=7']},unannounced=[],fatal_lines=[])
    def test_stop_on_timeout_work_or_new_crash(self):
        s=self.valid();self.assertEqual(problems(s),[])
        s['unannounced']=['work'];self.assertIn('safety timeout discovered work',problems(s))
        s=self.valid();s['fatal_lines']=[{'line':'SpringBoard exited due to SIGILL'}];self.assertTrue(problems(s))
        s['fatal_lines']=[{'line':'iconservicesagent exited due to SIGSEGV'}];self.assertEqual(problems(s),[])
    def test_staged_measurement_order(self):
        self.assertEqual([x[0] for x in JOBS],['a3','a3','ab2','ab2','ab2'])
        self.assertEqual([x[2] for x in JOBS],[True,True,True,True,False])
