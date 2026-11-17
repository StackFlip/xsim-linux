import unittest
from tools.build_call_timing_server import BASE, BUILD, SOURCE
class BuildTimingTests(unittest.TestCase):
    def test_separate_outputs(self):
        self.assertNotIn(BASE, BUILD.parents)
        self.assertEqual(SOURCE.name, 'server-timing')
        self.assertEqual(BASE.name, 'v1t')
