"""Qualify Applications composition and the reused signal-safe observer."""
import errno
import hashlib
import json
import os
from pathlib import Path
import plistlib
import tempfile
import unittest
from unittest.mock import patch

from tools.prepare_native_overlay import prepare_applications_directory, prepare_applications_bind
from tools.prepare_simulator_bootstrap import regenerate_applications_scan, TOOL_MARKER
from tools import measure_bootstrap_applications_scan as controller


class ApplicationsCompositionTests(unittest.TestCase):
    def test_directory_bind_replaces_only_the_verified_authored_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runtime, overlay = root / 'runtime', root / 'overlay'
            app = runtime / 'Applications/Example.app'
            app.mkdir(parents=True); overlay.mkdir()
            original = app / 'Info.plist'; original.write_bytes(b'immutable source')
            entries = prepare_applications_directory(runtime, overlay, runtime)
            self.assertTrue(entries)
            bind = prepare_applications_bind(runtime, overlay, runtime)
            self.assertEqual(bind['source'], str(runtime / 'Applications'))
            self.assertEqual(bind['options'], ['bind', 'ro'])
            self.assertEqual(list((overlay / 'Applications').iterdir()), [])
            self.assertEqual(prepare_applications_bind(runtime, overlay, runtime), bind)
            self.assertEqual(original.read_bytes(), b'immutable source')
            (overlay / 'Applications/unowned').write_text('preserve')
            with self.assertRaisesRegex(ValueError, 'unexpected existing'):
                prepare_applications_bind(runtime, overlay, runtime)
            self.assertEqual((overlay / 'Applications/unowned').read_text(), 'preserve')

    def test_renderer_is_independent_of_controller_rebinding(self):
        cfg = dict(image='/fixture', sha256='0' * 64, text_vm=0, fat_offset=0,
                   initial=[], stages={})
        with patch.object(controller.previous, 'render', controller.render):
            self.assertIn('XSIM_REGISTRATION_RESULT', controller.render(cfg))

    def test_observer_uses_four_slots_and_only_the_applications_open(self):
        cfg = controller.configuration(dict(pid=1, start='2'))
        active = set(cfg['initial'])
        for name in ('applications_open', 'linux_open', 'linux_open_return',
                     'applications_open_return', 'containerized', 'containerized_return'):
            self.assertIn(name, active)
            spec = cfg['stages'][name]
            active.remove(name)
            active.update(spec.get('static_add', []))
            active.update(spec.get('add', []))
            self.assertLessEqual(len(active), 4)
        self.assertIn("endswith('/Applications')", cfg['stages']['applications_open']['accept'])
        self.assertEqual(cfg['stages']['applications_open']['vm'], 0x474b)
        self.assertEqual(str(controller.prior.PREFIX), '/mnt/DATA/xsim-linux-cache/bsv84p')

    def test_reused_observer_passes_rt_trap_fault_and_detach(self):
        from tests import test_bootstrap_diagnostic_mode as signals
        with patch.object(signals, 'controller', controller), patch.object(signals, 'render', controller.render):
            for method in ('test_engine_passes_rt_trap_fault_and_detaches',
                           'test_periodic_samples_before_fault',
                           'test_stop_request_detaches_and_preserves_later_fault'):
                with self.subTest(method=method):
                    getattr(signals.DiagnosticModeTests(), method)()

    def test_nofollow_scan_root_opens_and_original_children_stay_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runtime, overlay = root / 'runtime', root / 'overlay'
            app = runtime / 'Applications/Photo Booth.app'
            app.mkdir(parents=True)
            (app / 'Info.plist').write_bytes(b'original Apple bytes')
            overlay.mkdir()
            scan = overlay / 'Applications'
            scan.symlink_to(os.path.relpath(runtime / 'Applications', overlay))
            with self.assertRaises(OSError) as before:
                os.open(scan, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            self.assertEqual(before.exception.errno, errno.ENOTDIR)
            entries = prepare_applications_directory(runtime, overlay, runtime)
            fd = os.open(scan, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            os.close(fd)
            self.assertFalse(scan.is_symlink())
            self.assertFalse((scan / app.name).is_symlink())
            self.assertTrue((scan / app.name).is_dir())
            self.assertTrue((scan / app.name / 'Info.plist').is_symlink())
            self.assertEqual((scan / app.name / 'Info.plist').read_bytes(), b'original Apple bytes')
            self.assertEqual(prepare_applications_directory(runtime, overlay, runtime), entries)
            with self.assertRaisesRegex(ValueError, 'outside'):
                prepare_applications_directory(runtime, runtime, runtime)
            (scan / 'unowned').write_text('keep')
            with self.assertRaisesRegex(ValueError, 'unexpected existing'):
                prepare_applications_directory(runtime, overlay, runtime)
            self.assertEqual((scan / 'unowned').read_text(), 'keep')

    def test_generator_roots_jobs_and_bootstrap_without_adding_installd(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = root / 'old'
            old.mkdir()
            environment = dict(SIMULATOR_ROOT='/stale', IPHONE_SIMULATOR_ROOT='/stale', DYLD_ROOT_PATH='/owned')
            job = dict(Label='com.apple.lsd', EnvironmentVariables=environment, MachServices={'com.apple.lsd': True})
            data = {'environment.json': json.dumps(environment).encode(),
                    'jobs/com.apple.lsd.plist': plistlib.dumps(job),
                    'launchd_bootstrap.plist': plistlib.dumps({'Bootstrap': {'Self': environment, 'Child': environment}}),
                    'start.sh': b'unchanged command\n'}
            for name, raw in data.items():
                path = old / name
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(raw)
            manifest = dict(tool=TOOL_MARKER, darwin_runtime_root='/owned',
                            generated_files={n: hashlib.sha256(b).hexdigest() for n, b in data.items()})
            (old / 'manifest.json').write_text(json.dumps(manifest))
            result = regenerate_applications_scan(old, root / 'new', {'Photo Booth.app': dict(kind='directory')})
            actual = plistlib.loads((root / 'new/jobs/com.apple.lsd.plist').read_bytes())
            self.assertEqual(actual['EnvironmentVariables'], dict.fromkeys(environment, '/owned'))
            self.assertEqual(actual['MachServices'], job['MachServices'])
            bootstrap = plistlib.loads((root / 'new/launchd_bootstrap.plist').read_bytes())
            self.assertEqual(bootstrap['Bootstrap']['Child']['SIMULATOR_ROOT'], '/owned')
            self.assertEqual(set(result['generated_files']), set(data))
            self.assertEqual(result['runtime_applications']['kind'], 'directory')
            self.assertEqual((root / 'new/start.sh').read_bytes(), data['start.sh'])
            for name, raw in data.items():
                self.assertEqual((old / name).read_bytes(), raw)
            (old / 'environment.json').write_text('{}')
            with self.assertRaisesRegex(ValueError, 'edited'):
                regenerate_applications_scan(old, root / 'refused', {})


if __name__ == '__main__':
    unittest.main()
