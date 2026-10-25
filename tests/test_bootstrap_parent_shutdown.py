"""Exact adapter qualification using the retained FIFO/exec/signal fixtures."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/'tools/bootstrap_parent_shutdown.py'
spec = importlib.util.spec_from_file_location('shutdown_adapter', SOURCE)
ADAPTER = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ADAPTER)
fixture_spec = importlib.util.spec_from_file_location('retained_startup_fixtures', Path(__file__).with_name('test_parent_startup_observer.py'))
FIXTURE = importlib.util.module_from_spec(fixture_spec)
fixture_spec.loader.exec_module(FIXTURE)


class BootstrapParentShutdownTests(unittest.TestCase):
    def test_exact_adapter_signal_trap_fault_and_child_send(self):
        with patch.object(FIXTURE, 'SOURCE', SOURCE):
            FIXTURE.ParentStartupObserverTests().qualify('fault', 'service_proc_terminate')

    def test_exact_adapter_bounded_detach(self):
        with patch.object(FIXTURE, 'SOURCE', SOURCE):
            FIXTURE.ParentStartupObserverTests().qualify('bound')

    def test_partial_snapshot_and_real_layout(self):
        service = bytearray(0x500)
        service[0x3a0:0x3a4] = (71).to_bytes(4, 'little')
        service[0xf8:0x100] = (0x2000).to_bytes(8, 'little')
        service[0x1a0] = 3
        service[0x480:0x480+9] = b'distnoted'
        domain = bytearray(0x3e8)
        domain[0x3e0] = 4
        def memory(address, size):
            if 0x1000 <= address and address+size <= 0x1500:
                return bytes(service[address-0x1000:address-0x1000+size])
            if address == 0x2000:
                return bytes(domain)
            raise OSError('fixture missing read')
        row = ADAPTER.snapshot(memory, 'service-stop', dict(rdi=0x1000))
        self.assertEqual((row['pid'], row['label'], row['owner'], row['domain_flags']), (71, 'distnoted', 0x2000, 4))
        failed = ADAPTER.snapshot(lambda a,s: b'', 'domain-entry', dict(rdi=0x2000))
        self.assertIn('error', failed['reads']['domain'])
        self.assertEqual(failed['reads']['domain']['raw_hex'], '')

    def test_pinned_site_validation(self):
        cfg = dict(pid=1, start_ticks='1', association_evidence='fixture', exec_argv=['fixture'],
                   wrapper_ready='fixture', images={'parent':dict(sha256=ADAPTER.PARENT_SHA)},
                   phases=ADAPTER.phases(), send=dict(operation='service_proc_terminate',
                   target_register='rdi', target_offset=0x3a0, signal_output_register='rcx', return_register='rax'))
        cfg['wrapper_images'] = {}
        ADAPTER.validate(cfg)
        cfg['phases'][0]['sites'][0]['vm_address'] = 1
        with self.assertRaisesRegex(ValueError, 'pin mismatch'):
            ADAPTER.validate(cfg)
