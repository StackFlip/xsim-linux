import unittest
from tools.run_display_savedreply import admitted


class LoadAdmissionTests(unittest.TestCase):
    def test_requires_empty_census_and_low_load(self):
        self.assertTrue(admitted(1, 5.99))
        self.assertFalse(admitted(1, 6))
        self.assertFalse(admitted(0, 0))
        self.assertFalse(admitted(2, 0))

    def test_cpu_sample_is_container_scoped(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from tools.run_display_savedreply import process_cpu
        with patch('tools.run_display_savedreply.subprocess.run',return_value=SimpleNamespace(
            returncode=0,stderr='',stdout='PID COMMAND %CPU COMMAND\n1 darlingserver 25.0 /usr/bin/darlingserver\n2 mldr 10.0 /Volumes/SystemRoot/app\n3 other 99.0 /foreign\n')) as run:
            result=process_cpu()
        self.assertEqual(result['darlingserver'][0]['cpu_percent_lifetime'],25)
        self.assertEqual(len(result['top_five']),1)
        self.assertIn('xsim-display',run.call_args.args[0])

    def test_replay_preserves_simulator_root(self):
        from tools.run_display_lookup import ROOT, PRIOR, relocate_replay
        value={'SIMULATOR_ROOT':str(PRIOR/'overlay'),'output':str(PRIOR/'logs')}
        result=relocate_replay(value,[(PRIOR,ROOT)])
        self.assertEqual(result['SIMULATOR_ROOT'],value['SIMULATOR_ROOT'])
        self.assertEqual(result['output'],str(ROOT/'logs'))

    def test_qemu_sample_excludes_argv_mentions(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from tools.run_display_savedreply import qemu_cpu
        with patch('tools.run_display_savedreply.subprocess.run', return_value=SimpleNamespace(
            returncode=0, stderr='', stdout='PID COMMAND %CPU COMMAND\n1 qemu-system-x86 20 qemu\n2 python 10 mentioning-qemu\n')):
            self.assertEqual(qemu_cpu()['rows'], ['1 qemu-system-x86 20 qemu'])
