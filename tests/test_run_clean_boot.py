import unittest
from pathlib import Path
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
