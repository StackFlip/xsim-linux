"""Qualify the reused engine/decoder on real signals, traps and a final fault."""
import unittest
from unittest.mock import patch
from tools import observe_bootstrap_diagnosticd as observer
from tools import measure_bootstrap_diagnosticd as measurement
from tests import test_lsd_registration_observer as engine
from tests import test_display_preferences_exchange_observer as exchange


class DiagnosticLookupTests(unittest.TestCase):
    def test_reuses_received_prefix_and_provider(self):
        self.assertEqual(str(measurement.previous.PREFIX), '/mnt/DATA/xsim-linux-cache/bsv84p')
        self.assertEqual(measurement.previous.PIN, '1c4859bba3ae1e97c1cc732b5d490380258a6f2d8ae006a6745cc7e06b20e734')

    def test_parent_can_arm_before_its_libraries_are_loaded(self):
        suffix='/RuntimeRoot/sbin/launchd_sim'
        self.assertTrue(measurement.target_mapped('r-x '+suffix,suffix,'launchd'))
        self.assertFalse(measurement.target_mapped('r-x '+suffix,suffix,'lsd'))
        self.assertFalse(measurement.target_mapped('unrelated',suffix,'launchd'))
        self.assertFalse(measurement.target_mapped('r-x '+suffix+'_trampoline',suffix,'launchd'))
        self.assertFalse(measurement.target_mapped('r-- '+suffix,suffix,'launchd'))

    def test_engine_rt_trap_fault_and_live_detach(self):
        with patch.object(engine, 'render', observer.render):
            engine.RegistrationObserverTests().capture('fault')

    def test_wire_decoder_and_accept_expression_on_signals_trap_fault(self):
        def rendered(config):
            from pathlib import Path
            config['stages']['registration_entry']=config['stages'].pop('a')
            config['initial']=['registration_entry']
            config['registration_ready']=str(Path(config['release_path']).with_name('registration-ready.json'))
            config['stages']['registration_entry']['accept']='mach_message(rdi).get("id") == 0x20000000'
            config['stages']['b']['accept']='registration_ready()'
            return observer.render(config)
        with patch.object(exchange.observer, 'render', rendered):
            exchange.ExchangeTests().test_exact_added_expressions_and_failure_preservation()

    def test_bounded_wire_refusals(self):
        exchange.ExchangeTests().test_descriptor_lengths_and_mapping_bounds()

    def test_both_schedules_rearm_and_stay_within_hardware_slots(self):
        routes = {
            'lsd': ['registration_entry','lookup','request','pipe_call','mach_call','mach_return','mach_call',
                    'mach_return','pipe_return','api_return','endpoint_return'],
            'launchd': ['receive','decoded','handler','service','service_return',
                        'backend_error','demux_return','reply_send','reply_sent'],
        }
        for role, route in routes.items():
            cfg=observer.configuration(dict(pid=1,start='2'),role)
            sites=set(cfg['initial'])
            for name in route:
                self.assertIn(name,sites)
                spec=cfg['stages'][name]
                sites.difference_update(spec.get('remove',[]))
                if spec.get('once',True): sites.discard(name)
                sites.update(spec.get('add',[])+spec.get('static_add',[]))
                self.assertLessEqual(len(sites),4,(role,name,sites))
            self.assertEqual(sites,{'lookup','registration_return'} if role == 'lsd' else set(cfg['initial']))


if __name__ == '__main__': unittest.main()
