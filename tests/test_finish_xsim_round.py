import unittest
from pathlib import Path
from tools import finish_xsim_round


class DriverTests(unittest.TestCase):
    def test_only_private_new_build_destinations(self):
        self.assertEqual(finish_xsim_round.BASE.name,'clean-one-command-20261115-r1')
        self.assertEqual(finish_xsim_round.ROOT,Path(__file__).resolve().parents[1])
