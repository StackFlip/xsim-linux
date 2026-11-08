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
