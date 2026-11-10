"""Compare read-ahead with the frozen pre-optimization verifier on host data.

Apple images are only opened read-only; faults/corruption exist in the reader,
never in a modified file. Set XSIM_CODESIGN_REPORT to save measured read counts.
"""
import ctypes
import hashlib
import json
import mmap
import os
from pathlib import Path
import random
import shutil
import struct
import subprocess
import tempfile
import unittest

from test_codesign import READ, Signature, signed_fixture


ROOT = Path(__file__).resolve().parents[1]
THIN = Path('/mnt/DATA/xsim-linux-cache/thin-x86_64')
RUNTIME = Path('/mnt/DATA/xsim-linux-cache/host-runtime-mount/root/Library/Developer/'
               'CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')


def signature_from_macho(data):
    """Locate x86_64 and LC_CODE_SIGNATURE without changing/copying the slice."""
    start = 0
    if data[:4] == b'\xca\xfe\xba\xbe':
        count, = struct.unpack_from('>I', data, 4)
        slices = [struct.unpack_from('>5I', data, 8 + 20 * i) for i in range(count)]
        start = next(row[2] for row in slices if row[0] == 0x01000007)
    if data[start:start + 4] != b'\xcf\xfa\xed\xfe':
        raise ValueError('expected an x86_64 Mach-O slice')
    count, = struct.unpack_from('<I', data, start + 16)
    cursor = start + 32
    for _ in range(count):
        cmd, size = struct.unpack_from('<II', data, cursor)
        if cmd == 0x1d:
            offset, length = struct.unpack_from('<II', data, cursor + 8)
            return Signature(start, offset, length)
        cursor += size
    raise ValueError('LC_CODE_SIGNATURE is missing')


class CodesignDifferentialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which('cc')
        if not compiler:
            raise unittest.SkipTest('a C compiler is required')
        cls.directory = tempfile.TemporaryDirectory()
        cls.libraries = []
        for name, source in [('old', ROOT / 'tests/codesign_legacy.c'),
                             ('new', ROOT / 'native/codesign.c')]:
            output = Path(cls.directory.name) / (name + '.so')
            subprocess.run([compiler, '-std=c11', '-Wall', '-Wextra', '-Werror',
                            '-O2', '-shared', '-fPIC', str(source), '-o', str(output)], check=True)
            library = ctypes.CDLL(str(output))
            library.xsim_register_file_signature.argtypes = [READ, ctypes.c_void_p,
                                                              ctypes.POINTER(Signature)]
            library.xsim_register_file_signature.restype = ctypes.c_long
            cls.libraries.append(library)
        cls.measurements = []

    @classmethod
    def tearDownClass(cls):
        if path := os.environ.get('XSIM_CODESIGN_REPORT'):
            Path(path).write_text(json.dumps(cls.measurements, indent=2) + '\n')
        cls.directory.cleanup()

    def compare(self, data, signature, *, max_read=None, fault=None, corrupt=None,
                expected=None):
        results, counts = [], []
        for library in self.libraries:
            sig = Signature(signature.file_start, signature.blob_start, signature.blob_size)
            count = {'total': 0, 'code': 0, 'hash_or_header': 0, 'max_request': 0}

            callback_errors = []

            def read_bytes(buffer, length, offset):
                count['total'] += 1
                count['max_request'] = max(count['max_request'], length)
                key = 'code' if sig.file_start <= offset < signature.file_start + sig.blob_start else 'hash_or_header'
                count[key] += 1
                size = min(length, max_read or length)
                if fault is not None:
                    position, result = fault
                    # A static unreadable boundary: reads up to it may be short.
                    end = signature.file_start + sig.blob_start
                    if position >= end:
                        end = len(data) + 65536
                    if position <= offset < end:
                        return result
                    if offset < position:
                        size = min(size, position - offset)
                piece = bytes(data[offset:offset + size])
                if corrupt is not None and offset <= corrupt < offset + len(piece):
                    piece = bytearray(piece)
                    piece[corrupt - offset] ^= 1
                    piece = bytes(piece)
                ctypes.memmove(buffer, piece, len(piece))
                return len(piece)

            @READ
            def read_at(context, buffer, length, offset):
                try:
                    return read_bytes(buffer, length, offset)
                except Exception as error:
                    callback_errors.append(error)
                    return -22

            result = library.xsim_register_file_signature(read_at, None, ctypes.byref(sig))
            self.assertEqual(callback_errors, [])
            results.append((result, sig.file_start, sig.blob_start, sig.blob_size))
            counts.append(count)
        self.assertEqual(results[0], results[1])
        if expected is not None:
            self.assertEqual(results[1][0], expected)
        if results[1][0] != 0:
            self.assertEqual(results[1][1], signature.file_start)
        return results[1], counts

    def test_legacy_source_is_pinned(self):
        source = (ROOT / 'tests/codesign_legacy.c').read_text().replace(
            '/* Frozen verifier from 99c446ef; differential oracle, not production code. */\n'
            '#include "../native/codesign.h"', '#include "codesign.h"')
        self.assertEqual(hashlib.sha256(source.encode()).hexdigest(),
                         'c59b79934b18f73bef64244f12efb39216eef14c9f75ad8b4b852f9d31e8519a')

    def test_page_sizes_partial_reads_and_hashlib_fixtures(self):
        for exponent in [1, 6, 8, 9, 12, 14, 20]:
            for size in sorted({1, 55, 56, 63, 64, 65, (1 << exponent) - 1,
                                1 << exponent, (1 << exponent) + 1, 32769}):
                data, sig = signed_fixture(bytes(i % 251 for i in range(size)),
                                           page_exponent=exponent)
                for max_read in [None, 37, 255, 4095]:
                    with self.subTest(exponent=exponent, size=size, max_read=max_read):
                        result, _ = self.compare(data, sig, max_read=max_read, expected=0)
                        self.assertEqual(result[1], size)

    def test_every_truncation_and_single_byte_corruption(self):
        # Tiny pages cover several hashes while every byte of the input is varied.
        data, sig = signed_fixture(bytes(range(73)), page_exponent=4)
        for end in range(len(data) + 1):
            with self.subTest(truncated=end):
                self.compare(data[:end], sig)
        for position in range(len(data)):
            with self.subTest(corrupted=position):
                self.compare(data, sig, corrupt=position)

    def test_malformed_headers_and_signature_arguments(self):
        data, sig = signed_fixture(b'page' * 2200)
        base = sig.file_start + sig.blob_start
        for relative, width in [(0, 4), (4, 4), (8, 4), (12, 4), (16, 4),
                                *[(20 + n, 4) for n in range(0, 36, 4)],
                                (56, 1), (57, 1), (59, 1), (64, 4), (76, 8)]:
            for value in [0, 1, 31, 32, 63, 64, 65, 0x20100, 0x20300,
                          (1 << (width * 8)) - 1]:
                damaged = bytearray(data)
                damaged[base + relative:base + relative + width] = (value % (1 << (8 * width))).to_bytes(width, 'big')
                self.compare(damaged, sig)
        for start, blob, size in [(-1, sig.blob_start, sig.blob_size),
                                  (2**63 - 1, 1, 12), (1, 2**64 - 1, 12),
                                  (0, 0, 0), (0, 0, 11), (0, 0, (64 << 20) + 1)]:
            self.compare(data, Signature(start, blob, size), expected=-22)
        rng = random.Random(0xC0DE)
        for _ in range(300):
            damaged = bytearray(data)
            for _ in range(rng.randrange(1, 6)):
                position = rng.randrange(base, len(data))
                damaged[position] = rng.randrange(256)
            self.compare(damaged, sig)

    def test_read_ahead_errors_do_not_preempt_earlier_hash_errors(self):
        data, sig = signed_fixture(b'page' * 20000)
        hashes = sig.file_start + sig.blob_start + 100
        for position in [sig.file_start, sig.file_start + 255, sig.file_start + 4096,
                         sig.file_start + 16383, sig.file_start + 65536,
                         hashes, hashes + 31, hashes + 32, hashes + 511]:
            for error in [0, -5, -9, -22]:
                for corrupt in [None, sig.file_start, sig.file_start + 4096, hashes]:
                    with self.subTest(position=position, error=error, corrupt=corrupt):
                        self.compare(data, sig, fault=(position, error), corrupt=corrupt)

    def test_truncated_hash_batch_preserves_auth_failure(self):
        data, sig = signed_fixture(b'page' * 10000)
        hashes = sig.file_start + sig.blob_start + 100
        for end in [hashes + 32, hashes + 33, hashes + 63, len(data) - 1]:
            self.compare(data[:end], sig, corrupt=sig.file_start, expected=-80)
            self.compare(data[:end], sig, expected=-22)
        for error in [0, -5, -9]:
            self.compare(data, sig, fault=(sig.file_start + 4096, error),
                         corrupt=sig.file_start, expected=-80)

    def test_real_signed_slices(self):
        paths = [THIN / (name + '.x86_64') for name in
                 ['Preferences', 'Foundation', 'UIKitCore', 'libxpc.dylib']]
        mil = THIN / 'MIL.x86_64'
        if not mil.is_file():
            mil = RUNTIME / 'System/Library/PrivateFrameworks/MIL.framework/MIL'
        paths.append(mil)
        available = [path for path in paths if path.is_file()]
        if not available:
            self.skipTest('read-only runtime Mach-O fixtures are unavailable')
        for path in available:
            with self.subTest(path=path), path.open('rb') as stream:
                with mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
                    sig = signature_from_macho(data)
                    result, counts = self.compare(data, sig, expected=0)
                    self.assertLess(counts[1]['total'], counts[0]['total'] / 10)
                    self.assertLessEqual(counts[1]['max_request'], 16384)
                    self.measurements.append(dict(path=str(path), sha256=hashlib.sha256(data).hexdigest(),
                        slice_offset=sig.file_start, covered=result[1], old=counts[0], new=counts[1],
                        reduction=counts[0]['total'] / counts[1]['total']))
                    # Virtual corruption of original bytes, without changing the file.
                    self.compare(data, sig, corrupt=sig.file_start, expected=-80)


if __name__ == '__main__':
    unittest.main()
