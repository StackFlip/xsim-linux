import unittest
from pathlib import Path
from tools.probe_source_provider import checked_name
class PrivateProbeTests(unittest.TestCase):
    def test_only_private_clean_names(self):
        self.assertEqual(checked_name('xsim-clean-source-m1-probe'),'xsim-clean-source-m1-probe')
        for n in ['xsim-native','xsim-display','xsim-clean-;stop']:
            with self.assertRaises(ValueError):checked_name(n)

    def test_startup_debugger_can_be_disabled(self):
        source=(Path(__file__).resolve().parents[1]/'tools/probe_source_provider.py').read_text()
        self.assertIn("--no-startup-debugger", source)
        self.assertIn("if not a.no_startup_debugger:worker.start()", source)
