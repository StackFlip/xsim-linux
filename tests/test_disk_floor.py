"""The 50 GiB free-space floor that every live run checks before it starts."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import disk_floor  # noqa: E402


def fake_statvfs(available_bytes, frsize=4096):
    class Stats:
        f_frsize = frsize
        f_bavail = available_bytes // frsize

    return lambda _path: Stats


def missing(_path):
    raise FileNotFoundError(2, 'No such file or directory')


class DiskFloorTest(unittest.TestCase):
    def test_default_floor_is_50_gib(self):
        self.assertEqual(disk_floor.FLOOR_GIB, 50)

    def test_at_floor_is_ok(self):
        ok, available, floor = disk_floor.check(statvfs=fake_statvfs(50 * disk_floor.GIB))
        self.assertTrue(ok)
        self.assertEqual(available, floor)

    def test_below_floor_refuses(self):
        ok, _, _ = disk_floor.check(statvfs=fake_statvfs(50 * disk_floor.GIB - 4096))
        self.assertFalse(ok)
        self.assertEqual(disk_floor.main([], statvfs=fake_statvfs(20 * disk_floor.GIB)), 1)

    def test_above_floor_exits_zero(self):
        self.assertEqual(disk_floor.main([], statvfs=fake_statvfs(213 * disk_floor.GIB)), 0)

    def test_custom_floor(self):
        self.assertEqual(disk_floor.main(['--floor-gib', '10'], statvfs=fake_statvfs(20 * disk_floor.GIB)), 0)

    def test_unreadable_path_exits_two_and_summary_is_not_ok(self):
        self.assertEqual(disk_floor.main([], statvfs=missing), 2)
        ok, line = disk_floor.summary(statvfs=missing)
        self.assertFalse(ok)
        self.assertIn('cannot read', line)

    def test_summary_names_refusal(self):
        ok, line = disk_floor.summary(statvfs=fake_statvfs(10 * disk_floor.GIB))
        self.assertFalse(ok)
        self.assertIn('BELOW FLOOR', line)


if __name__ == '__main__':
    unittest.main()
