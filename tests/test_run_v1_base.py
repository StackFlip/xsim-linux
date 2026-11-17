import unittest
from pathlib import Path
from tools.run_v1_base import classify, environment, sampler_command

class V1Tests(unittest.TestCase):
    def test_result_requires_all_initializers_and_no_fatal(self):
        result = dict(reason='second-boot Settings first frame', exit_code=0)
        self.assertEqual(classify(result, dict(a=['ready'], b=['ready'], c=['ready']), [], False), 'pass')
        self.assertEqual(classify(result, dict(a=[]), [], False), 'fail')
        self.assertEqual(classify(result, dict(a=['ready']), ['SIGSEGV'], False), 'fail')
        self.assertEqual(classify({}, {}, [], True), 'empty')
    def test_packaged_private_environment(self):
        env = environment(Path('/mnt/DATA/xsim-linux-cache/v1/r1'))
        self.assertIn('v1/b1/controller', env['PYTHONPATH'])
        self.assertEqual(env['XSIM_DISPLAY_CONTAINER'], 'xsim-rebase-v1-boot')

    def test_sampler_mounts_evidence_repository(self):
        self.assertIn("/home/sal/dev/xsim-linux:/home/sal/dev/xsim-linux", sampler_command())
