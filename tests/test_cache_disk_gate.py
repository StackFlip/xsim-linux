import unittest
from tools.cache_disk_gate import busy_ms, fraction, device
from unittest.mock import patch


class CacheDiskGateTests(unittest.TestCase):
    def test_device_and_busy_field(self):
        text = '8 0 sda 1 2 3 4 5 6 7 8 9 120 11\n8 16 sdb 1 2 3 4 5 6 7 8 9 250 11'
        self.assertEqual(busy_ms(text, (8, 16)), 250)
        with self.assertRaises(ValueError):
            busy_ms(text, (8, 32))

    def test_btrfs_source_and_parent_disk(self):
        with patch('tools.cache_disk_gate.subprocess.check_output', side_effect=['systemd-1\n/dev/sdb1\n', 'sdb\n', '8:16\n']):
            self.assertEqual(device(), (8, 16))

    def test_fraction(self):
        a = dict(device=(8, 16), monotonic=5, busy_ms=100)
        b = dict(device=(8, 16), monotonic=35, busy_ms=15100)
        self.assertEqual(fraction(a, b), .5)
        with self.assertRaises(ValueError):
            fraction(a, a)
