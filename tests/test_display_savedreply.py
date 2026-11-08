import unittest
from tools.run_display_savedreply import admitted


class LoadAdmissionTests(unittest.TestCase):
    def test_requires_empty_census_and_low_load(self):
        self.assertTrue(admitted(1, 5.99))
        self.assertFalse(admitted(1, 6))
        self.assertFalse(admitted(0, 0))
        self.assertFalse(admitted(2, 0))
