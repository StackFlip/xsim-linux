"""Qualify the exact adapter and its bounded raw command/result capture."""
import importlib.util
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/'tools/bootstrap_parent_signal_note.py'
spec = importlib.util.spec_from_file_location('signal_note_adapter', SOURCE)
ADAPTER = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ADAPTER)
fspec = importlib.util.spec_from_file_location('signal_note_fixture', Path(__file__).with_name('test_parent_startup_observer.py'))
FIXTURE = importlib.util.module_from_spec(fspec)
fspec.loader.exec_module(FIXTURE)


class BootstrapParentSignalNoteTests(unittest.TestCase):
    def test_exact_adapter_signals_trap_then_fault(self):
        with patch.object(FIXTURE, 'SOURCE', SOURCE):
            FIXTURE.ParentStartupObserverTests().qualify('fault')

    def test_exact_adapter_bounded_detach(self):
        with patch.object(FIXTURE, 'SOURCE', SOURCE):
            FIXTURE.ParentStartupObserverTests().qualify('bound')

    def test_raw_registration_survives_topology_failure_and_pairs_result(self):
        event = struct.pack('<QhHiQIIq4Q', 15, -6, 0x25, 0x15000000, 0x501, 0, 0, 0, 0,0,0,0)
        memory = {0x1000:struct.pack('<QQI', 0x4444, 0, 0x21), 0x2000:event}
        def read(address, size):
            for base, raw in memory.items():
                if base <= address and address+size <= base+len(raw):
                    return raw[address-base:address-base+size]
            raise OSError('unmapped fixture')
        capture = ADAPTER.NoteCapture(read)
        regs = dict(rsp=0x1000, rdi=(1<<64)-1, rsi=0x2000, rdx=1, rcx=0, r8=0, r9=0)
        row = capture.capture('qos-entry', regs, 12)
        self.assertTrue(row['selected'])
        self.assertIn('error', row)
        self.assertEqual(row['changes'][0]['ident'], 15)
        self.assertEqual(row['command']['flags'], 0x21)
        returned = capture.capture('qos-result', dict(rax=(1<<64)-22,rbp=0xff8), 12)
        self.assertEqual(returned['provider_errno'], 22)
        self.assertTrue(returned['paired'])
        self.assertTrue(returned['caller_matches'])
        self.assertFalse(capture.capture('qos-result', dict(rax=0,rbp=0xff8),13)['paired'])

    def test_short_command_and_event_are_rejected(self):
        capture = ADAPTER.NoteCapture(lambda a,s:b'')
        row = capture.capture('qos-entry', dict(rsp=1,rdi=0,rsi=0,rdx=1,rcx=0,r8=0,r9=0),1)
        self.assertEqual(row['reads']['caller']['raw_hex'], '')
        self.assertIn('short signal-note read', row['error'])
        with self.assertRaisesRegex(ValueError, 'short kevent'):
            ADAPTER.decode_qos(b'')

    def test_channel_reply_and_drop_copyout_keep_raw_bytes(self):
        reply = struct.pack('<iiI4xq',5,0xdead,0,0)
        event = struct.pack('<QhHIqQ2Q',15,0,0x1a1,0,0,0x5000,0,0)
        def memory(address,size):
            return {0x1000-0x38:reply,0x2000:event}[address][:size]
        capture = ADAPTER.NoteCapture(memory)
        capture.topology = dict(unote=0x5000)
        row = capture.capture('copyout-reply',dict(rax=24,r14=14,rbp=0x1000,rbx=0x2000),1)
        self.assertEqual(row['reply'],dict(command=5,code=0xdead,fflags=0,data=0))
        self.assertEqual(row['receive_result'],24)
        self.assertEqual(row['reads']['channel-reply']['raw_hex'],reply.hex())
        row = capture.capture('copyout-result',dict(rax=0,rbx=0x2000),1)
        self.assertTrue(row['selected'])
        self.assertEqual(row['event64']['filter'],0)
        self.assertEqual(row['event64']['data'],0)

    def test_production_phases_and_image_pins(self):
        cfg = dict(pid=1,start_ticks='1',association_evidence='fixture',exec_argv=['fixture'],
                   wrapper_ready='fixture',wrapper_images={},phases=ADAPTER.phases(),
                   images={n:dict(sha256=s) for n,s in [('parent',ADAPTER.PARENT_SHA),
                   ('dispatch',ADAPTER.DISPATCH_SHA),('provider',ADAPTER.PROVIDER_SHA)]})
        ADAPTER.validate(cfg)
        cfg['phases'][0]['sites'][0]['vm_address'] = '1'
        with self.assertRaisesRegex(ValueError, 'pinned signal-note'):
            ADAPTER.validate(cfg)
