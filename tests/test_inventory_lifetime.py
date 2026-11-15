import unittest
from tools import run_inventory_lifetime as runner


class InventoryLifetimeTests(unittest.TestCase):
    def test_owned_paths(self):
        self.assertEqual(runner.TREE.name, 'b')
        self.assertEqual(runner.BASE.name, 'clean-one-command-20261115-r1')
        self.assertTrue(runner.EVIDENCE.is_relative_to(runner.ROOT))
