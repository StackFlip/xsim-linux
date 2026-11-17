import unittest
from tools.debug_call_timing_server import arguments
class DebugTests(unittest.TestCase):
    def test_only_direct_server_and_parent(self):
        a=arguments('/example/prefix')
        self.assertIn('set follow-fork-mode parent',a)
        self.assertEqual(a[a.index('--args')+1:],['/usr/bin/darlingserver','/example/prefix','0','0','1','0'])
        self.assertNotIn('attach',a)
