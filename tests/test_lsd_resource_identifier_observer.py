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


class ExtendedSignalQualification(RegistrationObserverTests):
    def setUp(self):
        from unittest.mock import patch
        self.renderer=patch('tests.test_lsd_registration_observer.render',render)
        self.renderer.start()
        self.addCleanup(self.renderer.stop)


class BoundaryTests(unittest.TestCase):
    def test_full_statx_and_taken_successors_use_authenticated_sites(self):
        from tools.observe_lsd_resource_identifier import boundary_config
        original=dict(stages=dict(resource_entry=dict(remove=[],static_add=[]),
            resource_return=dict(remove=[],static_add=[]),modern_getattr_entry={},modern_getattr_return={}))
        config=boundary_config(configure(original));stages=config['stages']
        expression=stages['linux_return']['capture']['statx']
        result=eval(expression,{'__builtins__':{}},dict(saved={'linux_entry':dict(number=332,arg5=123)},opaque=lambda a,n:(a,n)))
        self.assertEqual(result,(123,256))
        self.assertEqual(stages['common_rejection']['vm'],0x2e74)
        self.assertEqual(stages['common_taken']['vm'],0x3483)
        self.assertEqual(stages['common_taken']['remove'],['common_fallthrough'])
        self.assertIn('common_taken',stages['resource_return']['remove'])
        self.assertIn('table_identity',render(config))
