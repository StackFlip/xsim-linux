import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import reduce_compare_lifetime as reduce, run_compare_lifetime as run


def frame(seq, unix, reason='periodic'):
    return dict(sequence=seq, file=f'{seq:06d}-{seq}-{reason}.png', received_unix=unix, reason=reason, payload_sha256=str(seq))


class RunnerTests(unittest.TestCase):
    def test_invalid(self):
        with self.assertRaises(ValueError):
            run.run('r1', 'D')
        with self.assertRaises(ValueError):
            run.run('x1', 'A')

    def test_pairs(self):
        self.assertEqual(run.pairs(['r2:B', 'r3:C']), [('r2', 'B'), ('r3', 'C')])
        for bad in (['r2:D'], ['r2'], ['x2:A']):
            with self.assertRaises(ValueError):
                run.pairs(bad)

    def test_other_live(self):
        tops = {'xsim-other': 'PID COMMAND\n1 darlingserver\n', 'xsim-idle': 'PID COMMAND\n1 sleep\n'}
        with patch.object(run.subprocess, 'check_output', side_effect=lambda argv, text: tops[argv[2]]):
            self.assertEqual(run.other_live(['xsim-other', 'xsim-idle', run.CONTAINER, 'unrelated-db']), ['xsim-other'])

    def test_environment_points_at_overlay(self):
        env = run.environment(lambda root: {'PYTHONPATH': '/stock', 'XSIM_RENDER_OUTPUT': str(root)})('/tree')
        self.assertEqual(env['PYTHONPATH'], str(run.OVERLAY))
        self.assertEqual(env['XSIM_HOME_DWELL'], str(run.DWELL))
        self.assertGreaterEqual(run.DWELL, 180 + 10)


class ReduceTests(unittest.TestCase):
    def tree(self, d):
        root = Path(d, 'r9')
        (root / 'frames').mkdir(parents=True)
        (root / 'ui-logs').mkdir()
        rows = [frame(i, 1000 + 10 * i) for i in range(1, 40)]
        for r in rows:
            (root / 'frames' / r['file']).write_bytes(r['file'].encode())
        (root / 'frames/manifest.jsonl').write_text('\n'.join(json.dumps(r) for r in rows))
        (root / 'launch.json').write_text(json.dumps(dict(unix=1000.0)))
        home = rows[9]  # received 1100
        (root / 'home-recognition.jsonl').write_text(json.dumps(dict(unix=1101.0, frame={'file': 'x', 'received_unix': 1090})) + '\n' +
                                                     json.dumps(dict(unix=1101.5, frame=home)))
        (root / 'tap.json').write_text(json.dumps(dict(unix=1295.0)))
        (root / 'settings-ocr.jsonl').write_text(json.dumps(dict(unix=1360.0, text='Settings General', frame=rows[30])) + '\n' +
                                                 json.dumps(dict(unix=1371.0, text='Settings General Accessibility', frame=rows[36])))
        (root / 'fixedroot-result.json').write_text(json.dumps(dict(elapsed=400.0, exit_code=0)))
        (root / 'stop-reason.json').write_text(json.dumps(dict(unix=1380.0)))
        launchd = ['1970-01-01 00:18:20.000000 (user/1000/com.apple.iconservices.iconservicesagent [5]) <Notice>: exited due to SIGILL, ran for 0ms',
                   '1970-01-01 00:23:10.000000 (user/1000/com.apple.iconservices.iconservicesagent [6]) <Notice>: exited due to SIGKILL, ran for 0ms',
                   'x <Warning>: failed lookup: name = com.apple.metal.simulator.iconservicesagent, flags = 0x1, requestor = mldr[5], error = 3',
                   'x <Warning>: failed lookup: name = com.apple.metal.simulator, requestor = mldr[5], error = 3']
        (root / 'launchd-live.log').write_text('\n'.join(launchd))
        (root / 'ui-logs/com.apple.SpringBoard.stderr.log').write_text(
            'a Failed to generate image for x\nb invalid image colorspace: NULL.\n'
            '1970-01-01 00:20:00.500000+0000 SpringBoard[1:2] [Icon] Finished high-priority pre-caching in 90.0s (0)\n'
            'ready_mask=7\n')
        return root

    def test_reduce(self):
        with tempfile.TemporaryDirectory() as d:
            root = self.tree(d)
            out = Path(d, 'evidence')
            out.mkdir()
            record = reduce.reduce(root, 'r9', out)
            frames = record['frames']
            self.assertEqual(frames['home+000']['file'], '000010-10-periodic.png')
            self.assertEqual(frames['home+030']['file'], '000013-13-periodic.png')  # 1130 nearest 1131.5
            self.assertEqual(frames['home+180']['file'], '000028-28-periodic.png')  # 1280 nearest 1281.5, before tap
            self.assertEqual(frames['settings']['file'], '000037-37-periodic.png')
            self.assertTrue(Path(frames['home+120']['copy']).exists())
            self.assertEqual(record['icon_agent_deaths_by_signal'], {'SIGILL': 1, 'SIGKILL': 1})
            self.assertEqual(record['icon_agent_deaths_before_stop_by_signal'], {'SIGILL': 1})
            self.assertEqual(record['failed_to_generate_image'], 1)
            self.assertEqual(record['invalid_image_colorspace'], 1)
            self.assertEqual(record['metal_simulator_failed_lookups'], 2)
            self.assertEqual(record['icon_agent_metal_lookups'], 1)
            self.assertAlmostEqual(record['high_priority_precache']['after_launch'], 200.5)
            self.assertAlmostEqual(record['times']['tap_to_settings_frame'], 1370 - 1295)
            self.assertAlmostEqual(record['times']['home_recognized_after_launch'], 101.5)
            self.assertEqual(len(record['ready_mask_7']['SpringBoard']), 1)
            self.assertTrue(Path(out, 'r9-reduction.json').exists())
            self.assertAlmostEqual(record['times']['launch_to_stop_decision'], 380.0)

    def test_reduce_without_controller_result(self):
        with tempfile.TemporaryDirectory() as d:
            root = self.tree(d)
            (root / 'fixedroot-result.json').unlink()
            out = Path(d, 'evidence')
            out.mkdir()
            record = reduce.reduce(root, 'r9', out)
            self.assertEqual(record['result']['missing'], 'fixedroot-result.json')
            self.assertIsNone(record['times']['whole_run'])
            self.assertAlmostEqual(record['times']['launch_to_stop_decision'], 380.0)


if __name__ == '__main__':
    unittest.main()
