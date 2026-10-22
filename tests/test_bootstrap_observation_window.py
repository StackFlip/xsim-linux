"""Regression cases for cleanup before the original post-migration transition."""
import unittest

from tools.bootstrap_observation_window import ObservationWindow


class ObservationWindowTests(unittest.TestCase):
    def test_migration_exit_after_startup_bound_keeps_time_for_original_trap(self):
        window = ObservationWindow(0)
        window.migration_progress(300)
        window.migration_completed(1364)
        self.assertFalse(window.expired(1364))
        self.assertFalse(window.expired(1374))
        self.assertTrue(window.expired(1544))

    def test_migration_exit_after_extended_bound_still_has_post_exit_window(self):
        window = ObservationWindow(0)
        window.migration_progress(2095)
        self.assertEqual(window.deadline(2095), 2400)
        window.migration_completed(2399)
        self.assertFalse(window.expired(2401))
        self.assertEqual(window.deadline(2401), 2579)
        window.migration_completed(2500)
        self.assertEqual(window.deadline(2500), 2579)

    def test_migration_progress_grants_only_one_finite_extension(self):
        window = ObservationWindow(0)
        for now in (2090, 2390, 2690):
            window.migration_progress(now)
            self.assertEqual(window.deadline(now), 2400)
        self.assertTrue(window.expired(2690))
        self.assertEqual(len(window.changes), 1)

    def test_old_migration_progress_does_not_extend_stall(self):
        window = ObservationWindow(100)
        window.migration_progress(400)
        self.assertTrue(window.expired(2200))
        self.assertFalse(window.extension_used)

    def test_clean_trap_preserves_capture_window_then_getters_allow_cleanup(self):
        window = ObservationWindow(0)
        window.migration_completed(1364)
        window.clean_trap(1374)
        self.assertFalse(window.expired(1545))
        window.getters_completed(1500)
        self.assertFalse(window.expired(1524))
        self.assertTrue(window.expired(1525))

    def test_startup_without_migration_remains_bounded(self):
        window = ObservationWindow(100)
        self.assertFalse(window.expired(699))
        self.assertTrue(window.expired(700))
