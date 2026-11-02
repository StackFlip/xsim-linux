import json
from pathlib import Path
import tempfile
import unittest
from tools.run_stat_family_probe import mappings, PREFIX, OVERLAY

class StatFamilyInstallationTests(unittest.TestCase):
    def test_compiled_public_exports_against_real_registry(self):
        # This observer-dependent test makes the staged hook compile the bridge
        # and exercise all path exports, not just the installation mapping.
        import tests.test_device_identity
        suite=unittest.defaultTestLoader.loadTestsFromName('tests.test_device_identity.DeviceIdentityTests.test_public_stat_family_real_device_inode_and_errors')
        result=unittest.TestResult();suite.run(result)
        self.assertEqual(result.testsRun,1)
        self.assertEqual(result.errors+result.failures,[])

    def test_receipt_mapping_preserves_host_and_overlay_roles(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/'installation-receipt.json').write_text(json.dumps(dict(host_install_mapping={'host':'/usr/host'},overlay_install_mapping={'sim':'usr/lib/sim'})))
            self.assertEqual(mappings(p,Path('/owned')), [('host','/usr/host'),('sim','/owned/usr/lib/sim')])
            self.assertIn('native-stat-family',str(PREFIX))
            self.assertIn('stat-family',str(OVERLAY))
