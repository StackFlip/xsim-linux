import unittest
from pathlib import Path
class CleanBootTests(unittest.TestCase):
    def test_launcher_selects_private_container_and_records_load(self):
        source=Path('tools/run_clean_boot.py').read_text()
        self.assertIn("XSIM_DISPLAY_CONTAINER='xsim-clean-boot'",source)
        self.assertIn("lifetime_load.monitor",source)
        self.assertIn("'result.json'",source)
