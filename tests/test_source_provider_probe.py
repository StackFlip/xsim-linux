import unittest
from tools.probe_source_provider import checked_name
class PrivateProbeTests(unittest.TestCase):
    def test_only_private_clean_names(self):
        self.assertEqual(checked_name('xsim-clean-source-m1-probe'),'xsim-clean-source-m1-probe')
        for n in ['xsim-native','xsim-display','xsim-clean-;stop']:
            with self.assertRaises(ValueError):checked_name(n)
