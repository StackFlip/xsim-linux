import unittest
from unittest.mock import patch
from tools import run_profile_build_perf as run

class ProfileBuildTests(unittest.TestCase):
    def test_six_start_limit(self):
        with patch.object(run.driver, 'controller_starts', return_value=6), patch.object(run.Path, 'exists', return_value=True), patch.object(run.Path, 'mkdir'), patch('sys.argv', ['run', 'test']):
            with self.assertRaisesRegex(ValueError, 'six controller'):
                run.main()

    def test_alias_establishes_mount_before_propagation(self):
        from tools.measure_display_mapdb import runtime_alias_commands
        commands = runtime_alias_commands('/alias')
        self.assertEqual(commands[0], ['mount', '--no-canonicalize', '--bind', '/alias', '/alias'])
        self.assertEqual(commands[1][-2:], ['--make-private', '/alias'])
        self.assertEqual(commands[-1][-2:], ['remount,bind,ro', '/alias'])
