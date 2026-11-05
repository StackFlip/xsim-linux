import unittest
from unittest.mock import patch
from tools.measure_kernel_semaphore_original import route, configure, OUT, PREFIX, run

class OwnerRouting(unittest.TestCase):
    def test_docker_owner_only(self):
        self.assertEqual(route(['docker','exec','xsim-display','echo','/xsim-display/path']),
                         ['docker','exec','xsim-native','echo','/xsim-display/path'])
        self.assertEqual(route(['echo','xsim-display']), ['echo','xsim-display'])

    def test_separate_owned_paths(self):
        names = ('ROOT', 'PREFIX', 'V85_MODE', 'V86_MODE', 'ENUMERATION_MODE',
                 'DATAMIGRATION_MODE', 'MIGRATION_COMPLETE_MODE', 'SERVICE_LABELS', 'D')
        saved = {name: getattr(run, name) for name in names}
        try:
            configure()
            self.assertEqual(run.ROOT, OUT)
            self.assertEqual(run.PREFIX, PREFIX)
            self.assertEqual(run.D[-1], 'xsim-native')
            self.assertTrue(run.MIGRATION_COMPLETE_MODE)
        finally:
            for name, value in saved.items(): setattr(run, name, value)
