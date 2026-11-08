import itertools
import unittest
from tools.measure_display_registration_followup import configuration
class FollowupTests(unittest.TestCase):
    def test_initializer_and_migration_interleavings_fit_hardware(self):
        cfg=configuration(dict(pid=1,start='2'),'springboard')
        for order in itertools.permutations(('migration_reply','shell_checked','system_info','applications_entry','applications_loaded')):
            if order.index('migration_reply')>order.index('shell_checked'):continue
            if not order.index('system_info')<order.index('applications_entry')<order.index('applications_loaded'):continue
            active=set(cfg['initial'])
            for name in order:
                self.assertIn(name,active)
                spec=cfg['stages'][name];active.remove(name)
                active.difference_update(spec.get('remove',[]));active.update(spec.get('static_add',[]))
                self.assertLessEqual(len(active),4)
            self.assertEqual(active,{'ca_commit','client_send','display_mask','display_id'})
        self.assertEqual(cfg['stages']['applications_loaded']['vm'],0x2ea50e)
        self.assertEqual(len(bytes.fromhex(cfg['images']['sb']['sha256'])),32)
