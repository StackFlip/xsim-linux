import unittest
from unittest.mock import patch
from tools import run_server_hash_perf as run
from tools import build_server_hash_perf as build

class ServerHashPerfTests(unittest.TestCase):
    def test_fresh_tree_guard(self):
        with patch.object(run.Path,'exists',return_value=True):
            with self.assertRaisesRegex(ValueError,'fresh attempt'):run.run('test','a')
    def test_pressure_hysteresis(self):
        from pathlib import Path
        with patch.object(Path,'read_text',side_effect=['some\nfull avg60=61','some\nfull avg60=55','some\nfull avg60=55','some\nfull avg60=39']),patch.object(run.common,'note'),patch.object(run.time,'sleep') as sleep:
            run.pressure_ready()
            sleep.assert_called_once_with(30)
    def test_sha(self):
        import tempfile,hashlib
        with tempfile.NamedTemporaryFile() as f:
            f.write(b'test');f.flush()
            self.assertEqual(build.sha(run.Path(f.name)),hashlib.sha256(b'test').hexdigest())

    def test_counts_controllers_not_disk_checks(self):
        import tempfile, json
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d, patch.object(run, 'EVIDENCE', Path(d)):
            for name, command in [('a-launch', ['python3', '-B', '-m', 'tools.run_display_fixedroot', 'detach']), ('a-floor-launch', ['python3', 'tools/disk_floor.py'])]:
                (Path(d)/(name+'.json')).write_text(json.dumps({'command':command}))
            self.assertEqual(run.controller_starts(), 1)

    def test_home_stops_profile_only_when_recognized(self):
        self.assertFalse(run.home_recognized('{partial'))
        self.assertFalse(run.home_recognized('{"stdout":"Settings"}'))
        self.assertTrue(run.home_recognized('{"stdout":"Settings Calendar Photos"}'))
