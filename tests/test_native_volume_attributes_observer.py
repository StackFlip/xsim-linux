"""Exercise the final renderer with ordinary signals, traps, faults and detach."""
from tests.test_lsd_registration_observer import RegistrationObserverTests
from tools.observe_native_volume_attributes import render
from unittest.mock import patch

class Qualification(RegistrationObserverTests):
    def setUp(self):
        p=patch('tests.test_lsd_registration_observer.render',render)
        p.start();self.addCleanup(p.stop)

class CensusRaceTests(__import__('unittest').TestCase):
    def test_exited_loader_is_skipped_before_any_attach(self):
        import threading
        from types import SimpleNamespace
        from unittest.mock import patch
        from tools.observe_native_volume_attributes import capture
        controller=SimpleNamespace(processes=lambda:[dict(comm='mldr',pid=123)])
        with patch('tools.observe_native_volume_attributes.time.monotonic',side_effect=[0,1,500]),patch('tools.observe_native_volume_attributes.time.sleep'),patch('pathlib.Path.read_text',side_effect=FileNotFoundError):
            with self.assertRaisesRegex(RuntimeError,'CoreServices not observed'):capture(controller,threading.Event())


class GetterStageTests(__import__('unittest').TestCase):
    @property
    def config(self):
        import json
        from pathlib import Path
        from tools.observe_native_volume_attributes import configure
        original=json.loads(Path('/mnt/DATA/xsim-linux-cache/bootstrap-container-manager-startup-20261027-r1/capture/registration-config.json').read_text())
        return configure(original,Path('/mnt/DATA/xsim-linux-cache/native-lsd-volume-attributes-20261028-r1/prepared'))

    def test_getter_stage_reads_statfs_fsid_and_mount_name(self):
        stages=self.config['stages']
        getter=stages['volume_getter']
        self.assertEqual(getter['vm'],0x26a4f)
        self.assertEqual(getter['image'],'csi')
        self.assertTrue(getter['selected_only'])
        self.assertIn('opaque(rdi+0x30,8)',getter['capture']['statfs_fsid'])
        self.assertIn('string(rdi+0x58)',getter['capture']['selected_mount'])
        self.assertEqual(stages['preparation_mount']['static_add'],['volume_getter','preparation_mount_return'])
        self.assertEqual(stages['preparation_mount_return']['capture']['field_before'],'word(rbx+0x70) & 0xffffffff')

    def test_openat_fd_identity_is_observer_owned(self):
        capture=self.config['stages']['lower_linux_return']['capture']
        self.assertIn('fd_identity(pid,saved',capture['fd_identity'])
        self.assertIn("number']==257",capture['openat_identity'])
        self.assertIn('fd_identity(pid,rax)',capture['openat_identity'])

    def simulate(self,stages,sequence,initial):
        """Mirror the engine's transitions; adding a fifth site must fail."""
        sites=set(initial);peak=len(sites);armed=[]
        for kind,resolved in sequence:
            assert kind in sites,(kind,'hit while not armed; sites='+repr(sites))
            spec=stages[kind]
            for name in spec.get('remove',[])+[kind]:
                sites.discard(name)
            for name in spec.get('add',[])+spec.get('static_add',[])+([resolved] if resolved else []):
                assert name in sites or len(sites)<4,(kind,'would exceed four hardware sites')
                sites.add(name)
            peak=max(peak,len(sites))
            armed.append((kind,sorted(sites)))
        return peak,armed

    def test_success_path_stays_within_four_sites_armed_for_getter(self):
        stages=self.config['stages']
        sequence=['preparation_mount','volume_getter','preparation_mount_return',
                  'preparation_mount_written']
        peak,armed=self.simulate(stages,[(kind,None) for kind in sequence],
            ['volume_producer','resource_return','preparation_mount'])
        self.assertEqual(peak,4)
        window=dict(armed)['preparation_mount']
        self.assertIn('volume_getter',window)
        self.assertEqual(len(window),4)

    def test_prior_failure_path_stays_within_four_sites(self):
        stages=self.config['stages']
        syscall=['lower_linux','lower_linux_return']*3
        failure=['resource_entry','url_entry','preparation_path','preparation_path_return',
                 'preparation_attributes','preparation_attributes_return','preparation_parse',
                 'preparation_branch','preparation_prepare','preparation_table','preparation_table_return',
                 'preparation_table_decision','preparation_mount_attributes','lower_adapter',
                 *syscall,'lower_linux','lower_linux_return','lower_raw',
                 'preparation_mount_attributes_return','preparation_failure','preparation_prepare_return',
                 'resource_return']
        resolutions={'preparation_branch':'preparation_prepare','preparation_prepare_return':None,
                    'url_return':None,'resource_return':None}
        peak,_=self.simulate(stages,[(kind,resolutions.get(kind)) for kind in failure],['resource_entry'])
        self.assertLessEqual(peak,4)
