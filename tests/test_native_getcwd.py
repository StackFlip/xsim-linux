import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools.observe_native_getcwd import syscall_counts, record
from tools.decode_native_getcwd_stack import decode_thread

ROOT = Path(__file__).resolve().parents[1]


class NativeGetcwdTests(unittest.TestCase):
    def test_command_timeout_retains_partial_streams(self):
        def expire(command, **kwargs):
            kwargs['stdout'].write(b'partial output\n')
            kwargs['stderr'].write(b'partial error\n')
            raise subprocess.TimeoutExpired(command, kwargs['timeout'])
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            with patch('tools.observe_native_getcwd.subprocess.run', side_effect=expire):
                result = record(output, 'timeout', ['synthetic'], timeout=1)
            self.assertEqual(result.returncode, 124)
            self.assertEqual(result.stdout, b'partial output\n')
            self.assertEqual((output / 'timeout.stderr').read_bytes(), b'partial error\n')
            self.assertIn('"timed_out": true', (output / 'timeout.json').read_text())

    def test_probe_reads_real_host_ancestry_and_cwd(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            cwd = base / 'parent' / 'child'
            cwd.mkdir(parents=True)
            exe = base / 'probe'
            compiler = shutil.which('cc')
            self.assertIsNotNone(compiler)
            subprocess.run([compiler, '-std=c11', '-D_GNU_SOURCE', '-DXSIM_GETCWD_HOST_TEST',
                '-Wall', '-Wextra', '-Werror', ROOT / 'native/getcwd_probe.c', '-o', exe], check=True)
            result = subprocess.run([exe, cwd], text=True, capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertIn('GETCWD result=ok errno=0 path=' + str(cwd), result.stdout)
            self.assertIn('ANCESTRY_SELF_PARENT level=', result.stdout)
            self.assertIn('GETCWD_BEGIN\nGETCWD_END', result.stdout)
            self.assertIn('ino=' + str(os.stat(cwd).st_ino), result.stdout)
            self.assertIn('raw=', result.stdout)

    def test_trace_count_excludes_launcher_and_other_threads(self):
        trace = ('10 100.0 execve("launcher", [], []) = 0\n'
                 '20 100.1 write(1, "GETCWD_BEGIN\\n", 13) = 13\n'
                 '20 100.2 newfstatat(1, ".", {}, 0) = 0\n'
                 '21 100.3 recvmsg(0, {}, 0) = 0\n'
                 '20 100.4 recvmsg(0, {}, 0) = 0\n'
                 '20 100.5 write(1, "GETCWD_END\\n", 11) = 11\n')
        result = syscall_counts(trace)
        self.assertTrue(result['completed'])
        self.assertEqual(result['syscalls'], {'newfstatat': 1, 'recvmsg': 1})
        self.assertEqual(result['total'], 2)

    def test_timeout_is_explicit(self):
        trace = ('20 100.1 write(1, "GETCWD_BEGIN\\n", 13) = 13\n'
                 '20 100.2 write(1, "GETCWD_TIMEOUT\\n", 15) = 15\n')
        self.assertFalse(syscall_counts(trace)['completed'])

    def test_retained_device_mismatch_and_pointer_authentication(self):
        base, cwd_frame, syscall_frame = 0x1000, 0x2700, 0x2500
        raw = bytearray(0x2000)
        def put(address, fmt, value):
            struct.pack_into(fmt, raw, address - base, value)
        put(cwd_frame + 8, '<Q', 0x7df7b)
        put(cwd_frame + 0x10, '<Q', cwd_frame + 0x440)
        put(cwd_frame + 0x18, '<Q', 0xf86d6)
        raw[cwd_frame + 0x20 - base:cwd_frame + 0x25 - base] = b'/cwd\0'
        put(syscall_frame + 8, '<Q', 0x5005e)
        put(syscall_frame - 0x1030, '<Q', cwd_frame - 0x100)
        put(cwd_frame - 0x108, '<Q', 0x26628)
        put(cwd_frame - 0x100, '<I', 85)
        put(cwd_frame - 0xf8, '<Q', 101)
        put(cwd_frame - 0x40, '<I', 3)
        put(cwd_frame - 0x5c, '<I', 89)
        put(cwd_frame - 0x68, '<Q', 2)
        put(syscall_frame - 0x1034, '<I', 0x20)
        start = syscall_frame - 0x1010 - base
        raw[start:start + 7] = b'/cache\0'
        thread = dict(stack_address=base, stack_hex=raw.hex(), ptid=[1, 2, 0],
                      frames=[dict(frame=cwd_frame, returned=0x7df7b),
                              dict(frame=cwd_frame + 0x10, returned=0xf86d6),
                              dict(frame=syscall_frame, returned=0x5005e)])
        result = decode_thread(thread, 0, 0, 0)
        self.assertEqual((result['compared_child_dev'], result['returned_entry_dev']), (3, 85))
        self.assertFalse(result['device_comparison_matches'])
        self.assertEqual(result['expanded_entry_path'], '/cache')
        self.assertEqual(result['cfurl_cwd_buffer'], '/cwd')
        put(syscall_frame - 0x1030, '<Q', cwd_frame - 0xf8)
        thread['stack_hex'] = raw.hex()
        with self.assertRaisesRegex(ValueError, 'stat output'):
            decode_thread(thread, 0, 0, 0)


if __name__ == '__main__':
    unittest.main()
