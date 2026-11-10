import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from tools.run_display_suite_gate import committed, eligible, suite_processes


class DisplaySuiteGateTests(unittest.TestCase):
    def test_both_conditions_required_before_timeout(self):
        self.assertFalse(eligible(False, [], 7199))
        self.assertFalse(eligible(True, [12], 7199))
        self.assertTrue(eligible(True, [], 1))
        self.assertFalse(eligible(False, [12], 7200))
        self.assertTrue(eligible(False, [], 7200))
        self.assertFalse(eligible(True, [], 7200, commits_ready=False))

    def test_requires_clean_paths_and_both_new_commits(self):
        with patch('tools.run_display_suite_gate.subprocess.check_output', side_effect=['', 'abc', 'def']):
            self.assertTrue(committed(100)['ready'])
        with patch('tools.run_display_suite_gate.subprocess.check_output', side_effect=['M tests/observer_fixture.py', 'abc', 'def']):
            self.assertFalse(committed(100)['ready'])
        with patch('tools.run_display_suite_gate.subprocess.check_output', side_effect=['', 'abc', '']):
            self.assertFalse(committed(100)['ready'])

    def test_actual_python_argv_not_shell_text(self):
        with tempfile.TemporaryDirectory() as directory:
            proc = Path(directory)
            for pid, args in [(1, b'/usr/bin/python3\0-m\0unittest\0discover\0'),
                              (2, b'bash\0-c\0python3 -m unittest\0'),
                              (3, b'python3\0-m\0tools.run_display_fixedroot\0'),
                              (4, b'python3.12\0-m\0unittest\0'),
                              (6, b'python3\0tools/check_observers.py\0--staged\0'),
                              (7, b'/bin/sh\0.githooks/pre-commit\0')]:
                (proc/str(pid)).mkdir()
                (proc/str(pid)/'cmdline').write_bytes(args)
            (proc/'5').mkdir()
            self.assertEqual(suite_processes(proc), [1, 4, 6, 7])
