import unittest
from tools.run_display_keepserving import StopPolicy


class KeepServingTests(unittest.TestCase):
    def test_migration_requires_45_minutes_of_quiet(self):
        p = StopPolicy(0)
        p.activity(100, migration=True)
        self.assertIsNone(p.reason(2799))
        p.activity(2799)
        self.assertIsNone(p.reason(5498))
        self.assertEqual(p.reason(5499), '45-minutes-without-springboard-activity-after-migration')

    def test_restart_is_not_itself_a_stop(self):
        p = StopPolicy(0)
        p.restart = 100
        self.assertIsNone(p.reason(4599))
        self.assertEqual(p.reason(4600), '75-minutes-after-lsd-restart-without-migration')
        p.activity(4600, migration=True)
        self.assertIsNone(p.reason(4600))

    def test_total_limit_applies_with_continuous_activity(self):
        p = StopPolicy(0)
        p.activity(12599, migration=True)
        self.assertIsNone(p.reason(12599))
        self.assertEqual(p.reason(12600), '3.5-hours-total')
