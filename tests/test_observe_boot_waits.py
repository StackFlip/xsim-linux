import os
import unittest
from tools.observe_boot_waits import script


class BootWaitsTests(unittest.TestCase):
    def test_scope_refuses_host(self):
        for group in ('/', '', '/a/../b', 'a'):
            with self.assertRaises(ValueError):
                script(group, [1])

    def test_target_membership_both_switch_sides(self):
        text = script('/test.scope', [123])
        self.assertIn('@member[123] = 1', text)
        self.assertIn('@member[args->prev_pid] || @member[args->next_pid]', text)
        self.assertIn('/@member[args->pid]/', text)
        self.assertIn('cgroupid("/sys/fs/cgroup/test.scope")', text)
        self.assertIn('delete(@member[tid])', text)

    def test_live_synthetic(self):
        from tools.qualify_boot_waits import qualify
        if os.environ.get('XSIM_QUALIFY_BOOT_WAITS') == '1':
            qualify()
        else:
            from pathlib import Path
            fixture = Path(__file__).parent/'fixtures/boot_waits_fixture.py'
            compile(fixture.read_text(), str(fixture), 'exec')
            self.assertIn('SIGSEGV', fixture.read_text())

    def test_driver_requires_qualification(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from tools import run_boot_waits
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(run_boot_waits, 'EVIDENCE', Path(directory)):
                with self.assertRaisesRegex(ValueError, 'qualification'):
                    run_boot_waits.run()
