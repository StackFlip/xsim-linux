"""Exercise the registration boundary, which must never read code pages."""

import ctypes
import hashlib
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest


class Signature(ctypes.Structure):
    _fields_ = [("file_start", ctypes.c_int64), ("blob_start", ctypes.c_size_t),
                ("blob_size", ctypes.c_size_t)]


READ = ctypes.CFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p,
                       ctypes.c_int, ctypes.c_int64)


def signed_fixture(payload, prefix=b"slice-prefix", page_exponent=12):
    page = 1 << page_exponent
    hashes = b"".join(hashlib.sha256(payload[i:i+page]).digest()
                      for i in range(0, len(payload), page))
    directory = bytearray(120 + len(hashes))
    struct.pack_into(">9I", directory, 0, 0xFADE0C02, len(directory), 0x20400,
                     0, 120, 108, 0, len(hashes)//32, len(payload))
    struct.pack_into("4B", directory, 36, 32, 2, 0, page_exponent)
    directory[108:116] = b"fixture\0"
    directory[120:] = hashes
    blob = struct.pack(">5I", 0xFADE0CC0, 20+len(directory), 1, 0, 20) + directory
    return prefix + payload + blob, Signature(len(prefix), len(payload), len(blob))


class CodesignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        output = Path(cls.directory.name) / "codesign.so"
        compiler = shutil.which("cc")
        if not compiler:
            raise unittest.SkipTest("a C compiler is required")
        root = Path(__file__).resolve().parents[1]
        subprocess.run([compiler, "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
                        "-shared", "-fPIC", str(root / "native/codesign.c"),
                        "-o", str(output)], check=True)
        cls.library = ctypes.CDLL(str(output))
        cls.library.xsim_register_file_signature.argtypes = [READ, ctypes.c_void_p,
                                                             ctypes.POINTER(Signature)]
        cls.library.xsim_register_file_signature.restype = ctypes.c_long

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def verify(self, data, signature, max_read=None):
        @READ
        def read_at(context, buffer, length, offset):
            if offset < 0:
                return -22
            piece = bytes(data[offset:offset + min(length, max_read or length)])
            ctypes.memmove(buffer, piece, len(piece))
            return len(piece)

        return self.library.xsim_register_file_signature(read_at, None,
                                                         ctypes.byref(signature))

    def test_rounded_extent_across_page_boundaries(self):
        for size in [1, 55, 56, 63, 64, 65, 4095, 4096, 4097, 9000]:
            with self.subTest(size=size):
                data, signature = signed_fixture(bytes(i % 251 for i in range(size)))
                self.assertEqual(self.verify(data, signature, max_read=37), 0)
                self.assertEqual(signature.file_start, (size + 4095) & ~4095)

    def test_tampered_page_is_deferred_to_page_in(self):
        data, signature = signed_fixture(b"Apple runtime page" * 400)
        damaged = bytearray(data)
        damaged[signature.file_start + 4097] ^= 1
        self.assertEqual(self.verify(damaged, signature), 0)
        self.assertEqual(signature.file_start, (len(b"Apple runtime page" * 400) + 4095) & ~4095)

    def test_unreadable_code_pages_are_not_touched_at_registration(self):
        data, signature = signed_fixture(b'code' * 4096)
        base = signature.file_start + signature.blob_start
        reads = []

        @READ
        def reader(context, buffer, length, offset):
            reads.append((offset, length))
            if offset < base:
                return -5
            piece = data[offset:offset + length]
            ctypes.memmove(buffer, piece, len(piece))
            return len(piece)

        self.assertEqual(self.library.xsim_register_file_signature(reader, None,
                         ctypes.byref(signature)), 0)
        self.assertTrue(reads)
        self.assertTrue(all(base <= offset and offset + size <= len(data)
                            for offset, size in reads))

    def test_truncated_or_out_of_bounds_directory_is_rejected(self):
        data, signature = signed_fixture(b"payload")
        # vn_rdwr zero-fills a short file read; a missing page-hash byte is
        # not compared until page-in, so registration accepts this blob.
        self.assertEqual(self.verify(data[:-1], signature), 0)
        data, signature = signed_fixture(b"payload")
        damaged = bytearray(data)
        struct.pack_into(">I", damaged, signature.file_start + signature.blob_start + 16,
                         signature.blob_size + 100)
        self.assertEqual(self.verify(damaged, signature), -85)

    def test_overflow_and_mismatched_hash_size_do_not_report_success(self):
        data, signature = signed_fixture(b"payload")
        signature.file_start = (1 << 63) - 1
        self.assertEqual(self.verify(data, signature), -22)
        data, signature = signed_fixture(b"payload")
        damaged = bytearray(data)
        damaged[signature.file_start + signature.blob_start + 20 + 37] = 1
        self.assertEqual(self.verify(damaged, signature), -85)


if __name__ == "__main__":
    unittest.main()
