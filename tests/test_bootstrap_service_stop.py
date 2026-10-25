"""Qualify exact observer bytes and capture operation failures without inference."""
import importlib.util
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'tools/bootstrap_service_stop.py'
spec=importlib.util.spec_from_file_location('service_stop_adapter',SOURCE)
ADAPTER=importlib.util.module_from_spec(spec);spec.loader.exec_module(ADAPTER)
fspec=importlib.util.spec_from_file_location('service_stop_fixture',Path(__file__).with_name('test_parent_startup_observer.py'))
FIXTURE=importlib.util.module_from_spec(fspec);fspec.loader.exec_module(FIXTURE)


class BootstrapServiceStopTests(unittest.TestCase):
    def test_exact_observer_signals_trap_then_fault(self):
        with patch.object(FIXTURE,'SOURCE',SOURCE):
            FIXTURE.ParentStartupObserverTests().qualify('fault','service_proc_terminate')

    def test_exact_observer_bounded_detach(self):
        with patch.object(FIXTURE,'SOURCE',SOURCE):
            FIXTURE.ParentStartupObserverTests().qualify('bound')

    def test_failed_name_lookup_is_paired_with_actual_arguments(self):
        capture=ADAPTER.Capture(lambda a,n:struct.pack('<I',0)[:n])
        entry=dict(rdi=0x103,rsi=89,rdx=0x4000,rcx=0,rsp=0x9000)
        capture.capture('task_name_call',entry,12)
        row=capture.capture('task_name_result',dict(rax=5,rsp=0x9000),12)
        self.assertTrue(row['paired'])
        self.assertEqual(row['entry']['arguments']['rsi'],89)
        self.assertEqual((row['result_signed32'],row['output_name']),(5,0))
        self.assertEqual(ADAPTER.transition('task_name_result',dict(rax=5)),'failure')
        self.assertIsNone(ADAPTER.transition('task_name_result',dict(rax=0)))

    def test_partial_read_preserves_failure_and_raw_bytes(self):
        capture=ADAPTER.Capture(lambda a,n:b'\x01')
        capture.capture('task_info_call',dict(rdi=7,rsi=15,rdx=0x2000,rcx=0x3000,rsp=0x4000),1)
        row=capture.capture('task_info_result',dict(rax=4,rsp=0x4000),1)
        self.assertTrue(row['paired'])
        self.assertEqual(row['result_signed32'],4)
        self.assertEqual(row['reads']['output-count']['raw_hex'],'01')
        self.assertIn('short service-stop read',row['error'])

    def test_original_phases_pinned_and_both_calls_covered(self):
        cfg=dict(pid=1,start_ticks='1',association_evidence='fixture',exec_argv=['fixture'],
                 wrapper_ready='fixture',wrapper_images={},phases=ADAPTER.phases(),channel_reply=True,
                 send=dict(operation='service_proc_terminate',target_register='rdi',target_offset=0x3a0,signal_output_register='rcx',return_register='rax'),
                 images={n:dict(sha256=h)for n,h in [('parent',ADAPTER.note.PARENT_SHA),('dispatch',ADAPTER.note.DISPATCH_SHA),('provider',ADAPTER.note.PROVIDER_SHA),('kernel',ADAPTER.note.KERNEL_SHA)]})
        ADAPTER.validate(cfg)
        self.assertEqual(len(cfg['phases']),16)
        calls={s['vm_address']for p in cfg['phases']for s in p['sites']if s.get('role')=='send'}
        self.assertEqual(calls,{'0x100019d65','0x100019fdf'})
        cfg['phases'][-1]['sites'][0]['vm_address']='1'
        with self.assertRaisesRegex(ValueError,'pinned service-stop'):
            ADAPTER.validate(cfg)

    def test_raw_unsupported_return_and_errno_are_measured(self):
        memory={0x5000:struct.pack('<i',45),0x6000-4:struct.pack('<i',45),0x7000-0xc:struct.pack('<I',7)}
        cap=ADAPTER.Capture(lambda a,n:memory[a][:n])
        cap.capture('raw_proc',dict(rdi=7,rsi=63,rdx=0,rcx=0,r8=0,r9=0,rsp=0x8000),4)
        row=cap.capture('raw_result',dict(rax=(1<<64)-45,rbp=0x7ff8),4)
        self.assertTrue(row['paired'])
        self.assertEqual(row['result_signed64'],-45)
        self.assertEqual(row['entry']['arguments']['rdi'],7)
        self.assertEqual(cap.capture('unsupported',dict(rbp=0x7000),4)['call_number'],7)
        self.assertEqual(cap.capture('errno_value',dict(rax=0x5000),4)['errno'],45)
        self.assertEqual(cap.capture('public_result',dict(rbp=0x6000),4)['return_value'],45)
        self.assertEqual(ADAPTER.transition('raw_result',{}),'api-return')
        self.assertEqual(len(ADAPTER.phases(backend=True)),16)
