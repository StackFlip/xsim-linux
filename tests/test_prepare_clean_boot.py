import hashlib
import json
import os
import plistlib
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tools.build_metal_sim_step2 import freeze_metal_host_snapshot
from tools.metal_host_config import DEFAULT_METAL_TARGET_PROG
from tools.prepare_clean_boot import main as prepare_main, prepare_tree
from tests.test_metal_sim_step2 import make_synthetic_metal_build

class PreparationTests(unittest.TestCase):
    def test_existing_tree_refused_before_install(self):
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            with patch('subprocess.run') as run:
                with self.assertRaises(FileExistsError):prepare_tree('/unused',Path(root))
                run.assert_not_called()

    def test_prefix_is_initialized_by_darling(self):
        import inspect
        from tools import prepare_clean_boot
        text=inspect.getsource(prepare_clean_boot.prepare_tree)
        self.assertNotIn('prefix.mkdir()',text)

    def test_socket_path_limit_in_bytes(self):
        from tools.prepare_clean_boot import validate_prefix, MAX_PREFIX_BYTES
        self.assertEqual(MAX_PREFIX_BYTES, 65)
        validate_prefix('/' + 'a' * (MAX_PREFIX_BYTES - 1))
        with self.assertRaisesRegex(ValueError, 'limit is 65 bytes'):
            validate_prefix('/' + 'a' * MAX_PREFIX_BYTES)
        with self.assertRaises(ValueError):
            validate_prefix('/' + 'é' * (MAX_PREFIX_BYTES // 2 + 1))

    def test_long_path_refused_before_creating_tree(self):
        import tempfile
        with tempfile.TemporaryDirectory() as parent:
            root = Path(parent) / ('a' * 80)
            with patch('subprocess.run') as run:
                with self.assertRaisesRegex(ValueError, 'launchd socket'):
                    prepare_tree('/unused', root)
                run.assert_not_called()
            self.assertFalse(root.exists())

    def test_service_account_prepared_before_launch(self):
        import inspect
        from tools import prepare_clean_boot
        text=inspect.getsource(prepare_clean_boot.prepare_tree)
        self.assertIn("'DPREFIX='+str(prefix), 'darling', '--help'", text)
        self.assertIn('account = add_account(prefix)', text)
        self.assertLess(text.index("'darling', '--help'"), text.index('account = add_account(prefix)'))

    def test_global_defaults_do_not_disable_ui_initializer(self):
        import inspect
        from tools import prepare_clean_boot
        text=inspect.getsource(prepare_clean_boot.prepare_tree)
        self.assertIn("v['Bootstrap']['Child'].pop('XSIM_RUNTIME_HOST_INIT', None)", text)

    def test_resume_rejects_changed_overlay_link(self):
        import tempfile
        from tools import prepare_clean_boot as subject
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'tree';root.mkdir();runtime=Path(tmp)/'runtime';runtime.mkdir()
            (runtime/'image').write_text('apple')
            for name in ('device','ui-device','overlay'):(root/name).mkdir()
            (root/'overlay/image').symlink_to('/wrong')
            with patch.object(subject,'RT',runtime):
                with self.assertRaisesRegex(ValueError,'overlay link differs'):
                    subject.prepare_tree('/unused',root,resume=True)

    def _build_synthetic_inputs(self, tmp_path: Path):
        rt = tmp_path / 'rt'
        (rt / 'sbin').mkdir(parents=True)
        (rt / 'sbin/launchd_sim').write_bytes(b'launchd_sim')
        (rt / 'sbin/launchd_sim_trampoline').write_bytes(b'trampoline')
        daemons = rt / 'System/Library/LaunchDaemons'
        daemons.mkdir(parents=True)
        labels = (
            'com.apple.notifyd', 'com.apple.cfprefsd.xpc.daemon',
            'com.apple.cfprefsd.xpc.daemon.system', 'com.apple.containermanagerd.system',
            'com.apple.containermanagerd', 'com.apple.lsd', 'com.apple.diagnosticd',
            'com.apple.mobile.installd', 'com.apple.systemstatusd',
            'com.apple.iconservices.iconservicesagent',
            'com.apple.runningboardd', 'com.apple.backboardd', 'com.apple.SpringBoard',
        )
        for label in labels:
            (daemons / f'{label}.plist').write_bytes(
                plistlib.dumps({'Label': label, 'ProgramArguments': [f'/usr/libexec/{label}']})
            )

        data = tmp_path / 'data'
        (data / 'device').mkdir(parents=True)
        (data / 'ui-device').mkdir(parents=True)
        profile = tmp_path / 'profile.plist'
        profile.write_bytes(plistlib.dumps({
            'mainScreenWidth': 1170, 'mainScreenHeight': 2532,
            'mainScreenScale': 3.0, 'modelIdentifier': 'iPhone18,5',
        }))

        output = tmp_path / 'output'
        (output / 'provider').mkdir(parents=True)
        (output / 'provider/snapshot.json').write_text(json.dumps({'files': {}}))
        (output / 'helpers').mkdir(parents=True)
        (output / 'helpers/snapshot.json').write_text('{}')
        return rt, data, profile, output

    def _run_prepare(self, subject, rt, data, profile, output, root, **kwargs):
        def fake_subproc(cmd, **kw):
            if cmd[:3] == ['cp', '-a', '--reflink=auto']:
                shutil.copytree(cmd[3], cmd[4])
            return None

        with (
            patch.object(subject, 'RT', rt),
            patch.object(subject, 'DATA', data),
            patch.object(subject, 'PROFILE', profile),
            patch.object(subject, 'CS', rt / 'CS'),
            patch.object(subject.subprocess, 'run', side_effect=fake_subproc),
            patch('tools.clean_prefix_accounts.add_account', return_value={'uid': 501}),
        ):
            return subject.prepare_tree(output, root, **kwargs)

    def test_prepare_tree_with_metal_snapshot_wires_plists_manifests_and_composition(self):
        from tools import prepare_clean_boot as subject
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            rt, data, profile, output = self._build_synthetic_inputs(tmp_path)
            build_dir, mvh_bin = make_synthetic_metal_build(tmp_path / 'm')
            snap_dir = tmp_path / 'metal-snap'
            freeze_metal_host_snapshot(build_dir, snap_dir, mvh_bin)
            root = tmp_path / 't1'
            try:
                self._run_prepare(
                    subject, rt, data, profile, output, root,
                    metal_snapshot=snap_dir,
                )
                cfg_bp = plistlib.loads((root / 'configuration/launchd_bootstrap.plist').read_bytes())['Bootstrap']['Child']
                ui_bp = plistlib.loads((root / 'ui-configuration/launchd_bootstrap.plist').read_bytes())['Bootstrap']['Child']
                expected_dylib = f'/Volumes/SystemRoot{snap_dir.resolve()}/XsimMetalHostSim.dylib'
                self.assertIn(expected_dylib, cfg_bp['DYLD_INSERT_LIBRARIES'].split(':'))
                self.assertEqual(cfg_bp['XSIM_METAL_HOST_BRIDGE'], '1')
                self.assertEqual(cfg_bp['XSIM_METAL_HOST_TARGET_PROG'], DEFAULT_METAL_TARGET_PROG)
                self.assertNotIn('XSIM_CA_SOFTWARE_RENDERER', cfg_bp)
                self.assertNotIn('XSIM_CA_SOFTWARE_RENDERER', ui_bp)

                bb_env = plistlib.loads((root / 'ui-configuration/jobs/com.apple.backboardd.plist').read_bytes())['EnvironmentVariables']
                self.assertEqual(bb_env['XSIM_CA_SOFTWARE_RENDERER'], '0')
                self.assertEqual(bb_env['XSIM_METAL_HOST_BRIDGE'], '1')
                self.assertEqual(bb_env['XSIM_METAL_HOST_TARGET_PROG'], DEFAULT_METAL_TARGET_PROG)
                self.assertIn(expected_dylib, bb_env['DYLD_INSERT_LIBRARIES'].split(':'))

                sb_env = plistlib.loads((root / 'ui-configuration/jobs/com.apple.SpringBoard.plist').read_bytes())['EnvironmentVariables']
                self.assertEqual(sb_env['XSIM_CA_SOFTWARE_RENDERER'], '1')
                self.assertEqual(sb_env['XSIM_METAL_HOST_BRIDGE'], '1')

                icon_job = root / 'configuration/jobs/com.apple.iconservices.iconservicesagent.plist'
                self.assertTrue(icon_job.is_symlink())
                self.assertEqual(icon_job.resolve(), (rt / 'System/Library/LaunchDaemons/com.apple.iconservices.iconservicesagent.plist').resolve())

                for cfg_dir in (root / 'configuration', root / 'ui-configuration'):
                    manifest = json.loads((cfg_dir / 'manifest.json').read_text())
                    for rel, digest in manifest['generated_files'].items():
                        self.assertEqual(hashlib.sha256((cfg_dir / rel).read_bytes()).hexdigest(), digest, f'{cfg_dir.name}/{rel}')

                comp = json.loads((root / 'composition.json').read_text())
                self.assertEqual(comp['metal']['snapshot'], str(snap_dir.resolve()))
                self.assertEqual(comp['metal']['snapshot_sha256'], hashlib.sha256((snap_dir / 'snapshot.json').read_bytes()).hexdigest())
                self.assertEqual(comp['metal']['target_prog'], DEFAULT_METAL_TARGET_PROG)
            finally:
                for entry in [snap_dir, *snap_dir.rglob('*')]:
                    if not entry.is_symlink():
                        entry.chmod(0o755 if entry.is_dir() else 0o644)

    def test_prepare_tree_no_metal_stays_legacy(self):
        from tools import prepare_clean_boot as subject
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            rt, data, profile, output = self._build_synthetic_inputs(tmp_path)
            build_dir, mvh_bin = make_synthetic_metal_build(tmp_path / 'm')
            snap_dir = output / 'metal-host'
            freeze_metal_host_snapshot(build_dir, snap_dir, mvh_bin)
            root = tmp_path / 't-legacy'
            try:
                self._run_prepare(
                    subject, rt, data, profile, output, root,
                    enable_metal=False,
                )
                cfg_bp = plistlib.loads((root / 'configuration/launchd_bootstrap.plist').read_bytes())['Bootstrap']['Child']
                self.assertEqual(cfg_bp['XSIM_CA_SOFTWARE_RENDERER'], '1')
                self.assertNotIn('XSIM_METAL_HOST_BRIDGE', cfg_bp)
                self.assertNotIn('XsimMetalHostSim.dylib', cfg_bp['DYLD_INSERT_LIBRARIES'])
                bb_env = plistlib.loads((root / 'ui-configuration/jobs/com.apple.backboardd.plist').read_bytes())['EnvironmentVariables']
                self.assertEqual(bb_env['XSIM_CA_SOFTWARE_RENDERER'], '1')
                comp = json.loads((root / 'composition.json').read_text())
                self.assertNotIn('metal', comp)
            finally:
                for entry in [snap_dir, *snap_dir.rglob('*')]:
                    if not entry.is_symlink():
                        entry.chmod(0o755 if entry.is_dir() else 0o644)

    def test_prepare_cli_requires_snapshot_when_metal_forced_and_resolves_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            output = tmp_path / 'out'
            output.mkdir()
            root = tmp_path / 't-missing'
            with patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(FileNotFoundError):
                    prepare_main([str(output), str(root), '--metal'])
            self.assertFalse(root.exists())

            with patch('tools.prepare_clean_boot.prepare_tree') as mock_prep:
                prepare_main([str(output), str(root), '--no-metal', '--metal-target-prog', 'backboardd'])
                mock_prep.assert_called_once_with(
                    output, root, resume=False, enable_metal=False,
                    metal_snapshot=None, metal_target_prog='backboardd', require_metal=False,
                )

    def test_launchangels_resolution_and_validation_across_tools(self):
        from tools import measure_display_mapdb as mapdb
        from tools import prepare_clean_boot as subject
        from tools.prepare_simulator_bootstrap import (
            prepare,
            regenerate_exception_logging,
            regenerate_runtime_service,
            resolve_runtime_job_plist,
        )

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            rt, data, profile, output = self._build_synthetic_inputs(tmp_path)
            angels = rt / 'System/Library/LaunchAngels'
            angels.mkdir(parents=True)
            poster_bytes = plistlib.dumps({
                'Label': 'com.apple.PosterBoard',
                'ProgramArguments': ['/Applications/PosterBoard.app/PosterBoard'],
                'ProcessType': 'App',
                'POSIXSpawnType': 'App',
                'RunAtLoad': False,
                'MachServices': {
                    'com.apple.posterboardservices.services': {'_ExperimentalNonLaunching': True},
                },
                '_AdditionalProperties': {'RunningBoard': {'Managed': True, 'Reported': True}},
            })
            poster_src = angels / 'com.apple.PosterBoard.plist'
            poster_src.write_bytes(poster_bytes)

            self.assertEqual(
                resolve_runtime_job_plist(rt, 'com.apple.systemstatusd'),
                rt / 'System/Library/LaunchDaemons/com.apple.systemstatusd.plist',
            )
            self.assertEqual(resolve_runtime_job_plist(rt, 'com.apple.PosterBoard'), poster_src)
            self.assertEqual(
                resolve_runtime_job_plist(rt, 'com.apple.missing.job'),
                rt / 'System/Library/LaunchDaemons/com.apple.missing.job.plist',
            )
            with self.assertRaises(ValueError):
                resolve_runtime_job_plist(rt, '../com.apple.bad')

            # Default prepare_tree leaves LaunchAngels unstaged.
            root_default = tmp_path / 't-default'
            self._run_prepare(subject, rt, data, profile, output, root_default, enable_metal=False)
            self.assertFalse((root_default / 'configuration/jobs/com.apple.PosterBoard.plist').exists())

            # With extra_original_jobs, prepare_tree stages LaunchAngels via relative symlink.
            root_angel = tmp_path / 't-angel'
            self._run_prepare(
                subject, rt, data, profile, output, root_angel,
                enable_metal=False, extra_original_jobs=('com.apple.PosterBoard',),
            )
            staged_poster = root_angel / 'configuration/jobs/com.apple.PosterBoard.plist'
            self.assertTrue(staged_poster.is_symlink())
            self.assertFalse(staged_poster.readlink().is_absolute())
            self.assertEqual(staged_poster.resolve(), poster_src.resolve())
            self.assertEqual(staged_poster.read_bytes(), poster_bytes)

            # prepare_simulator_bootstrap regenerate_runtime_service & regenerate_exception_logging also resolve LaunchAngels.
            boot = prepare(
                rt, tmp_path / 'dev2', '/Volumes/SystemRoot/ov', str(tmp_path / 'pfx2'),
                'test-container', '01234567-89ab-cdef-0123-456789abcdef', 'bootstrap', '/home/sal',
            )
            with_angel = regenerate_runtime_service(
                Path(boot['configuration']), tmp_path / 'cfg-angel',
                'com.apple.PosterBoard', original_symlink=True,
            )
            self.assertEqual(
                with_angel['source_files'][-1]['runtime_path'],
                'System/Library/LaunchAngels/com.apple.PosterBoard.plist',
            )
            self.assertEqual(
                mapdb.ORIGINAL_SERVICE_LABELS,
                (),
                'default ORIGINAL_SERVICE_LABELS must stay unchanged',
            )
            with (
                patch.object(mapdb, 'ROOT', root_angel),
                patch.object(
                    mapdb,
                    'SERVICE_LABELS',
                    tuple(p.stem for p in sorted((root_angel / 'configuration/jobs').glob('*.plist'))),
                ),
                patch.object(
                    mapdb,
                    'ORIGINAL_SERVICE_LABELS',
                    ('com.apple.systemstatusd', 'com.apple.iconservices.iconservicesagent', 'com.apple.PosterBoard'),
                ),
            ):
                mapdb.validate_composition()

            # regenerate_exception_logging resolves LaunchAngels plists when added explicitly.
            (rt / 'System/Library/LaunchDaemons/com.apple.chronod.plist').write_bytes(
                plistlib.dumps({'Label': 'com.apple.chronod', 'ProgramArguments': ['/usr/libexec/chronod']})
            )
            ui_base = prepare(
                rt, tmp_path / 'dev3', '/Volumes/SystemRoot/ov', str(tmp_path / 'pfx3'),
                'test-container', '01234567-89ab-cdef-0123-456789abcdef', 'ui', '/home/sal',
            )
            ex_manifest = regenerate_exception_logging(
                Path(ui_base['configuration']), tmp_path / 'cfg-ex',
                str(tmp_path / 'pfx3'), '/Volumes/SystemRoot/logs',
                added_job_labels=('com.apple.PosterBoard',),
            )
            self.assertIn('jobs/com.apple.PosterBoard.plist', ex_manifest['generated_files'])
