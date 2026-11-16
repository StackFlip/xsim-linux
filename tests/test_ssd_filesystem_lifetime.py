import unittest
from tools.run_ssd_filesystem_lifetime import environment

class EnvironmentTests(unittest.TestCase):
    def test_disk_selection_carries_through_controller_children(self):
        for base in ('/home/sal/.cache/xsim-fs','/media/sal/MacVM/xsim-fs'):
            env=environment(base,'xsim-clean-fs-test',base+'/t1')
            self.assertEqual(env['XSIM_FILESYSTEM_ROOT'],base)
            self.assertEqual(env['XSIM_RENDER_PREFIX'],base+'/t1/prefix')
            self.assertEqual(env['PYTHONPATH'],base+'/b1/controller')
            self.assertLessEqual(len(env['XSIM_RENDER_PREFIX']),65)
            self.assertFalse(any('OBSERVER' in k and v=='1' for k,v in env.items()))
