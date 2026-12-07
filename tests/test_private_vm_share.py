"""Exercise the production conversion/fork code with concurrent RMW writers."""
import os
import re
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.environ.get('XSIM_OBSERVER_TEST_CONTAINER'),
                         'container qualification requires explicit XSIM_OBSERVER_TEST_CONTAINER')
class PrivateVmShareTests(unittest.TestCase):
    def test_conversion_fork_isolation_and_discriminating_controls(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large', prefix='private-share-') as directory:
            binary = Path(directory).resolve() / 'fixture'
            subprocess.run(['cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
                            '-ffunction-sections', '-fdata-sections', '-Wl,--gc-sections',
                            '-static', '-pthread', str(ROOT / 'tests/private_vm_share_fixture.c'),
                            '-o', str(binary)], check=True)
            container = os.environ.get('XSIM_OBSERVER_TEST_CONTAINER', 'xsim-native-aux')
            mem_entry = subprocess.run(['docker', 'exec', '--user', '0', container,
                                        str(binary), '--memory-entry'], capture_output=True,
                                       text=True, timeout=10)
            self.assertEqual(mem_entry.returncode, 0, mem_entry.stdout + mem_entry.stderr)
            self.assertIn('memory_entry_share_rw_ro=1', mem_entry.stdout)
            file_ro = subprocess.run(['docker', 'exec', '--user', '0', container,
                                      str(binary), '--file-ro-share'], capture_output=True,
                                     text=True, timeout=10)
            self.assertEqual(file_ro.returncode, 0, file_ro.stdout + file_ro.stderr)
            self.assertIn('file_ro_share_ok=1 file_rw_refused=46', file_ro.stdout)
            refusal = subprocess.run(['docker', 'exec', '--user', '0', container,
                                      str(binary), '--unsupported'], capture_output=True,
                                     text=True, timeout=10)
            self.assertEqual(refusal.returncode, 0, refusal.stdout + refusal.stderr)
            self.assertIn('unsupported result=46 source_private_and_unchanged=1', refusal.stdout)
            removal = subprocess.run(['docker', 'exec', '--user', '0', container,
                                      str(binary), '--deallocate-barrier'], capture_output=True,
                                     text=True, timeout=10)
            self.assertEqual(removal.returncode, 0, removal.stdout + removal.stderr)
            self.assertIn('deallocate_serialized=1 unmap=0 export_after_unmap=46', removal.stdout)
            for mode, expected in (('fork-after', 0), ('fork-before', 0),
                                   ('no-protect', 1), ('fork-after-unfixed', 1)):
                with self.subTest(mode=mode):
                    result = subprocess.run(['docker', 'exec', '--user', '0', container,
                                             str(binary), '--' + mode], capture_output=True,
                                            text=True, timeout=40)
                    self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                    if mode == 'no-protect':
                        # A racy copy must lose writes in some rounds, but scheduling
                        # can let individual rounds copy without a concurrent write.
                        summary = re.search(r'^private_vm_share_fixture mode=no-protect '
                                            r'rounds=200 failures=(\d+) uid=\d+$',
                                            result.stdout, re.MULTILINE)
                        self.assertIsNotNone(summary, result.stdout)
                        self.assertGreater(int(summary[1]), 0, result.stdout)
                        self.assertLessEqual(int(summary[1]), 200, result.stdout)
                    else:
                        failures = 0 if expected == 0 else 200
                        self.assertIn(f'rounds=200 failures={failures}', result.stdout)
