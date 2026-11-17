import unittest
from tools.refine_main_call_timing import bounds
class RefineTests(unittest.TestCase):
    def test_boundary_does_not_assign_unknown_suspension_position(self):
        self.assertEqual(bounds(10,20,7,12,15),((0,3),(0,3)))
        self.assertEqual(bounds(10,20,7,1,30),((3,3),(7,7)))
