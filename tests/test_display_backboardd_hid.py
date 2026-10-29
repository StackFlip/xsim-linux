import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import verify_display_backboardd_hid as m
class Lifecycle(unittest.TestCase):
    def test_rebase_keys_and_values(self):
        self.assertEqual(m.rebase({'old':['old/path']},[('old','new')]),{'new':['new/path']})
    def test_private_sockets(self):
        self.assertTrue(str(m.A).startswith('/mnt/DATA/xsim-linux-cache/display-hid-aux-'))
