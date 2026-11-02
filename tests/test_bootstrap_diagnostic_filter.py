"""Qualify the reused observers and diagnosticd's directory-only staging."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import measure_bootstrap_diagnostic_filter as controller
from tools.prepare_simulator_bootstrap import (LOGGING_DIRECTORIES, TOOL_MARKER,
    prepare_device_data, prepare_logging_directories, regenerate_diagnostic_filter_directory)
from tests import test_bootstrap_diagnostic_mode as fixtures
from tests import test_lsd_registration_observer as engine


class DiagnosticFilterTests(unittest.TestCase):
    def test_reused_device_symlink_does_not_migrate_logging_directories(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root/'existing'; data.mkdir()
            # Existing baseline entries are already prepared by their owner.
            for relative in ('tmp','var/run','Library/Logs','Library/Logs/DiagnosticReports',
                             'var/db/com.apple.dt.automationmode','Containers'):
                (data/relative).mkdir(parents=True,exist_ok=True)
            (data/'var/run/memory_warning_simulation').touch()
            link = root/'data'; link.symlink_to(data,target_is_directory=True)
            prepare_device_data(link)
            self.assertFalse((data/'Library/Preferences/Logging').exists())
            self.assertFalse((data/'Library/Preferences').exists())

    def test_directory_preparation_preserves_daemon_filter_and_generated_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); data = root/'data'; old = root/'old'; old.mkdir()
            original = b'original job bytes\n'; (old/'job.plist').write_bytes(original)
            manifest = dict(tool=TOOL_MARKER,generated_files={'job.plist':hashlib.sha256(original).hexdigest()})
            (old/'manifest.json').write_text(json.dumps(manifest))
            new = regenerate_diagnostic_filter_directory(old,root/'new')
            self.assertEqual((root/'new/job.plist').read_bytes(),original)
            self.assertEqual(new['device_logging_directories'],list(LOGGING_DIRECTORIES))
            prepare_logging_directories(data)
            directory = data/LOGGING_DIRECTORIES[0]
            self.assertEqual(list(directory.iterdir()),[data/LOGGING_DIRECTORIES[1]])
            filter_path = directory/'com.apple.diagnosticd.filter.plist'
            filter_path.write_bytes(b'daemon-generated')
            prepare_logging_directories(data)
            self.assertEqual(filter_path.read_bytes(),b'daemon-generated')

    def test_filter_retention_keeps_exact_bytes_without_touching_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); output = root/'output'; output.mkdir()
            self.assertIsNone(controller.retain_filter(root,output))
            path = root/'com.apple.diagnosticd.filter.plist'; path.write_bytes(b'bplist00\x01\x02')
            before = path.stat()
            digest = controller.retain_filter(root,output)
            self.assertEqual((output/('filter-'+digest+'.plist')).read_bytes(),path.read_bytes())
            self.assertEqual(controller.retain_filter(root,output,digest),digest)
            self.assertEqual(path.stat().st_mtime_ns,before.st_mtime_ns)

    def test_both_observers_pass_synthetic_rt_trap_and_fault(self):
        with patch.object(engine,'render',controller.base_render):
            engine.RegistrationObserverTests().capture('fault')
        with patch.object(fixtures,'controller',controller), patch.object(fixtures,'render',controller.render):
            for method in ('test_engine_passes_rt_trap_fault_and_detaches',
                           'test_periodic_samples_before_fault',
                           'test_stop_request_detaches_and_preserves_later_fault'):
                with self.subTest(method=method):
                    getattr(fixtures.DiagnosticModeTests(),method)()

    def test_filter_writer_plan_fits_four_hardware_sites(self):
        cfg = controller.diagnostic_configuration(dict(pid=1,start='2'))
        active = set(cfg['initial'])
        for role in ('writer','self_client','writer','mkstemp','mkstemp_return','rename','rename_return'):
            spec = cfg['stages'][role]
            if spec.get('once',True): active.remove(role)
            active.difference_update(spec.get('remove',[]))
            active.update(spec.get('static_add',[]))
            self.assertLessEqual(len(active),4)
        self.assertEqual(cfg['stages']['rename']['vm'],0x100003dde)
        self.assertEqual(cfg['stages']['rename_return']['vm'],0x100003de3)

    def test_post_registration_syscall_capture_is_path_scoped(self):
        cfg = controller.configuration(dict(pid=1,start='2'))
        entry = cfg['stages']['managed_syscall']
        self.assertEqual(entry['vm'],0x46590)
        self.assertIn('ManagedSettings.framework',entry['accept'])
        self.assertEqual(entry['next_address'],'word(rsp)')
        active = set(cfg['stages']['registration_return']['static_add'])
        self.assertEqual(len(active),4)
        script = controller.render(cfg)
        self.assertIn('image_address=image_address',script)
        self.assertIn("profile_deadline=time.monotonic()+1200",script)


if __name__ == '__main__': unittest.main()
