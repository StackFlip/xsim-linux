"""Qualify the domain extension with the ordinary signal/trap/fault fixture."""
import unittest
from unittest.mock import patch
from tools import observe_display_bootstrap_domain as domain
from tools.observe_display_container_error import render
from tests import test_lsd_registration_observer as fixture

class DomainTests(fixture.RegistrationObserverTests):
    def setUp(self):
        def renderer(c):
            return render(dict(c,bootstrap_domain=True))
        p=patch('tests.test_lsd_registration_observer.render',renderer)
        p.start();self.addCleanup(p.stop)

    def test_four_sites_and_actual_table_return(self):
        c=domain.config('/tmp/auth')
        # Offsets are added to the mapped preferred VM base, including 0x100000000.
        self.assertEqual(c['text_vm'],0)
        self.assertEqual(0x100000000-(c['text_vm']+16384-c['fat_offset'])+c['stages']['resolved']['vm'],0x100028432)
        active=set(c['initial'])
        for role in ['resolved','lookup_call','table','table_result','lookup_result']:
            self.assertIn(role,active)
            s=c['stages'][role];active.difference_update(s.get('remove',[]));active.discard(role)
            active.update(s.get('static_add',[])+s.get('add',[]))
            self.assertLessEqual(len(active),4)
        self.assertEqual(c['stages']['table']['next_address'],'word(rbp+8)')
        self.assertEqual(c['stages']['lookup_result']['vm'],0x2fed4)

    def test_unrelated_lookup_rearms_ingress(self):
        c=domain.config('/tmp/auth');s=c['stages']['lookup_call']['otherwise']
        self.assertEqual(set(s['static_add']),set(c['initial']))
        script=render(c)
        self.assertIn("spec=spec['otherwise']",script)
        self.assertIn('BP_HARDWARE_BREAKPOINT',script)
        self.assertNotIn('gdb.execute("call ',script)

class RegistrationStageTests(unittest.TestCase):
    def test_policy_insertion_and_repeated_consumption_keep_four_sites(self):
        c=domain.registration_config('/tmp/auth');active=set(c['initial'])
        for role in ['register_entry','selector_probe','server_uid','register_policy','policy_result','inserted','register_result','resolved','lookup_call','table','table_result','lookup_result']:
            self.assertIn(role,active)
            s=c['stages'][role];active.discard(role);active.difference_update(s.get('remove',[]));active.update(s.get('static_add',[])+s.get('add',[]));self.assertLessEqual(len(active),4)
        self.assertEqual(active,{'ingress_mig','ingress_dispatched','ingress_mach','resolved'})
        self.assertNotIn('finish',c['stages']['lookup_result'])
        self.assertEqual(c['max_events'],6144)
        self.assertEqual(c['stages']['register_policy']['vm'],0x26c5d)
        self.assertEqual(c['stages']['inserted']['vm'],0x29c10)
