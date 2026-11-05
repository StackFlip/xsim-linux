import contextlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import measure_containermanager_fate as fate


class ManagerFateTests(unittest.TestCase):
    def test_group_composition_relocates_only_owned_paths(self):
        old = Path('/old/prepared')
        prefix = Path('/old/prefix')
        value = {'paths': ['/old/prepared/configuration', '/old/prefix', '/ios-mount/original']}
        self.assertEqual(fate.relocate_groups(value, old, prefix), {'paths': [
            str(fate.GROUP_ROOT/'prepared/configuration'), str(fate.GROUP_PREFIX), '/ios-mount/original']})
        self.assertEqual(value['paths'][0], '/old/prepared/configuration')

    def test_group_mode_reaches_child(self):
        calls = []
        def run(label, command, *args, **kwargs):
            calls.append(command)
        with patch.object(fate.group, 'lifecycle', return_value=contextlib.nullcontext()), \
             patch.object(fate.c, 'run', run), patch.object(fate, 'GROUP_MODE', True):
            with fate.binding():
                fate.c.run('probe', ['docker', '/workspace/tools/run_bootstrap_lsd_user_container.py'])
        self.assertEqual(calls[-1][-1], '--groups-store-save')

    def test_lsd_window_counts_from_first_observation(self):
        self.assertEqual(fate.remaining_window(100, 1800, 220.25), 1680)
        self.assertEqual(fate.remaining_window(100, 1800, 1901), 0)

    def test_lsd_window_and_outer_timeout_reach_child(self):
        calls = []
        def run(label, command, *args, **kwargs):
            calls.append((label, command, args))
        with patch.object(fate.group, 'lifecycle', return_value=contextlib.nullcontext()), \
             patch.object(fate.c, 'run', run), \
             patch.object(fate.c, 'POST_HELPER_SECONDS', 90):
            with fate.binding(90, 1800):
                fate.c.run('original-run', ['docker', '/workspace/tools/run_bootstrap_lsd_user_container.py'], 1000, False)
        self.assertEqual(calls[-1][1][-2:], ['--lsd-seconds', '1800'])
        self.assertEqual(calls[-1][2], (2400, False))

    def test_preserves_raw_exit_status_and_missing_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'stat').write_text('19 (mldr) Z raw wait status 11\n')
            (root/'task/19').mkdir(parents=True)
            (root/'task/19/stat').write_text('thread raw\n')
            result = fate.snapshot(root)
            self.assertEqual(result['stat'], '19 (mldr) Z raw wait status 11\n')
            self.assertEqual(result['tasks'], {'19': 'thread raw\n'})
            self.assertIn('error', result['maps'])

    def test_filters_other_owner_and_records_owned_process(self):
        manager = dict(pid=99, ppid=98, comm='mldr', start='1', state='S',
                       argv=['/overlay/usr/libexec/containermanagerd_system'])
        with tempfile.TemporaryDirectory() as directory:
            sampler = fate.Sampler(Path(directory))
            def one_sample(root):
                sampler.stop.set()
                return {'stat': 'raw'}
            for prefix, expected in ((str(fate.group.PREFIX), 1), ('/other-owner', 0)):
                sampler.stop.clear()
                parent = dict(pid=98, ppid=1, comm='darlingserver', argv=['darlingserver', prefix])
                def census():
                    if expected == 0:
                        sampler.stop.set()
                    return [manager, parent]
                path = Path(directory)/'manager-samples.jsonl'
                if path.exists():
                    path.unlink()
                with patch.object(fate.c, 'census', census), patch.object(fate, 'snapshot', one_sample):
                    sampler.run()
                self.assertIsNone(sampler.error)
                rows = json.loads(path.read_text())['rows']
                self.assertEqual(len(rows), expected)

    def test_selects_both_managers_and_request_lifecycle(self):
        for name in ('containermanagerd', 'containermanagerd_system', 'lsd', 'launchd_sim'):
            self.assertTrue(fate.selected({'argv': ['/overlay/usr/libexec/' + name]}))

    def test_extended_window_reaches_child_and_lifecycle(self):
        calls = []
        def run(label, command, *args, **kwargs):
            calls.append((label, command))
        with patch.object(fate.group, 'lifecycle', return_value=contextlib.nullcontext()), \
             patch.object(fate.c, 'run', run), \
             patch.object(fate.c, 'POST_HELPER_SECONDS', 90):
            with fate.binding(660):
                self.assertEqual(fate.c.POST_HELPER_SECONDS, 660)
                fate.c.run('probe', ['docker', '/workspace/tools/run_bootstrap_lsd_user_container.py',
                                     '--post-helper-seconds', '90'])
            self.assertIs(fate.c.run, run)
        self.assertEqual(calls, [('probe', ['docker', fate.SELF,
                                          '--post-helper-seconds', '660'])])

    def test_unrelated_argv_is_not_selected(self):
        self.assertFalse(fate.selected({'argv': ['/usr/bin/python', 'containermanagerd_system']}))
        self.assertFalse(fate.selected({'argv': []}))


if __name__ == '__main__':
    unittest.main()
