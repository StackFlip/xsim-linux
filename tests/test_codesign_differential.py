"""Compare registration with unchanged XNU functions; never execute Apple code."""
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

from codesign_xnu_oracle import XNUOracle, XNU
from test_codesign import READ, Signature, signed_fixture

ROOT = Path(__file__).resolve().parents[1]
THIN = Path('/mnt/DATA/xsim-linux-cache/thin-x86_64')


class Info(ctypes.Structure):
    _fields_ = [('end_offset', ctypes.c_uint64), ('cdhash', ctypes.c_uint8 * 20),
                ('hash_type', ctypes.c_uint8)]


def signature_from_macho(data):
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


def directory(*, kind=2, limit=4097, special=None, ident=b'fixture\0',
              scatter=None, version=0x20600):
    """Independent fixture. Arbitrary page hashes must be deferred at registration."""
    name, width = {1: ('sha1', 20), 2: ('sha256', 32),
                   3: ('sha256', 20), 4: ('sha384', 48)}[kind]
    special = special or {}
    data = bytearray(108)
    data.extend(ident)
    scatter_offset = 0
    if scatter is not None:
        scatter_offset = len(data)
        data.extend(scatter)
    data.extend(bytes(max(0, 112-len(data))))
    n = max(special, default=0)
    for slot in range(n, 0, -1):
        value = special.get(slot)
        data.extend(hashlib.new(name, value).digest()[:width] if value else bytes(width))
    hash_offset = len(data)
    count = min((limit + 4095) // 4096, 4)
    data.extend(bytes([0xA5]) * width * count)
    struct.pack_into('>9I', data, 0, 0xFADE0C02, len(data), version, 0,
                     hash_offset, 108, n, count, limit)
    struct.pack_into('4B', data, 36, width, kind, 0, 12)
    struct.pack_into('>I', data, 44, scatter_offset)
    return bytes(data)


def superblob(items):
    payload, index = bytearray(), bytearray()
    for kind, data in items:
        index.extend(struct.pack('>II', kind, 12 + 8 * len(items) + len(payload)))
        payload.extend(data)
    return struct.pack('>III', 0xFADE0CC0, 12 + len(index) + len(payload), len(items)) + index + payload


def fixture(blob, prefix=b'prefix', code=b'code'):
    return prefix + code + blob, Signature(len(prefix), len(code), len(blob))


class CodesignDifferentialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which('cc'):
            raise unittest.SkipTest('a C compiler is required')
        if not XNU.is_dir():
            raise unittest.SkipTest('the read-only XNU reference is unavailable')
        cls.directory = tempfile.TemporaryDirectory()
        cls.oracle = XNUOracle(cls.directory.name)
        out = Path(cls.directory.name) / 'codesign.so'
        subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2',
                        '-shared', '-fPIC', str(ROOT / 'native/codesign.c'), '-o', str(out)], check=True)
        cls.library = ctypes.CDLL(str(out))
        cls.library.xsim_validate_file_signature.argtypes = [READ, ctypes.c_void_p,
            ctypes.POINTER(Signature), ctypes.POINTER(Info)]
        cls.library.xsim_validate_file_signature.restype = ctypes.c_long
        cls.library.xsim_register_file_signature.argtypes = [READ, ctypes.c_void_p,
            ctypes.POINTER(Signature)]
        cls.library.xsim_register_file_signature.restype = ctypes.c_long
        cls.measurements = []
        cls.comparisons = 0

    @classmethod
    def tearDownClass(cls):
        if path := os.environ.get('XSIM_CODESIGN_REPORT'):
            Path(path).write_text(json.dumps(dict(xnu_sources=cls.oracle.source_hashes,
                comparisons=cls.comparisons, real_slices=cls.measurements), indent=2) + '\n')
        cls.directory.cleanup()

    def compare(self, data, signature, *, max_read=None, fault=None, corrupt=None, expected=None):
        sig = Signature(signature.file_start, signature.blob_start, signature.blob_size)
        original = bytes(sig)
        base = sig.file_start + sig.blob_start
        reads, exceptions = [], []

        def read_bytes(length, offset):
            if offset < base or offset + length > base + sig.blob_size:
                raise AssertionError('registration attempted to read outside the signature')
            length = min(length, max_read or length)
            if fault:
                position, error = fault
                if offset >= position:
                    return error
                length = min(length, position - offset)
            piece = bytes(data[offset:offset + length])
            if corrupt is not None and offset <= corrupt < offset + len(piece):
                piece = bytearray(piece)
                piece[corrupt - offset] ^= 1
                piece = bytes(piece)
            return piece

        @READ
        def reader(context, buffer, length, offset):
            try:
                reads.append((offset, length))
                piece = read_bytes(length, offset)
                if isinstance(piece, int):
                    return piece
                ctypes.memmove(buffer, piece, len(piece))
                return len(piece)
            except Exception as error:
                exceptions.append(error)
                return -22

        info = Info()
        ctypes.memset(ctypes.byref(info), 0xCC, ctypes.sizeof(info))
        prior = bytes(info)
        error = self.library.xsim_validate_file_signature(reader, None, ctypes.byref(sig), ctypes.byref(info))
        measured_reads = reads.copy()
        self.assertEqual(exceptions, [])
        self.assertEqual(bytes(sig), original)
        # fcntl front end: 40 MiB maximum, then a logical vn_rdwr operation
        # whose EOF residual is zero-filled. No AMFI outcome is stubbed here.
        if sig.blob_size > 40 * 1024 * 1024:
            oracle_result = (-7, 0, '', 0)
        elif sig.file_start < 0 or base > 2**63 - 1 or base + sig.blob_size > 2**63 - 1:
            oracle_result = (-22, 0, '', 0)
        else:
            blob, position = bytearray(), base
            while len(blob) < sig.blob_size:
                piece = read_bytes(sig.blob_size - len(blob), position)
                if isinstance(piece, int) and piece < 0:
                    oracle_result = (piece, 0, '', 0)
                    break
                if piece == 0 or piece == b'':
                    blob.extend(bytes(sig.blob_size - len(blob)))
                    oracle_result = self.oracle.validate(blob)
                    break
                blob.extend(piece)
                position += len(piece)
            else:
                oracle_result = self.oracle.validate(blob)
        self.assertEqual(error, oracle_result[0])
        if expected is not None:
            self.assertEqual(error, expected)
        if error:
            self.assertEqual(bytes(info), prior)
        else:
            self.assertEqual((info.end_offset, bytes(info.cdhash).hex(), info.hash_type), oracle_result[1:])
        registration = self.library.xsim_register_file_signature(reader, None, ctypes.byref(sig))
        self.assertEqual(registration, error)
        self.assertEqual(sig.file_start, signature.file_start if error else info.end_offset)
        self.assertEqual((sig.blob_start, sig.blob_size), (signature.blob_start, signature.blob_size))
        self.assertEqual(exceptions, [])
        type(self).comparisons += 1
        return error, info, measured_reads

    def test_exact_x86_64_directory_size_and_old_versions(self):
        size = self.oracle.library.xnu_directory_size()
        self.assertEqual(size, 112)
        for version in (0, 0x20000, 0x20100, 0x20200, 0x20300, 0x20400, 0x20500, 0x20600):
            for length in (43, 44, 64, 108, 111, 112):
                cd = bytearray(112)
                struct.pack_into('>9I', cd, 0, 0xFADE0C02, length, version, 0,
                                 length, 0, 0, 0, 0)
                struct.pack_into('4B', cd, 36, 32, 2, 0, 12)
                self.compare(*fixture(cd), expected=0 if length == 112 else -85)

    def test_no_legacy_index_cap_and_nonprimary_directories(self):
        unknown = struct.pack('>II', 0x12345678, 8)
        blob = superblob([(42, unknown)] * 4097 + [(0x1004, directory())])
        self.compare(*fixture(blob), expected=0)
        # End of the alternate range is exclusive. Do not mistake a random
        # valid-looking directory in an unknown slot for a signing directory.
        self.compare(*fixture(superblob([(0x1005, directory())])), expected=-85)

    def test_late_io_failure_precedes_an_early_malformed_header(self):
        data, sig = fixture(superblob([(0, directory())]) + bytes(20000))
        for error in (-5, -9, -22):
            self.compare(data, sig, corrupt=sig.file_start+sig.blob_start,
                         fault=(len(data)-100, error), expected=error)

    def test_all_hash_types_raw_and_embedded_directories(self):
        for kind in (1, 2, 3, 4):
            for size in (0, 1, 55, 56, 64, 65, 111, 112, 127, 128, 129, 4096, 4097):
                cd = directory(kind=kind, limit=size, ident=b'i' * size + b'\0')
                for blob in (cd, superblob([(0, cd)])):
                    for short in (None, 1, 37, 4095):
                        with self.subTest(kind=kind, size=size, raw=blob is cd, short=short):
                            _, info, _ = self.compare(*fixture(blob), max_read=short, expected=0)
                            algo = {1: 'sha1', 2: 'sha256', 3: 'sha256', 4: 'sha384'}[kind]
                            self.assertEqual(bytes(info.cdhash), hashlib.new(algo, cd).digest()[:20])

    def test_all_indexes_validated_and_strongest_directory_selected(self):
        for kinds in [(1, 3, 2, 4), (4, 1, 3, 2), (2, 1, 1), (1, 1), (2, 4, 4)]:
            items = [(0 if i == 0 else 0x1000 + i - 1, directory(kind=k, limit=k*4096))
                     for i, k in enumerate(kinds)]
            self.compare(*fixture(superblob(items)))
        for kind in (0x1000, 42, 0x10000):
            self.compare(*fixture(superblob([(0, directory()), (kind, b'bad')])), expected=-85)
        self.compare(*fixture(superblob([])), expected=-85)
        self.compare(*fixture(superblob([(42, b'unknown!')])), expected=-85)

    def test_full_directory_structure_and_exact_error_codes(self):
        cd = directory(limit=9000)
        for offset, width in [(0,4), (4,4), (8,4), (16,4), (20,4), (24,4), (28,4),
                              (32,4), (36,1), (37,1), (39,1), (44,4), (48,4),
                              (56,8), (96,1), (100,4), (104,4)]:
            for value in (0, 1, 11, 12, 14, 20, 32, 48, 107, 108, len(cd), len(cd)+1, 0xFFFFFFFF):
                damaged = bytearray(cd)
                damaged[offset:offset+width] = (value % (1 << (8*width))).to_bytes(width, 'big')
                with self.subTest(offset=offset, value=value):
                    self.compare(*fixture(superblob([(0, damaged)])))
        for payload in (b'', b'\0'*7, b'\0'*8, b'\0'*12):
            self.compare(*fixture(payload), expected=-85)
        data, _ = fixture(cd)
        for s in [Signature(-1, 0, 12), Signature(2**63-1, 1, 12),
                  Signature(0, 2**64-1, 12), Signature(0, 0, (40 << 20)+1)]:
            self.compare(data, s)

    def test_scatter_strings_linkage_and_deferred_code_limit_checks(self):
        sentinel = bytes(24)
        for scatter in [sentinel, struct.pack('>IIQQ', 2, 50, 1, 0)+sentinel,
                        struct.pack('>IIQQ', 0xFFFFFFFF, 0, 0, 0)+struct.pack('>IIQQ',1,0,0,0)+sentinel,
                        struct.pack('>IIQQ', 1, 0, 0, 0)]:
            self.compare(*fixture(directory(scatter=scatter)))
        for ident in [b'', b'no terminator', b'name\0', b'\xff\0']:
            self.compare(*fixture(directory(ident=ident, limit=0)))
        cd = bytearray(directory(limit=0xFFFFFFFF))
        struct.pack_into('>Q', cd, 56, 2**63)
        _, info, _ = self.compare(*fixture(cd), expected=0)
        self.assertEqual(info.end_offset, 2**32)

    def test_auxiliary_special_slots_present_missing_corrupt_and_duplicate(self):
        blob = struct.pack('>II', 0xFADE8181, 12) + b'blob'
        for kind in (1, 2, 3, 4):
            for slot in (8, 9, 10, 11):
                cd = directory(kind=kind, special={slot: blob})
                self.compare(*fixture(superblob([(0, cd), (slot, blob)])), expected=0)
                self.compare(*fixture(superblob([(0, cd)])), expected=-1)
                self.compare(*fixture(superblob([(0, directory(kind=kind)), (slot, blob)])), expected=-1)
                self.compare(*fixture(superblob([(0, cd), (slot, blob[:-1]+b'X')])), expected=-1)
                self.compare(*fixture(superblob([(0, cd), (slot, blob), (slot, blob)])), expected=-85)
                self.compare(*fixture(superblob([(0, directory(kind=kind, special={slot: None}))])), expected=0)
        for slot, magic in [(5, 0xFADE7171), (7, 0xFADE7172)]:
            item = struct.pack('>II', magic, 8)
            self.compare(*fixture(superblob([(0, directory()), (slot, item)])), expected=0)
            self.compare(*fixture(superblob([(0, directory()), (slot, item), (slot, item)])), expected=-85)
            self.compare(*fixture(superblob([(0, directory()), (slot, blob)])), expected=-85)

    def test_every_truncation_corruption_and_read_error(self):
        data, sig = signed_fixture(bytes(range(73)))
        for end in range(len(data)+1):
            self.compare(data[:end], sig)
        for pos in range(len(data)):
            self.compare(data, sig, corrupt=pos)
        for pos in range(sig.file_start+sig.blob_start, len(data)+1):
            for error in (0, -5, -9, -22):
                self.compare(data, sig, fault=(pos, error))
        rng = random.Random(0xC0DE)
        for _ in range(400):
            damaged = bytearray(data)
            for _ in range(rng.randrange(1, 5)):
                damaged[rng.randrange(sig.file_start + sig.blob_start, len(data))] = rng.randrange(256)
            self.compare(damaged, sig)

    def test_real_slices_return_the_same_end_hash_and_errors_without_code_reads(self):
        paths = [THIN / (name + '.x86_64') for name in
                 ['Preferences', 'Foundation', 'UIKitCore', 'libxpc.dylib']]
        if not all(path.is_file() for path in paths):
            self.skipTest('read-only runtime Mach-O fixtures are unavailable')
        for path in paths:
            with self.subTest(path=path), path.open('rb') as stream:
                with mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
                    sig = signature_from_macho(data)
                    _, info, reads = self.compare(data, sig, expected=0)
                    self.measurements.append(dict(path=str(path), sha256=hashlib.sha256(data).hexdigest(),
                        slice_offset=sig.file_start, signature_offset=sig.blob_start,
                        signature_bytes=sig.blob_size, end_offset=info.end_offset,
                        cdhash=bytes(info.cdhash).hex(), hash_type=info.hash_type,
                        reads=len(reads), bytes_read=sum(n for _, n in reads),
                        code_reads=0, max_request=max(n for _, n in reads)))
                    self.compare(data, sig, corrupt=sig.file_start, expected=0)
                    self.compare(data, sig, corrupt=sig.file_start+sig.blob_start, expected=-85)


if __name__ == '__main__':
    unittest.main()
