import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class FcntlOfdTests(unittest.TestCase):
    def test_real_linux_ofd_ownership_and_errors(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large', prefix='bootstrap-ofd-test-') as directory:
            binary = pathlib.Path(directory) / 'fixture'
            built = subprocess.run(['cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
                                    '-DXSIM_OFD_HOST_TEST', str(ROOT / 'native/fcntl_ofd.c'),
                                    str(ROOT / 'tests/fcntl_ofd_fixture.c'), '-o', str(binary)],
                                   capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            result = subprocess.run([str(binary), str(pathlib.Path(directory) / 'db')],
                                    capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
