"""Execute the production preguest gate through confirmed/failed RPC outcomes."""
import ctypes
import errno
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WRAPPER = r'''
#include <stdint.h>
static int outcome;
static int dserver_rpc_main_image_commit(int fd, uint64_t offset, uint64_t size, uint64_t header,
        uint64_t *epoch, uint32_t *pid, uint32_t *version, uint32_t *closed) {
    (void)fd; (void)offset; (void)size; (void)header; (void)epoch; (void)pid; (void)version;
    if (outcome == 1) { *closed = 1; return 0; }
    if (outcome == 2) { *closed = 1; return -95; }
    if (outcome == 3) { *closed = 2; return 0; }
    return -32; /* send/receive failure: outputs remain untouched */
}
#include "startup_commit.h"
int exercise(int fd, int result) { outcome = result; return xsim_startup_commit(fd, 0, 4096, 0x100000000); }
'''

class StartupCommitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which('cc'):
            raise unittest.SkipTest('C compiler required')
        cls.temp = tempfile.TemporaryDirectory()
        source = Path(cls.temp.name) / 'gate.c'
        source.write_text(WRAPPER)
        library = source.with_suffix('.so')
        subprocess.run(['cc', '-Wall', '-Wextra', '-Werror', '-shared', '-fPIC', '-I', str(ROOT/'native'),
                        str(source), '-o', str(library)], check=True)
        cls.library = ctypes.CDLL(str(library))
        cls.library.exercise.argtypes = [ctypes.c_int, ctypes.c_int]

    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()

    def test_guest_entry_requires_exact_closed_ack_and_always_closes_fd(self):
        for outcome, expected in [(0, 125), (1, 0), (2, 0), (3, 125)]:
            with self.subTest(outcome=outcome):
                fd = os.open('/dev/null', os.O_RDONLY)
                self.assertEqual(self.library.exercise(fd, outcome), expected)
                with self.assertRaises(OSError) as ex: os.fstat(fd)
                self.assertEqual(ex.exception.errno, errno.EBADF)
