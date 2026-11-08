import contextlib
import io
import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from tools import build_watchports_probe as b


class AppWatchBuildTests(unittest.TestCase):
    def test_app_probe_builds_host_and_simulator(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            out = Path(directory) / 'app'
            with patch.object(b, 'identity', return_value=(bytes(16), 'fixture')):
                b.build(Path('/unused'), out, b.ROOT / 'native/watchports_probe.c', 'app_watch', app=True)
            calls = json.loads((out / 'commands.json').read_text())
            compiles = [r for r in calls if '-c' in r['command']]
            self.assertEqual(len(compiles), 2)
            self.assertTrue(all('-DXSIM_WATCH_APPTYPE=0x100' in r['command'] for r in compiles))
            self.assertTrue((out / 'app_watch').stat().st_size > 4096)
            self.assertTrue((out / 'app_watch_sim').stat().st_size > 4096)

    def test_role2_probe_builds_host_and_simulator(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            out = Path(directory) / 'role2'
            with patch.object(b, 'identity', return_value=(bytes(16), 'fixture')):
                b.build(Path('/unused'), out, b.ROOT / 'native/watchports_probe.c', 'app_watch', app=True, role2=True)
            calls = json.loads((out / 'commands.json').read_text())
            compiles = [r for r in calls if '-c' in r['command']]
            self.assertEqual(len(compiles), 2)
            self.assertTrue(all('-DXSIM_WATCH_ROLE=2' in r['command'] and '-DXSIM_WATCH_COUNT=3' in r['command'] for r in compiles))


class DisplayProviderSelectionTests(unittest.TestCase):
    def test_display_uses_its_frozen_base_before_building(self):
        from tools import build_app_watch_provider as provider
        pin = '021686911b0cf3639445429b39055bf27cddb5f794b45a63b708b9cf2ee23c1c'
        with patch('sys.argv', ['build', '--role2', '--display']), \
                patch.object(provider, 'sha', return_value=pin), \
                patch.object(provider, 'verify_snapshot', side_effect=RuntimeError('verified selection')) as verify, \
                patch.object(provider, 'BASE'), patch.object(provider, 'OBJECTS'), patch.object(provider, 'OUT'):
            with self.assertRaisesRegex(RuntimeError, 'verified selection'):
                provider.main()
            verify.assert_called_once_with(provider.DATA / 'kernel-installd-csidentity-20261107-r1/provider')

    def test_display_rejects_unpinned_base(self):
        from tools import build_app_watch_provider as provider
        with patch('sys.argv', ['build', '--role2', '--display']), \
                patch.object(provider, 'sha', return_value='wrong'), \
                patch.object(provider, 'verify_snapshot') as verify, \
                patch.object(provider, 'BASE'), patch.object(provider, 'OBJECTS'), patch.object(provider, 'OUT'):
            with self.assertRaisesRegex(ValueError, 'composition changed'):
                provider.main()
            verify.assert_not_called()
