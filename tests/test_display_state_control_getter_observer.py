"""Host-only qualification of the exact frozen original-getter observer body."""
import os
import observer_fixture
import hashlib
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import test_springboard_backlight_getters as legacy
from tools import display_state_control_getter_observer as observer


@unittest.skipUnless(observer.FROZEN.exists(), 'frozen getter evidence required')
class FrozenGetterArtifactTests(unittest.TestCase):
    def test_production_script_is_byte_identical_to_measured_frozen_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'observer.gdb'
            target = observer.render(output)
            self.assertEqual(hashlib.sha256(output.read_bytes()).hexdigest(), observer.SCRIPT_SHA256)
            self.assertTrue(target['hardware_breakpoints'])
            self.assertEqual(target['detach_after_site'], 'stateControl_return')


@unittest.skipUnless(shutil.which('gdb') and observer.FROZEN.exists(),
                     'host GDB and frozen getter evidence required; no container fallback')
class FrozenGetterHostTests(legacy.SpringBoardBacklightGetterTests):
    def qualify(self, mode):
        original_stop = legacy.stop_fixture
        original_temporary_directory = tempfile.TemporaryDirectory

        def host_temporary_directory(*args, **kwargs):
            kwargs.pop('dir', None)
            return original_temporary_directory(*args, **kwargs)

        def stop(process, ready, binary, prefix):
            self.assertEqual(prefix[0], 'env')
            if mode == 'stall' and ready.exists() and process.poll() is None:
                status = (Path('/proc') / ready.read_text() / 'status').read_text()
                self.assertEqual(next(line.split()[1] for line in status.splitlines()
                                      if line.startswith('TracerPid:')), '0')
                state = next(line for line in status.splitlines() if line.startswith('State:'))
                self.assertNotIn('tracing stop', state)
            original_stop(process, ready, binary, prefix)

        with patch.dict(os.environ, {'XSIM_OBSERVER_TEST_CONTAINER': ''}), \
             patch.object(legacy, 'render', observer.render), \
             patch.object(legacy, 'observer_prefix', observer_fixture.observer_prefix), \
             patch.object(legacy.tempfile, 'TemporaryDirectory', host_temporary_directory), \
             patch.object(legacy, 'stop_fixture', stop):
            super().qualify(mode)
