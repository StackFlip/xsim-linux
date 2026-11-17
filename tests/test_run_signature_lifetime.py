import unittest
from unittest.mock import patch
from tools import run_signature_lifetime as r

class SignatureLifetimeTests(unittest.TestCase):
    def test_other_owner_detection(self):
        with patch.object(r.subprocess,'check_output',side_effect=['xsim-other\nxsim-clean-signature-p1\nother\n','COMMAND\nlaunchd\n']):
            self.assertEqual(r.other_live(),['xsim-other'])
    def test_invalid_variant(self):
        with self.assertRaises(ValueError):r.run('r1','wide')
