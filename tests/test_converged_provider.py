"""Check runner isolation and that the rebuilt server uses the qualified bodies."""
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from tools import measure_converged_provider as runner


class ConvergedProviderTests(unittest.TestCase):
    def test_configuration_keeps_all_component_paths_in_owned_work(self):
        with tempfile.TemporaryDirectory() as temporary:
            module = SimpleNamespace()
            runner.configure(module, Path(temporary), 'xattr')
            self.assertEqual(module.PREFIX, runner.WORK / 'prefix')
            self.assertEqual(module.PROVIDER, runner.WORK / 'provider')
            self.assertEqual(module.OVERLAY, runner.OVERLAY)
            self.assertEqual(len(runner.OVERLAY.parts), len(runner.xattr.OVERLAY.parts))
            self.assertTrue(module.EVIDENCE.is_dir())

    def test_active_owner_refused_before_mutation(self):
        result = SimpleNamespace(stdout=b'123 S darlingserver /owned 0\n', check_returncode=lambda: None)
        with patch.object(runner, 'verify_snapshot'), patch.object(runner, 'record', return_value=result) as record:
            with self.assertRaisesRegex(RuntimeError, 'already live'):
                runner.main()
            self.assertEqual(record.call_count, 1)

