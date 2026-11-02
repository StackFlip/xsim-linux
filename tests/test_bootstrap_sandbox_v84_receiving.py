"""Server-only receiving and continuation schedule checks; reuse signal fixtures."""
import unittest
from tools import receive_bootstrap_sandbox_v84 as receiver
from tests import test_bootstrap_registration_stage as prior
from tests import test_bootstrap_stat_family_receiving as guards
from tests import test_bootstrap_mapdb_measurement as tail

class SandboxReceivingTests(unittest.TestCase):
    def test_mutable_and_corrupt_input_refused(self):
        guards.StatFamilyReceivingTests().test_frozen_payload_and_mutation_refusal()

    def test_original_stage_schedule_signals_and_fault(self):
        prior.RegistrationStageTests().fixture(8,1)

    def test_failure_stage_signals_and_fault(self):
        prior.RegistrationStageTests().fixture(7)

    def test_continuation_has_three_slots_and_clears_previous_sites(self):
        cfg=receiver.configuration(dict(pid=1,start='2'))
        s=cfg['stages']
        self.assertFalse(s['registration_return']['finish'])
        self.assertEqual(s['registration_return']['static_add'],['outer_return'])
        self.assertEqual(s['outer_return']['vm'],0xabfe0)
        self.assertEqual(s['outer_return']['static_add'],['registration_log','runloop','listener'])
        self.assertIn('linux_entry',s['outer_return']['remove'])
        self.assertEqual(s['runloop']['vm'],0x170a74)
        self.assertEqual(s['listener']['vm'],0xf7e3c)
