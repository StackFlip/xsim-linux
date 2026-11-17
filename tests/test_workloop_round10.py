"""Round ten owns its runtime trees and freezes only adapter differences."""
import unittest
from pathlib import Path
from unittest.mock import patch
from tools import workloop_round10 as r
class RoundTenTests(unittest.TestCase):
    def test_configuration(self):
        r.configure('bc')
        self.assertEqual(r.r.runner.CONTAINER,'xsim-rebase-r10')
        self.assertEqual(r.r.runner.BUNDLE,Path('/mnt/DATA/xsim-linux-cache/v1x/bc/bundle'))
        r.configure('control')
        self.assertEqual(r.r.runner.BUNDLE,Path('/mnt/DATA/xsim-linux-cache/v1w/b1/bundle'))
    def test_probe_variants_are_not_shell_commands(self):
        source=(r.r.ROOT/'tools/run_workloop_components.py').read_text()
        self.assertIn("probe,*probe_args=probe_spec.split(':')",source)
        self.assertIn("*probe_args]",source)
