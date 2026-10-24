import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class FcntlProtectionTests(unittest.TestCase):
    def test_linux_vfs_error_order_and_forwarding(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large', prefix='fcntl-protection-test-') as directory:
            binary = pathlib.Path(directory) / 'fixture'
            built = subprocess.run(['cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
                                    '-DXSIM_FCNTL_HOST_TEST', str(ROOT / 'native/fcntl_protection.c'),
                                    str(ROOT / 'tests/fcntl_protection_fixture.c'), '-o', str(binary)],
                                   capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            result = subprocess.run([str(binary)], capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
