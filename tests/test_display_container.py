import os
import unittest
from unittest.mock import patch
from tools.display_container import container_name

class ContainerTests(unittest.TestCase):
    def test_default(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(container_name(), 'xsim-display')
    def test_private(self):
        with patch.dict(os.environ, XSIM_DISPLAY_CONTAINER='xsim-clean-boot'):
            self.assertEqual(container_name(), 'xsim-clean-boot')
    def test_private_rebase(self):
        with patch.dict(os.environ, XSIM_DISPLAY_CONTAINER='xsim-rebase-ext'):
            self.assertEqual(container_name(), 'xsim-rebase-ext')
    def test_other_owner_rejected(self):
        with patch.dict(os.environ, XSIM_DISPLAY_CONTAINER='xsim-native'):
            with self.assertRaises(ValueError): container_name()
    def test_container_selection_does_not_rename_viewer(self):
        from pathlib import Path
        text=Path('tools/run_display_host_services.py').read_text()
        self.assertIn("self.kit/'xsim-display'",text)
