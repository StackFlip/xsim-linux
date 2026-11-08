import contextlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import measure_containermanager_fate as fate


class ManagerFateTests(unittest.TestCase):
    def test_receiving_selects_paired_provider_pins(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            provider = root / 'prepared/provider'
            provider.mkdir(parents=True)
            files = {'libxsim_kernel_base_sim.dylib': 'base',
                     'libxsim_kernel_sim.dylib': 'top', 'darlingserver': 'server'}
            (provider / 'snapshot.json').write_text(json.dumps({'files': files}))
            with patch.object(fate, 'GROUP_ROOT', root), \
                 patch.multiple(fate.group, PREPARED=None, PREFIX=None), \
                 patch.object(fate.group.seeding, 'PREPARED', None), \
                 patch.object(fate.group.seeding, 'PREFIX', None), \
                 patch.object(fate.group.seeding.previous, 'PREPARED', None), \
                 patch.multiple(fate.group.observer, PROVIDER_SHA='', BASE_SHA='', TOP_SHA='', SERVER_SHA=''):
                fate.select_groups()
                self.assertEqual(fate.group.observer.BASE_SHA, 'base')
                self.assertEqual(fate.group.observer.TOP_SHA, 'top')
                self.assertEqual(fate.group.observer.SERVER_SHA, 'server')

    def test_store_run_omits_unrelated_join_and_restores_function(self):
        from tools import observe_bootstrap_container_result as results
        original = results.join_samples
        calls = []
        with patch.object(fate.group, 'lifecycle', return_value=contextlib.nullcontext()), \
             patch.object(fate, 'SKIP_IPC_COMPARISON', True), \
             patch.object(fate.c, 'run', lambda *a, **k: calls.append(a)):
            with fate.binding():
                self.assertFalse(results.join_samples(Path('/output'))['performed'])
                fate.c.run('probe', ['docker', '/workspace/tools/run_bootstrap_lsd_user_container.py'])
            self.assertIs(results.join_samples, original)
        self.assertIn('--skip-ipc-comparison', calls[-1][1])

    def test_store_inventory_hashes_and_metadata(self):
        import hashlib
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stores = root / 'device/data/var/db/lsd'
            stores.mkdir(parents=True)
            (stores/'store.csstore').write_bytes(b'saved')
            (stores/'link').symlink_to(stores/'store.csstore')
            with patch.object(fate.group, 'PREPARED', root):
                fate.store_inventory(root/'inventory.json')
            rows = json.loads((root/'inventory.json').read_text())['files']
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]['size'], 5)
            self.assertEqual(rows[0]['sha256'], hashlib.sha256(b'saved').hexdigest())

    def test_provider_receiving_refuses_bad_snapshot_before_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            provider = root/'provider'
            provider.mkdir()
            (provider/'snapshot.json').write_text('{"files": {"missing": "bad"}}')
            with self.assertRaises(AssertionError):
                fate.prepare_receiving(root/'source', root/'new', root/'prefix', provider)
            self.assertFalse((root/'new').exists())

    def test_inventory_hashes_root_owned_files_in_owner_container(self):
        import subprocess
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stores = root / 'device/data/var/db/lsd'
            stores.mkdir(parents=True)
            (stores/'store').write_bytes(b'new')
            result = subprocess.CompletedProcess([], 0, 'a'*64+'  store\n', '')
            with patch.object(fate.group, 'PREPARED', root), \
                 patch.object(fate.c, 'sha', side_effect=PermissionError), \
                 patch.object(fate.subprocess, 'run', return_value=result) as run:
                fate.store_inventory(root/'inventory.json')
            self.assertEqual(run.call_args.args[0], fate.c.DOCKER+['sha256sum', str(stores/'store')])
            self.assertEqual(json.loads((root/'inventory.json').read_text())['files'][0]['sha256'], 'a'*64)

    def test_idle_gate_requires_both_no_display_and_low_load(self):
        rows=iter([dict(exit_code=0,load1=2),dict(exit_code=1,load1=8),dict(exit_code=1,load1=5.9)])
        sleeps=[]
        with tempfile.TemporaryDirectory() as directory:
            fate.wait_for_idle(Path(directory),sample=lambda:next(rows),sleep=sleeps.append)
            self.assertEqual(sleeps,[30,30])
            self.assertEqual(len((Path(directory)/'idle-observations.jsonl').read_text().splitlines()),3)
            self.assertEqual(json.loads((Path(directory)/'idle-complete.json').read_text())['final']['load1'],5.9)

    def test_idle_default_checks_tests_and_both_display_wrappers(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(fate.subprocess,'run',return_value=SimpleNamespace(returncode=1,stdout='',stderr='')) as run, \
             patch.object(fate.os,'getloadavg',return_value=(1,1,1)):
            fate.wait_for_idle(Path(directory))
        self.assertEqual(run.call_args.args[0],
                         ['pgrep','-af','unittest|measure_display_render_present|run_display_passive_capture'])

    def test_store_observer_reaches_only_explicit_child(self):
        calls=[]
        def run(label,command,*args,**kwargs): calls.append((label,command,args))
        with patch.object(fate.group,'lifecycle',return_value=contextlib.nullcontext()), \
             patch.object(fate.c,'run',run), patch.object(fate,'STORE_OBSERVER',True):
            with fate.binding(90,3600):
                fate.c.run('probe',['docker', '/workspace/tools/run_bootstrap_lsd_user_container.py'])
        self.assertIn('--store-observer',calls[0][1])
        with patch.object(fate.c, 'sha', return_value='old-provider'):
            command = fate.store_observer_command(Path('/run'))
        self.assertEqual(command,
                         fate.c.DOCKER + ['python3','-m','tools.observe_bootstrap_store_replace','/run',str(fate.GROUP_PREFIX)])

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

    def test_ownership_clone_preserves_source_and_never_follows_symlinks(self):
        import subprocess
        import shutil
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'old/prepared'
            config = source / 'configuration'
            (config / 'jobs').mkdir(parents=True)
            (config / 'jobs/com.apple.lsd.plist').write_bytes(fate.plistlib.dumps({'Program': '/original'}))
            (config / 'manifest.json').write_text(json.dumps({'generated_files': {
                'jobs/com.apple.lsd.plist': 'old'}}))
            (source / 'device/data/var/db/lsd').mkdir(parents=True)
            (source / 'device/data/apple-link').symlink_to('/ios-mount/original')
            (source / 'overlay').mkdir()
            (source / 'overlay/data').symlink_to(source / 'device/data')
            for name in ('run-spec.json', 'candidate-state.json'):
                (source / name).write_text(json.dumps({'path': str(source / 'device/data')}))
            original = (config / 'manifest.json').read_bytes()
            calls = []
            def record(output, name, command, timeout=180):
                calls.append((name, command))
                if name == 'cold-clone':
                    shutil.copytree(source, root / 'new/prepared', symlinks=True)
                return subprocess.CompletedProcess(command, 0)
            with patch.object(fate, 'GROUP_ROOT', root / 'old'), \
                 patch('tools.observe_native_getcwd.record', record):
                fate.prepare_ownership(root / 'new')
            self.assertEqual((config / 'manifest.json').read_bytes(), original)
            self.assertEqual((root / 'new/prepared/overlay/data').resolve(), root / 'new/prepared/device/data')
            self.assertEqual((root / 'new/prepared/device/data/apple-link').readlink(), Path('/ios-mount/original'))
            chown = next(command for name, command in calls if name == 'ownership-change')
            self.assertEqual(chown[-5:], ['chown', '-R', '-h', '1000:1000', str(root / 'new/prepared/device/data')])

    def test_ownership_root_reaches_child(self):
        calls = []
        def run(label, command, *args, **kwargs):
            calls.append(command)
        with patch.object(fate.group, 'lifecycle', return_value=contextlib.nullcontext()), \
             patch.object(fate.c, 'run', run), patch.object(fate, 'GROUP_MODE', True), \
             patch.object(fate, 'OWNERSHIP_ROOT', Path('/new')):
            with fate.binding():
                fate.c.run('probe', ['docker', '/workspace/tools/run_bootstrap_lsd_user_container.py'])
        self.assertEqual(calls[-1][-3:], ['--groups-store-save', '--ownership-root', '/new'])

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
        self.assertEqual(calls[-1][2], (3000, False))

    def test_long_startup_preserves_request_grace_and_waits_for_late_lsd(self):
        calls = []
        import threading
        sampler = type('LateSampler', (), {'lsd_first': None, 'error': None,
                                          'stop': threading.Event()})()
        def run(label, command, *args, **kwargs):
            calls.append((label, command, args))
        def sleep(seconds):
            sampler.lsd_first = 400
        with patch.object(fate.group, 'lifecycle', return_value=contextlib.nullcontext()), \
             patch.object(fate.c, 'run', run), patch.object(fate, 'Sampler', return_value=sampler), \
             patch.object(fate.c, 'save'), patch.object(fate.c, 'POST_HELPER_SECONDS', 90), \
             patch.object(fate.time, 'monotonic', side_effect=[0, 400, 401]), \
             patch.object(fate.time, 'sleep', side_effect=sleep):
            with fate.binding(90, 3600):
                fate.c.run('genuine-request', ['env', 'DPREFIX=/owned', 'timeout',
                    '--kill-after=3', '130', 'darling', 'shell'], 150, False)
                self.assertEqual(fate.c.POST_HELPER_SECONDS, 3599)
        self.assertEqual(calls[-1][1][2:5], ['timeout', '--kill-after=3', '600'])
        self.assertEqual(calls[-1][2], (630, False))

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
