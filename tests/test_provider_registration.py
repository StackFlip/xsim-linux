import tempfile
import unittest
from pathlib import Path
from tools.run_provider_registration import snapshot
class PassiveRegistrationTests(unittest.TestCase):
    def test_snapshot_records_maps_and_zombie_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'12';p.mkdir();(p/'root/lib').mkdir(parents=True)
            (p/'root/lib/provider').write_bytes(b'provider')
            (p/'cmdline').write_bytes(b'launchd_sim\0')
            fields=['0']*50;fields[0]='Z';fields[19]='123';fields[49]='134'
            (p/'stat').write_text('12 (launchd_sim) '+' '.join(fields))
            (p/'maps').write_text('1000-2000 r-xp 0000 00:00 1 /lib/provider\n')
            row=snapshot(Path(tmp))[0]
            self.assertEqual((row['state'],row['raw_exit_code']),('Z','134'))
            self.assertEqual(len(row['images']['/lib/provider']),64)

    def test_stack_enable_is_forwarded_to_container(self):
        source=Path('tools/run_provider_registration.py').read_text()
        self.assertIn("'-e','XSIM_REGISTRATION_STACK='+os.environ.get('XSIM_REGISTRATION_STACK','0')",source)

    def test_stack_discovery_does_not_wait_for_file_hashes(self):
        source=Path('tools/run_provider_registration.py').read_text()
        self.assertIn("snapshot(hash_files=os.environ.get('XSIM_REGISTRATION_STACK') != '1')", source)
