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

    def test_schedule_runs_only_qualified_c_and_stops_on_a_failure(self):
        from tools import summarize_workloop_round as summary, run_workloop_round_lifetimes as gate
        with patch.object(r.r.runner,'run') as run, patch.object(summary,'summarize',return_value={}), patch.object(gate,'problems',return_value=[]), patch.object(r.common,'note'):
            r.measure()
        self.assertEqual(run.call_args_list,[(("bc-first",True),),(("bc-second",True),)])
        with patch.object(r.r.runner,'run') as run, patch.object(summary,'summarize',return_value={}), patch.object(gate,'problems',return_value=['failure']), patch.object(r.common,'note'):
            with self.assertRaises(RuntimeError):r.measure()
        self.assertEqual(run.call_count,1)
