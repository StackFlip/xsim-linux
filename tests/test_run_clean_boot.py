import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tools import run_clean_boot
from tools.build_metal_sim_step2 import freeze_metal_host_snapshot
from tools.metal_host_config import (
    DEFAULT_METAL_TARGET_PROG,
    DEFAULT_VK_ICD_LAVAPIPE,
    DEFAULT_VK_ICD_NVIDIA,
)
from tests.test_metal_sim_step2 import make_synthetic_metal_build


class CleanBootTests(unittest.TestCase):
    def test_launcher_selects_private_container_and_records_load(self):
        source=Path('tools/run_clean_boot.py').read_text()
        self.assertIn("XSIM_DISPLAY_CONTAINER='xsim-clean-boot'",source)
        self.assertIn("lifetime_load.monitor",source)
        self.assertIn("'result.json'",source)

    def test_diagnostic_controller_is_explicit(self):
        source=Path('tools/run_clean_boot.py').read_text()
        self.assertIn('diagnostic=False', source)
        self.assertIn("if diagnostic else output/'controller'", source)

    def test_registration_uses_selected_container(self):
        source=Path('tools/run_provider_registration.py').read_text()
        self.assertNotIn("'xsim-display'", source)
        self.assertIn('container_name()', source)

    def test_host_observer_hashes_process_view_mappings(self):
        source=Path('tools/run_clean_boot.py').read_text()
        self.assertIn("os.environ['XSIM_FILE_IDENTITIES']='1'", source)

    def _freeze_snap(self, root: Path, name: str = 'snap') -> Path:
        build_dir, mvh_bin = make_synthetic_metal_build(root / f'build-{name}')
        snap_dir = root / name
        freeze_metal_host_snapshot(build_dir, snap_dir, mvh_bin)
        return snap_dir

    def _unfreeze(self, snap_dir: Path) -> None:
        for entry in [snap_dir, *snap_dir.rglob('*')]:
            if not entry.is_symlink():
                entry.chmod(0o755 if entry.is_dir() else 0o644)

    def test_metal_snapshot_resolution_order_and_env_construction(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            output = tmp_path / 'out'
            output.mkdir()
            tree = tmp_path / 'tree'
            tree.mkdir()
            snap_explicit = self._freeze_snap(tmp_path, 'explicit')
            snap_env = self._freeze_snap(tmp_path, 'env')
            snap_default = self._freeze_snap(tmp_path, 'default')
            snap_build = self._freeze_snap(output, 'metal-host')
            try:
                # 1. Explicit overrides env, default, and <build>/metal-host
                with (
                    patch.dict(os.environ, {'XSIM_METAL_HOST_SNAPSHOT': str(snap_env)}, clear=True),
                    patch.object(run_clean_boot, 'DEFAULT_METAL_SNAPSHOT', snap_default),
                ):
                    resolved = run_clean_boot.resolve_clean_boot_metal_snapshot(
                        output, metal_snapshot=snap_explicit
                    )
                    self.assertEqual(resolved, snap_explicit)

                # 2. XSIM_METAL_HOST_SNAPSHOT overrides default and <build>/metal-host
                with (
                    patch.dict(os.environ, {'XSIM_METAL_HOST_SNAPSHOT': str(snap_env)}, clear=True),
                    patch.object(run_clean_boot, 'DEFAULT_METAL_SNAPSHOT', snap_default),
                ):
                    resolved = run_clean_boot.resolve_clean_boot_metal_snapshot(output)
                    self.assertEqual(resolved, snap_env)

                # 3. DEFAULT_METAL_SNAPSHOT overrides <build>/metal-host
                with (
                    patch.dict(os.environ, {}, clear=True),
                    patch.object(run_clean_boot, 'DEFAULT_METAL_SNAPSHOT', snap_default),
                ):
                    resolved = run_clean_boot.resolve_clean_boot_metal_snapshot(output)
                    self.assertEqual(resolved, snap_default)

                # 4. <build>/metal-host fallback when DEFAULT_METAL_SNAPSHOT absent
                with (
                    patch.dict(os.environ, {}, clear=True),
                    patch.object(run_clean_boot, 'DEFAULT_METAL_SNAPSHOT', tmp_path / 'absent'),
                ):
                    resolved = run_clean_boot.resolve_clean_boot_metal_snapshot(output)
                    self.assertEqual(resolved, snap_build)

                # 5. Missing snapshot raises when --metal (require_metal=True)
                with (
                    patch.dict(os.environ, {}, clear=True),
                    patch.object(run_clean_boot, 'DEFAULT_METAL_SNAPSHOT', tmp_path / 'absent'),
                ):
                    with self.assertRaises(FileNotFoundError):
                        run_clean_boot.resolve_clean_boot_metal_snapshot(
                            tmp_path / 'empty-build', require_metal=True
                        )

                # 6. build_clean_boot_env wires Metal vars & display-provider cleanly
                with (
                    patch.dict(os.environ, {'PATH': '/usr/bin'}, clear=True),
                    patch('tools.run_clean_boot.select_vk_icd', return_value=DEFAULT_VK_ICD_LAVAPIPE),
                ):
                    controller, env = run_clean_boot.build_clean_boot_env(
                        output,
                        tree,
                        diagnostic=True,
                        metal_snapshot=snap_explicit,
                        vk_icd=DEFAULT_VK_ICD_LAVAPIPE,
                    )
                    self.assertEqual(controller, Path(__file__).resolve().parents[1])
                    self.assertEqual(env['XSIM_DISPLAY_HOST_PROVIDER'], str(snap_explicit.resolve() / 'display-provider'))
                    self.assertEqual(env['XSIM_METAL_ENABLE'], '1')
                    self.assertEqual(env['XSIM_METAL_HOST_SNAPSHOT'], str(snap_explicit.resolve()))
                    self.assertEqual(env['XSIM_METAL_HOST_TARGET_PROG'], DEFAULT_METAL_TARGET_PROG)
                    self.assertEqual(env['XSIM_VK_ICD'], DEFAULT_VK_ICD_LAVAPIPE)
                    self.assertEqual(env['XSIM_LP_THREADS'], '1')

                # 7. --no-metal clears Metal vars and restores <build>/display
                with patch.dict(
                    os.environ,
                    {
                        'XSIM_METAL_HOST_SNAPSHOT': str(snap_env),
                        'XSIM_VK_ICD': DEFAULT_VK_ICD_NVIDIA,
                        'XSIM_LP_THREADS': '2',
                    },
                    clear=True,
                ):
                    controller, no_metal_env = run_clean_boot.build_clean_boot_env(
                        output, tree, enable_metal=False
                    )
                    self.assertEqual(controller, output / 'controller')
                    self.assertEqual(no_metal_env['XSIM_DISPLAY_HOST_PROVIDER'], str(output / 'display'))
                    self.assertEqual(no_metal_env['XSIM_METAL_ENABLE'], '0')
                    self.assertNotIn('XSIM_METAL_HOST_SNAPSHOT', no_metal_env)
                    self.assertNotIn('XSIM_VK_ICD', no_metal_env)
                    self.assertNotIn('XSIM_LP_THREADS', no_metal_env)
            finally:
                for s in (snap_explicit, snap_env, snap_default, snap_build):
                    self._unfreeze(s)

    def test_run_and_main_pass_metal_env_into_prepare_and_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            output = tmp_path / 'build'
            output.mkdir()
            tree = tmp_path / 'tree'
            (tree / 'file-use-container').mkdir(parents=True)
            (tree / 'file-use-host').mkdir(parents=True)
            (tree / 'file-use-container/observer-ready').touch()
            (tree / 'file-use-host/observer-ready').touch()
            evidence = tmp_path / 'evidence'
            snap = self._freeze_snap(tmp_path, 'snap')

            recorded_runs = []

            def fake_subproc_run(argv, **kw):
                recorded_runs.append((argv, kw))
                return Mock(returncode=0)

            def fake_popen(argv, **kw):
                p = Mock()
                p.returncode = 0
                p.wait.return_value = 0
                return p

            def fake_monitor(jsonl_path, stop_path):
                Path(f'{jsonl_path}.summary.json').write_text(json.dumps({'mean': [0.1, 0.1, 0.1]}))

            try:
                with (
                    patch.dict(os.environ, {}, clear=True),
                    patch('tools.run_clean_boot.subprocess.run', side_effect=fake_subproc_run),
                    patch('tools.run_clean_boot.subprocess.Popen', side_effect=fake_popen),
                    patch('tools.run_clean_boot.lifetime_load.monitor', side_effect=fake_monitor),
                ):
                    run_clean_boot.main([
                        str(output), str(tree), str(evidence),
                        '--diagnostic', '--prepare', '--metal',
                        '--metal-snapshot', str(snap),
                        '--vk-icd', DEFAULT_VK_ICD_LAVAPIPE,
                        '--lp-threads', '4',
                        '--metal-target-prog', 'backboardd,SpringBoard',
                    ])

                prep_call = next(r for r in recorded_runs if 'tools.prepare_clean_boot' in r[0])
                self.assertIn('--metal', prep_call[0])
                self.assertIn(f'XSIM_METAL_HOST_SNAPSHOT={snap.resolve()}', prep_call[0])
                self.assertIn('XSIM_METAL_HOST_TARGET_PROG=backboardd,SpringBoard', prep_call[0])

                launch_call = next(r for r in recorded_runs if 'tools.run_display_fixedroot' in r[0])
                launch_env = launch_call[1]['env']
                self.assertEqual(launch_env['XSIM_DISPLAY_HOST_PROVIDER'], str(snap.resolve() / 'display-provider'))
                self.assertEqual(launch_env['XSIM_METAL_ENABLE'], '1')
                self.assertEqual(launch_env['XSIM_METAL_HOST_SNAPSHOT'], str(snap.resolve()))
                self.assertEqual(launch_env['XSIM_METAL_HOST_TARGET_PROG'], 'backboardd,SpringBoard')
                self.assertEqual(launch_env['XSIM_VK_ICD'], DEFAULT_VK_ICD_LAVAPIPE)
                self.assertEqual(launch_env['XSIM_LP_THREADS'], '4')

                result = json.loads((evidence / 'result.json').read_text())
                self.assertEqual(result['exit_code'], 0)
                self.assertEqual(result['environment']['XSIM_METAL_ENABLE'], '1')
            finally:
                self._unfreeze(snap)
