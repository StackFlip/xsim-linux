import unittest
from tools.observe_container_perf import record_command

class ContainerPerfTests(unittest.TestCase):
    def test_refuses_broad_scope(self):
        for group in ('/', '', 'system.slice', '/a/../b'):
            with self.assertRaises(ValueError):record_command(group,'/tmp/out')
    def test_scoped_sampling(self):
        cmd=record_command('/system.slice/docker-example.scope','/tmp/out')
        self.assertEqual(cmd[cmd.index('--cgroup')+1],'system.slice/docker-example.scope')
        self.assertIn('-a',cmd);self.assertIn('49',cmd);self.assertIn('fp',cmd)
