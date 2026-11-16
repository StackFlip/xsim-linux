import unittest
from tools.replay_xsim_inventory import canonical


class CanonicalTests(unittest.TestCase):
    def test_cache_bind_alias_on_each_filesystem(self):
        for filesystem in ('btrfs', 'ext4', 'xfs', 'tmpfs', 'overlay'):
            with self.subTest(filesystem=filesystem):
                mounts={7:dict(fstype=filesystem, root='/xsim-linux-cache/fs1',
                               mount_point='/cache')}
                self.assertEqual(canonical('/cache/tree/file', dict(mnt=7), mounts, 0),
                                 '/mnt/DATA/xsim-linux-cache/fs1/tree/file')
                self.assertEqual(canonical('/cache-other/file', dict(mnt=7), mounts, 0),
                                 '/cache-other/file')
