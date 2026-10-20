"""Real file-backed mapping controls for the pre-guest descriptor observation."""
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class MainImageDescriptorTests(unittest.TestCase):
    def test_actual_descriptor_and_mapping_controls(self):
        with tempfile.TemporaryDirectory() as temporary:
            executable = pathlib.Path(temporary) / 'main-image-descriptor'
            built = subprocess.run([
                'cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2',
                '-I', str(ROOT / 'native'),
                str(ROOT / 'tests/fixtures/main_image_descriptor.c'),
                '-o', str(executable)], capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            for case in ('match', 'fat-offset', 'mutable-backing', 'different-object',
                         'wrong-offset', 'bounds', 'non-executable',
                         'private-modification', 'dyld', 'header-span', 'bad-descriptor'):
                with self.subTest(case=case):
                    result = subprocess.run([str(executable), case],
                                            capture_output=True, text=True, timeout=10)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn('authority=0', result.stdout)
