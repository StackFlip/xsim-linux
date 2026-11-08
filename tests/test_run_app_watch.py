import unittest
from pathlib import Path
from tools.run_app_watch import gate, command, PREFIX


class AppWatchRunTests(unittest.TestCase):
    def test_gate_refuses_load_and_concurrent_work(self):
        gate(5.9, '1 S sleep infinity\n2 Z python3 -m unittest')
        for load, rows in [(6, ''), (0, '2 S python3 -m unittest'),
                           (0, '3 S python3 tools/measure_example.py'),
                           (0, '4 S python3 tools/observe_example.py')]:
            with self.assertRaises(RuntimeError):
                gate(load, rows)

    def test_command_is_owner_and_prefix_explicit_and_bounded(self):
        args = command(Path('/tmp/fixture'), 'five')
        self.assertIn('xsim-native', args)
        self.assertIn('DPREFIX=' + str(PREFIX), args)
        self.assertIn('timeout', args)
        self.assertEqual(args[-2:], ['/Volumes/SystemRoot/tmp/fixture', 'five'])
