"""Compile and exercise the fork's actual LoaderPin, including counted reads."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class LoaderPinPerfTests(unittest.TestCase):
    def test_actual_fork_header(self):
        source = Path(os.environ.get('XSIM_PERF_SERVER_SOURCE', '/mnt/DATA/xsim-linux-cache/pf3/server'))
        if not (source / 'tests/loader_pin.cpp').exists():
            self.skipTest('performance fork checkout unavailable')
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / 'test'
            subprocess.run(['c++', '-std=c++17', '-Wall', '-Wextra', '-Werror',
                            '-I', str(source / 'xsim'), str(source / 'tests/loader_pin.cpp'),
                            '-Wl,--wrap=open', '-Wl,--wrap=pread', '-o', str(binary)], check=True)
            subprocess.run([str(binary), str(Path(tmp) / 'loader')], check=True)
