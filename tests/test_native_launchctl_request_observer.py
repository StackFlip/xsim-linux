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
