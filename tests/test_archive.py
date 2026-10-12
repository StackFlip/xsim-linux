import hashlib
import lzma
from pathlib import Path
import stat
import struct
import tempfile
import unittest
import zlib

from xsim.archive import Xip


def cpio(path, data=b"", mode=stat.S_IFREG | 0o644, inode=1, links=1):
    name = path.encode() + b"\0"
    header = "070707" + "".join(
        f"{value:06o}" for value in (1, inode, mode, 0, 0, links, 0)
    ) + f"{0:011o}{len(name):06o}{len(data):011o}"
    return header.encode() + name + data


def xip(path, payload, entry="Content", compress=True):
    size = 128
    chunks = [payload[i:i + size] for i in range(0, len(payload), size)]
    content = b"pbzx" + struct.pack(">Q", size)
    for chunk in chunks:
        packed = lzma.compress(chunk) if compress else chunk
        content += struct.pack(">QQ", len(chunk), len(packed)) + packed
    xml = (
        '<xar><toc><checksum style="sha1"><offset>0</offset><size>20</size></checksum>'
        f'<file><name>{entry}</name><data><offset>20</offset>'
        f'<length>{len(content)}</length><size>{len(content)}</size>'
        f'<archived-checksum style="sha1">{hashlib.sha1(content).hexdigest()}</archived-checksum>'
        '</data></file></toc></xar>'
    ).encode()
    toc = zlib.compress(xml)
    path.write_bytes(struct.pack(">4sHHQQI", b"xar!", 28, 1, len(toc), len(xml), 1)
                     + toc + hashlib.sha1(toc).digest() + content)


class ArchiveTests(unittest.TestCase):
    def test_selective_hard_link_uses_data_outside_selection(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            payload = cpio("outside/data", b"Apple binary contents", inode=42, links=2)
            payload += cpio("selected/binary", inode=42, links=2)
            payload += cpio("selected/current", b"binary", mode=stat.S_IFLNK | 0o777, inode=3)
            payload += cpio("TRAILER!!!")
            path = root / "test.xip"
            xip(path, payload)
            archive = Xip(path)
            try:
                archive.verify()
                entries = list(archive.members())
                archive.extract(entries, root / "out", lambda name: name.startswith("selected/"))
                self.assertEqual((root / "out/selected/current").read_bytes(), b"Apple binary contents")
                self.assertFalse((root / "out/outside").exists())
            finally:
                archive.close()

    def test_raw_blocks_and_embedded_package_payload(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.pkg"
            contents = b"A" * 300
            xip(path, cpio("Library/binary", contents) + cpio("TRAILER!!!"), "Payload", False)
            archive = Xip(path, "Payload")
            try:
                entry = next(archive.members())
                self.assertEqual(archive.read(entry.offset, entry.size), contents)
                self.assertEqual(archive.read(entry.offset + 100, 180), b"A" * 180)
            finally:
                archive.close()

    def test_extraction_refuses_existing_symlink_parent(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "test.xip"
            xip(path, cpio("selected/binary", b"data") + cpio("TRAILER!!!"))
            out = root / "out"
            out.mkdir()
            other = root / "other"
            other.mkdir()
            (out / "selected").symlink_to(other)
            archive = Xip(path)
            try:
                with self.assertRaisesRegex(ValueError, "Symlink in extraction path"):
                    archive.extract(list(archive.members()), out, lambda name: True)
                self.assertFalse((other / "binary").exists())
            finally:
                archive.close()

    def test_corrupt_content_fails_checksum(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.xip"
            xip(path, cpio("data", b"test") + cpio("TRAILER!!!"))
            data = bytearray(path.read_bytes())
            data[-10] ^= 1
            path.write_bytes(data)
            archive = Xip(path)
            try:
                with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                    archive.verify()
            finally:
                archive.close()


if __name__ == "__main__":
    unittest.main()
