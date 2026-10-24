import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from tools.signal_isolation_probe import validate_group

ROOT = Path(__file__).resolve().parents[1]


class SignalIsolationProbeTests(unittest.TestCase):
    def test_containment_rejects_unknown_reused_and_supervisor_members(self):
        supervisor = dict(pid=10, pgid=10, sid=10)
        parent = dict(pid=20, pgid=20, sid=20, start_ticks=3, state='S', ppid=10)
        sibling = dict(pid=21, pgid=20, sid=20, start_ticks=4, state='S', ppid=20)
        child = dict(pid=22, pgid=20, sid=20, start_ticks=5, state='S', ppid=20)
        members = [parent, sibling, child]
        self.assertTrue(validate_group(supervisor, parent, sibling, child, members))
        for bad in (members + [dict(pid=99)], members[:-1],
                    [parent, sibling, {**child, 'start_ticks': 99}],
                    [parent, sibling, {**child, 'sid': 10}],
                    [parent, sibling, {**child, 'state': 'Z'}]):
            with self.assertRaises(RuntimeError):
                validate_group(supervisor, parent, sibling, child, bad)
        with self.assertRaises(RuntimeError):
            validate_group({**supervisor, 'pgid': 20}, parent, sibling, child, members)

    def test_real_fixture_group_delivery_and_positive_pid_control(self):
        for group in (False, True):
            with self.subTest(group=group), tempfile.TemporaryDirectory() as directory:
                output = Path(directory) / 'round'
                child = ('import os,signal,sys,json;'
                         'print(json.dumps(dict(ready=True,linux_tgid=os.getpid())),flush=True);'
                         'sys.stdin.read(1);'
                         f'os.kill({0 if group else "os.getpid()"},signal.SIGTERM)')
                command = [sys.executable, str(ROOT / 'tools/signal_isolation_probe.py'),
                           '--command-json', json.dumps([sys.executable, '-c', child]),
                           '--output', str(output)]
                completed = subprocess.run(command, capture_output=True, text=True, timeout=30)
                self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
                result = json.loads((output / 'result.json').read_text())
                self.assertTrue(result['delivery'])
                self.assertEqual(len(result['before_delivery']), 3)
                self.assertEqual(result['remaining_group'], [])
                self.assertEqual(result['parent_sigterm_count'], int(group))
                self.assertEqual(result['sibling_sigterm_count'], int(group))
                waits = [json.loads(line) for line in (output / 'waits.jsonl').read_text().splitlines()]
                self.assertTrue(any(item['raw_status'] == 15 and item['signaled'] for item in waits))
                self.assertTrue(any(item['exit_code'] == 0 for item in waits))


if __name__ == '__main__':
    unittest.main()


class CurrentSignalPatchTests(unittest.TestCase):
    def test_current_build_accepts_only_separate_exact_client_contracts(self):
        from unittest.mock import patch
        from tools.build_sigexc import (CURRENT_KERNEL_SHA, BOOTSTRAP_KERNEL_SHA,
                                        verify_current_client)
        for value in (CURRENT_KERNEL_SHA, BOOTSTRAP_KERNEL_SHA):
            with patch('tools.build_sigexc.digest', return_value=value):
                self.assertEqual(verify_current_client(Path('client')), value)
        for value in ('0' * 64, BOOTSTRAP_KERNEL_SHA[:-1] + '0'):
            with patch('tools.build_sigexc.digest', return_value=value):
                with self.assertRaises(ValueError):
                    verify_current_client(Path('client'))

    def test_current_patch_retains_prior_bindings_and_redirects_one_entry(self):
        import hashlib
        import struct
        from types import SimpleNamespace
        from unittest.mock import patch
        from xsim.macho import Segment
        from tools.patch_darling_kernel import patch_current_signal
        data = bytearray(0x4000)
        data[0x1000:0x100b] = bytes.fromhex('554889e54881ec20030000')
        data[0x3100:0x3104] = b'old\x90'
        for field, offset in ((24, 0x3120), (32, 0x3130), (40, 0x3140)):
            struct.pack_into('<II', data, 0x40 + field, offset, 8)
            data[offset:offset + 8] = bytes([field]) * 8
        struct.pack_into('<II', data, 0x40 + 16, 0x3100, 4)
        data[0x100 + 8:0x100 + 24] = b'__XSIM_KERN'.ljust(16, b'\0')
        struct.pack_into('<Q', data, 0x100 + 72 + 40, 16)
        data[0x200 + 8:0x200 + 24] = b'__LINKEDIT'.ljust(16, b'\0')
        data[0x2000:0x2010] = bytes(range(16))
        image = SimpleNamespace(data=bytes(data), command_size=0x300, command_count=4,
            symbols={'_sigexc_handler': 0x1000}, file_offset=lambda address: address,
            segments=[Segment('__TEXT', 0, 0x2000, 0, 0x2000),
                      Segment('__XSIM_KERN', 0x2000, 0x1000, 0x2000, 0x1000),
                      Segment('__LINKEDIT', 0x3000, 0x1000, 0x3000, 0x1000)],
            commands=[(0x80000022, 0x40, 48), (0x19, 0x100, 152),
                      (0x19, 0x200, 72), (0xc, 0x280, 40)])
        with tempfile.TemporaryDirectory() as directory:
            source, target = Path(directory) / 'accepted', Path(directory) / 'candidate'
            source.write_bytes(data)
            with self.assertRaises(ValueError):
                patch_current_signal(source, target)
            self.assertFalse(target.exists())
            with patch('tools.build_sigexc.CURRENT_KERNEL_SHA', hashlib.sha256(data).hexdigest()), \
                    patch('tools.patch_darling_kernel.MachO') as macho:
                macho.open.return_value = image
                report = patch_current_signal(source, target)
            output = target.read_bytes()
            self.assertEqual(output[0x2000:0x2010], data[0x2000:0x2010])
            self.assertEqual(output[0x3100:0x3104], b'old\x90')
            new_size = struct.unpack_from('<I', output, 0x40 + 20)[0]
            growth = new_size - 4
            self.assertEqual(output[0x3104 + growth:], data[0x3104:])
            for field, offset in ((24, 0x3120), (32, 0x3130), (40, 0x3140)):
                self.assertEqual(struct.unpack_from('<I', output, 0x40 + field)[0], offset + growth)
            self.assertLessEqual(0x3100 + new_size, struct.unpack_from('<I', output, 0x40 + 24)[0])
            self.assertEqual(report['added_binding_offset'], 16)
            self.assertEqual(output[0x1000:0x1002], b'\xff\x25')
            self.assertEqual(0x1006 + struct.unpack_from('<i', output, 0x1002)[0], 0x2010)
            self.assertIn(b'_xsim_sigexc_handler\0', output[0x3100:0x3100 + new_size])
            self.assertEqual(output[0x1008:0x100b], data[0x1008:0x100b])
            self.assertEqual(len(output[:len(data)]), len(data))
