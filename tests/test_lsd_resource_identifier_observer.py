import unittest
from tools.observe_lsd_resource_identifier import configure, render
from tests.test_lsd_registration_observer import RegistrationObserverTests
from tools import observer_mapped_image


class ConfigurationTests(unittest.TestCase):
    def test_scoped_sites_and_cleanup(self):
        original=dict(stages=dict(resource_entry=dict(remove=[],static_add=[]),
            resource_return=dict(remove=[],static_add=[]),modern_getattr_entry={},modern_getattr_return={}))
        config=configure(original)
        self.assertEqual(original['stages']['resource_entry']['remove'],[])
        self.assertEqual(config['stages']['resource_entry']['static_add'],['modern_getattr_entry'])
        for role in ('expand','linux'):
            self.assertIn(role+'_return',config['stages']['resource_return']['remove'])
        self.assertIn('BP_HARDWARE_BREAKPOINT',render(config))
