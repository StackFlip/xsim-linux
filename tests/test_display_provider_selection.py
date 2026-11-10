"""Frozen provider selection must survive the preparation subprocess boundary."""
import json
import os
import subprocess
import sys
import unittest


class ProviderSelectionTests(unittest.TestCase):
    def test_subprocess_inherits_provider_and_pin(self):
        env = dict(os.environ, XSIM_DISPLAY_KERNEL_PROVIDER='/frozen/provider',
                   XSIM_DISPLAY_KERNEL_PIN='1' * 64)
        result = subprocess.run(
            [sys.executable, '-c',
             'import json; from tools import prepare_display_named_queue as p; '
             'print(json.dumps([str(p.PROVIDER),p.PIN]))'],
            env=env, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout), ['/frozen/provider', '1' * 64])

    def test_container_finish_receives_selected_provider(self):
        import hashlib
        from pathlib import Path
        import tempfile
        from unittest.mock import patch
        from tools import prepare_display_named_queue as task
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            provider = base / 'provider'
            provider.mkdir()
            raw = json.dumps({'files': {}}).encode()
            (provider / 'snapshot.json').write_bytes(raw)
            pin = hashlib.sha256(raw).hexdigest()
            with patch.object(task, 'PROVIDER', provider), patch.object(task, 'PIN', pin), \
                 patch.object(task.base, 'ROOT', base / 'output'), \
                 patch.object(task.base, 'main'), patch.object(task, 'command') as run, \
                 patch.dict(os.environ, {'XSIM_RENDER_PREFIX': str(base / 'prefix'),
                                         'XSIM_REUSE_NAMED_PREFIX': '0'}):
                task.main()
            finish = next(c.args[2] for c in run.call_args_list if c.args[1] == 'finish-preparation')
            self.assertIn('XSIM_DISPLAY_KERNEL_PROVIDER=' + str(provider), finish)
            self.assertIn('XSIM_DISPLAY_KERNEL_PIN=' + pin, finish)
