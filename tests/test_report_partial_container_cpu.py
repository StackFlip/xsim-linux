import unittest
from tools.report_partial_container_cpu import reduce
class PartialCPUTests(unittest.TestCase):
    def test_missing_evidence_refused(self):
        with self.assertRaises(FileNotFoundError):reduce('/no-such-xsim-tree','/no-such-xsim-samples')
