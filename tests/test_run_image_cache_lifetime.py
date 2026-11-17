import unittest
from tools.run_image_cache_lifetime import busy


class CacheLifetimeTests(unittest.TestCase):
    def test_lane_excludes_reader_only_but_waits_for_runs_and_builds(self):
        self.assertFalse(busy('sleep infinity\napfs-fuse -o ro,allow_other image mount'))
        for cmd in ('darlingserver','launchd_sim','cmake --build /build','prepare_clean_boot','chown -R /tree'):
            self.assertTrue(busy(cmd),cmd)
