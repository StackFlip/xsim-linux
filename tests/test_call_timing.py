"""Compile the real fork recorder and verify its binary format and reducer."""
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from tools.reduce_call_timing import reduce, call_names

SOURCE = Path(os.environ.get('XSIM_TIMING_SERVER_SOURCE', '/mnt/DATA/xsim-linux-cache/rb1/server-timing'))


class CallTimingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (SOURCE / 'tests/call_timing.cpp').exists():
            raise unittest.SkipTest('timing fork checkout unavailable')
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.binary = cls.root / 'test'
        subprocess.run(['c++', '-O2', '-std=c++17', '-Wall', '-Wextra', '-Werror',
                        '-I', str(SOURCE / 'xsim'), str(SOURCE / 'tests/call_timing.cpp'),
                        '-o', str(cls.binary)], check=True)
        cls.header = cls.root / 'rpc.h'
        cls.header.write_text('dserver_callnum_one = 1U,\ndserver_callnum_two = (2U | DSERVER_CALL_UNMANAGED_FLAG),\n')

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_record_and_reduce(self):
        capture = self.root / 'capture.bin'
        subprocess.run([str(self.binary), 'synthetic', str(capture)], check=True)
        result = reduce(capture, self.header)
        self.assertEqual((result['count'], result['overflow'], result['dropped']), (2, 1, 2))
        group = result['by_call']['1']
        self.assertEqual(group['queue']['total_ns'], 20)
        self.assertEqual(group['service']['total_ns'], 50)
        self.assertEqual(group['suspended']['total_ns'], 30)
        self.assertEqual(group['delivery']['total_ns'], 10)
        self.assertEqual(result['by_process']['11']['service']['total_ns'], 40)
        self.assertEqual(result['slowest']['queue'][0]['number'], 2)
        self.assertEqual(result['slowest']['suspended'][0]['kind_mask'], (1 << 2) | (1 << 32))
        self.assertEqual(call_names(self.header)[0x80000002], 'two')
        self.assertEqual(result['backlog'][0]['main_backlog'], 2)

    def test_off_has_no_file(self):
        path = self.root / 'absent.bin'
        subprocess.run([str(self.binary), 'off', str(path)], check=True)
        self.assertFalse(path.exists())

    def test_precommit_selects_timing_harness(self):
        from tools.check_observers import select
        files = {'tests/test_call_timing.py': b'import unittest\n'}
        self.assertEqual(select({'tools/reduce_call_timing.py'}, files), ['test_call_timing'])

    def test_truncated_rejected(self):
        path = self.root / 'truncated.bin'
        path.write_bytes(struct.pack('<Q', 1))
        with self.assertRaisesRegex(ValueError, 'truncated'):
            reduce(path, self.header)
