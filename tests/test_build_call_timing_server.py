import unittest
from tools.build_call_timing_server import BASE, BUILD, SOURCE
class BuildTimingTests(unittest.TestCase):
    def test_separate_outputs(self):
        self.assertNotIn(BASE, BUILD.parents)
        self.assertEqual(SOURCE.name, 'server-timing')
        self.assertEqual(BASE.name, 'v1t')
    def test_xnu_uses_same_source_tree_as_server(self):
        import inspect
        from tools.build_call_timing_server import build
        source=inspect.getsource(build)
        self.assertIn("str(SOURCE/'duct-tape/xnu')",source)
        self.assertNotIn("rb1/darlingserver/duct-tape/xnu",source)
