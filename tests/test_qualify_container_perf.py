import unittest
from tools.qualify_container_perf import helper
class QualifyContainerPerfTests(unittest.TestCase):
    def test_external_observer_configuration(self):
        cmd=helper('xsim-test')
        self.assertIn('--pid=host',cmd)
        self.assertIn('--cgroupns=host',cmd)
        self.assertIn('PERFMON',cmd)
