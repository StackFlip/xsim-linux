import hashlib
from pathlib import Path
import subprocess
import unittest

from tools import build_listxattr_path as build
from xsim.macho import MachO

CLIENT = Path('/mnt/DATA/xsim-linux-cache/bootstrap-lsd-store-ownership-20261106-r1-copy2/prepared/provider/libsystem_kernel.dylib')


class ListxattrPathTests(unittest.TestCase):
    def test_launch_budget_excludes_preflight_receipts(self):
        import tempfile
        from tools.measure_listxattr_path import live_attempts
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            for name in ('live1.json', 'attempt3-live.json', 'attempt3-disk-floor-live.json'):
                (p/name).write_text('{}')
            self.assertEqual(len(live_attempts(p)), 2)

    def test_measurement_is_private_and_synthetic(self):
        from tools.measure_listxattr_path import command, PREFIX, WORK
        cmd = command(WORK / 'probe-build/probe')
        self.assertIn('xsim-native', cmd)
        self.assertIn('DPREFIX=' + str(PREFIX), cmd)
        self.assertEqual(cmd[-1], '--xattr')
        self.assertNotIn('xsim-bootstrap', cmd)

    def test_unknown_input_refused(self):
        with self.assertRaises(ValueError):
            build.client_delta(b'not an authenticated compatibility client')

    @unittest.skipUnless(CLIENT.exists(), 'frozen client unavailable')
    def test_only_two_argument_loads_change(self):
        old = CLIENT.read_bytes()
        new = build.client_delta(old)
        image = MachO(old)
        expected = set()
        for address in build.SITES:
            offset = image.file_offset(address)
            self.assertEqual(new[offset:offset+7], build.NEW)
            expected.update((offset+1, offset+3))
        self.assertEqual({i for i, (a,b) in enumerate(zip(old,new)) if a != b}, expected)
        self.assertEqual(len(old), len(new))
        with self.assertRaises(ValueError):
            build.client_delta(new)

    def test_replacement_instruction_is_expanded_buffer_address(self):
        # Independently assemble the required pointer expression: a load would
        # dereference the buffer and fail this comparison.
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/'p.s').write_text('.text\n.globl path\npath:\nlea -0x1010(%rbp), %rdi\n')
            subprocess.run(['cc','-c',str(root/'p.s'),'-o',str(root/'p.o')],check=True,capture_output=True)
            subprocess.run(['objcopy','-O','binary','-j','.text',str(root/'p.o'),str(root/'p.bin')],check=True,capture_output=True)
            self.assertEqual((root/'p.bin').read_bytes(), build.NEW)
