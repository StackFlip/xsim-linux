from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DefaultSignalRedelivery(unittest.TestCase):
    def test_actual_helper_target_order_and_failures(self):
        patch = (ROOT / 'native/patches/darling-sigexc-default-redelivery.patch').read_text()
        text = '\n'.join(line[1:] for line in patch.splitlines()
                         if line.startswith('+') and not line.startswith('+++'))
        start = text.index('/* BEGIN XSIM DEFAULT REDELIVERY')
        end = text.index('/* END XSIM DEFAULT REDELIVERY */')
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            (directory / 'redelivery.inc').write_text(text[start:end])
            binary = directory / 'probe'
            subprocess.run(['cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
                            '-fsanitize=undefined', '-fno-sanitize-recover=all',
                            '-I' + str(directory), str(ROOT / 'tests/sigexc_redelivery_fixture.c'),
                            '-o', str(binary)], check=True, capture_output=True)
            subprocess.run([str(binary)], check=True, capture_output=True, timeout=5)
