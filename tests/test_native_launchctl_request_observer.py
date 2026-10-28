import os
from pathlib import Path
import struct
import unittest
from tools import observe_native_launchctl_request as r

class PassiveTests(unittest.TestCase):
    def test_decode_send_and_receive_only(self):
        for option,send in [(0x314003,24),(0x314002,0)]:
            raw=struct.pack('<IIIIQiIIIIIQ',38,42,42,2,0x1234,option,send,56,77,0,0,0)+bytes(16)
            rows=r.frames(raw,0x1000)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['option'],option)
            self.assertEqual(rows[0]['send_size'],send)
            self.assertEqual(rows[0]['rcv_name'],77)
            self.assertEqual(r.frames(raw[:56],0x1000),rows)
    def test_bad_frame_rejected(self):
        self.assertEqual(r.frames(bytes(128),1),[])
    def test_read_bounds(self):
        for address,size in [(0,4),(1,0),(1,65537)]:
            with self.assertRaises(ValueError):r.memory(os.getpid(),address,size)
    def test_identity_is_current_lifetime(self):
        row=r.identity(os.getpid())
        self.assertEqual(row['pid'],os.getpid())
        self.assertEqual(row['ppid'],os.getppid())
    def test_current_call_ends_on_reply_or_next_call(self):
        pending={}
        line='Received call #38 (mach) from PID 119 (42), TID 119 (42)'
        r.update_calls([line,'[P:119(42)][T:119(42)] Successfully read 24 byte(s) at 0x1234'],pending)
        self.assertEqual(pending[(119,119)]['reads'],[dict(size=24,address=0x1234)])
        r.update_calls(['[P:119(42)][T:119(42)] Replying to call #38'],pending)
        self.assertFalse(pending)
        r.update_calls([line,'Received call #60 (sem) from PID 119 (42), TID 119 (42)'],pending)
        self.assertEqual(pending[(119,119)]['number'],60)

    def test_passive_readiness_and_stop_are_finite(self):
        import tempfile,threading
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);stop=threading.Event();ready=threading.Event()
            stop.set()
            r.observe(root/'capture',root/'absent-log',stop,ready)
            self.assertTrue(ready.is_set())
            self.assertEqual(__import__('json').loads((root/'capture/pending.json').read_text()),[])
            self.assertTrue((root/'capture/receipt.json').exists())

    def test_current_sample_authenticates_namespaces_and_fds(self):
        sample=r.capture(os.getpid())
        self.assertEqual(sample['namespaces']['mnt'],os.readlink('/proc/self/ns/mnt'))
        self.assertIn('1',sample['fds'])
        self.assertEqual(sample['pid'],os.getpid())

    def test_linux_pathname_arguments_and_nested_s2c(self):
        self.assertEqual(r.pathname_argument('6 0x1234 0x4567'.split()),0x1234)
        self.assertEqual(r.pathname_argument('257 0xffffff9c 0x5678'.split()),0x5678)
        self.assertIsNone(r.pathname_argument(['running']))
        pending={}
        r.update_calls(['Received call #38 (mach) from PID 67 (21), TID 67 (21)',
                        'Received call #86821393 (dserver_callnum_s2c) from PID 67 (21), TID 67 (21)'],pending)
        self.assertEqual(pending[(67,67)]['number'],38)

    def test_finite_samples_retain_disappearance(self):
        import tempfile,json
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d,patch.object(r,'capture',side_effect=FileNotFoundError),patch.object(r.time,'sleep'):
            r.sample_current(123,Path(d)/'samples',2)
            self.assertEqual(len(list((Path(d)/'samples').glob('*.json'))),2)
        with self.assertRaises(ValueError):r.sample_current(1,'unused',101)
