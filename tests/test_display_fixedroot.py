import io
import struct
import unittest
import json
from pathlib import Path
import tempfile
from tools.display_process_census import executable_offset, Census
from tools.run_display_fixedroot import symptom, check_private_markers, HomeWait


class HomeWaitTests(unittest.TestCase):
    def test_advancing_log_waits_past_old_deadline_until_hard_cap(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'ui-logs').mkdir()
            log = root/'ui-logs/com.apple.SpringBoard.stderr.log'
            wait = HomeWait(root, 100)
            for elapsed in range(0, 1800, 100):
                with log.open('a') as stream:
                    stream.write('SpringBoard advancing\n')
                self.assertIsNone(wait.check(100+elapsed))
            with log.open('a') as stream:
                stream.write('Still advancing\n')
            self.assertIn('1800 seconds', wait.check(1900))

    def test_stalled_log_stops_at_300_seconds_since_last_progress(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'ui-logs').mkdir()
            log = root/'ui-logs/com.apple.SpringBoard.stderr.log'
            wait = HomeWait(root, 0)
            log.write_text('initial\n')
            self.assertIsNone(wait.check(0))
            log.write_text('initial\nprogress\n')
            self.assertIsNone(wait.check(200))
            self.assertIsNone(wait.check(499.9))
            log.touch()  # Metadata changes alone are not progress.
            self.assertIn('300 seconds', wait.check(500))

    def test_missing_log_also_has_idle_deadline(self):
        with tempfile.TemporaryDirectory() as directory:
            wait = HomeWait(directory, 0)
            self.assertIsNone(wait.check(299.9))
            self.assertIn('300 seconds', wait.check(300))

class FixedRootTests(unittest.TestCase):
    def test_settings_label_before_icon_retries_without_tapping(self):
        from unittest.mock import patch
        from tools import run_display_fixedroot as task
        with patch.object(task, 'point', side_effect=ValueError('no contiguous icon pixels')):
            self.assertIsNone(task.pending_settings_point('frame.png'))
        expected = {'point': [367, 372]}
        with patch.object(task, 'point', return_value=expected):
            self.assertEqual(task.pending_settings_point('frame.png'), expected)

    def test_marker_preflight_refuses_stale_state_including_dangling_links(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertEqual(check_private_markers(root)['stale'], [])
            (root/'notify-stop').symlink_to(root/'missing')
            with self.assertRaisesRegex(RuntimeError, 'stale stop markers'):
                check_private_markers(root)
            (root/'notify-stop').unlink()
            (root/'application-followup').mkdir()
            (root/'application-followup/observer-stop').touch()
            with self.assertRaisesRegex(RuntimeError, 'stale stop markers'):
                check_private_markers(root)

    def test_macho_executable_and_dylib(self):
        head=b'\xcf\xfa\xed\xfe'+struct.pack('<III',0x1000007,3,2)
        self.assertEqual(executable_offset(io.BytesIO(head)),0)
        self.assertIsNone(executable_offset(io.BytesIO(head[:-4]+struct.pack('<I',6))))
        fat=b'\xca\xfe\xba\xbe'+struct.pack('>I',1)+struct.pack('>IIIII',0x1000007,3,28,len(head),0)+head
        self.assertEqual(executable_offset(io.BytesIO(fat)),28)
        self.assertIsNone(executable_offset(io.BytesIO(b'ELF')))
    def test_stop_requires_preferences_failure(self):
        self.assertIsNone(symptom('Preferences Program /Applications/Preferences'))
        self.assertIsNone(symptom('Spotlight failed'))
        self.assertIsNone(symptom('Preferences <Error>: Unknown key for plist importer (key: _ResourceCoalition type: string)'))
        self.assertIsNone(symptom('Preferences internal event: INIT, code = 0'))
        self.assertIsNone(symptom('Preferences exited due to SIGTERM during system shutdown'))
        self.assertEqual(symptom('Preferences internal event: INIT, code = 111'),'Preferences internal event: INIT, code = 111')
        self.assertEqual(symptom('Preferences job state = spawn failed'),'Preferences job state = spawn failed')

    def test_census_exec_and_exit_are_distinct_from_birth(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);proc=root/'proc';proc.mkdir()
            (proc/'stat').write_text('btime 1000\n')
            p=proc/'12';(p/'root').mkdir(parents=True)
            image=p/'root/original';image.write_bytes(b'\xcf\xfa\xed\xfe'+struct.pack('<III',0x1000007,3,2))
            (p/'stat').write_text('12 (test process) S '+'0 '*18+'100 0')
            (p/'maps').write_text('1000-2000 r-xp 0 0:0 0 /original\n')
            (p/'cmdline').write_bytes(b'original\0argument\0')
            census=Census(root/'events',proc);census.scan()
            image.write_bytes(image.read_bytes()+b'exec')
            census.scan()
            (p/'maps').write_text('');census.scan()
            self.assertEqual(len(census.live),1)
            (p/'stat').write_text('12 (test process) Z '+'0 '*18+'100 0');census.scan()
            rows=[json.loads(l) for l in (root/'events').read_text().splitlines()]
            self.assertEqual([r['event'] for r in rows],['start-observed','exec-observed','exit-observed'])
            self.assertEqual(rows[0]['argv'],['original','argument'])
            self.assertIsNone(rows[-1]['wait_status'])
            self.assertEqual(len(rows[-1]['exit_interval_unix']),2)
