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

    def test_mount_selection_sites_are_scoped_and_removed(self):
        original=dict(stages=dict(resource_entry=dict(remove=[],static_add=[]),
            resource_return=dict(remove=[],static_add=[]),modern_getattr_entry={},modern_getattr_return={},
            volume_property_call=dict(add=[]),volume_property_result=dict(remove=[])))
        config=configure(original)
        self.assertEqual(config['stages']['statfs_entry']['vm'],0x62d30)
        self.assertIn('getfsstat_return',config['stages']['volume_property_result']['remove'])
        self.assertIn('2168',config['stages']['statfs_return']['capture']['buffer'])
        self.assertIn('BP_HARDWARE_BREAKPOINT',render(config))

    def test_mount_buffer_expression_uses_only_observer_evaluator_names(self):
        original=dict(stages=dict(resource_entry=dict(remove=[],static_add=[]),
            resource_return=dict(remove=[],static_add=[]),modern_getattr_entry={},modern_getattr_return={},
            volume_property_call=dict(add=[]),volume_property_result=dict(remove=[])))
        expression=configure(original)['stages']['getfsstat_return']['capture']['buffer']
        for pointer,size,expected in [(0,0,(0,128)),(4096,104064,(4096,104064)),(4096,262144,(4096,131072))]:
            value=eval(expression,{'__builtins__':{}},dict(saved={'getfsstat_entry':{'arg1':pointer,'arg2':size}},rax=46,opaque=lambda a,n=128:(a,n)))
            self.assertEqual(value,expected)
