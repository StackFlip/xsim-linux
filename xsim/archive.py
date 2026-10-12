"""Read Xcode's XAR/PBZX/CPIO archive without unpacking the whole SDK.

PBZX blocks are independent, so a CPIO index lets us skip large SDK files and
resolve hard links even when their data is outside the selected directory.
"""

from __future__ import annotations

import bisect
import bz2
from collections import OrderedDict
from dataclasses import asdict, dataclass
import hashlib
import json
import lzma
import os
from pathlib import Path, PurePosixPath
import stat
import struct
import sys
import xml.etree.ElementTree as ET
import zlib


@dataclass
class Member:
    path: str
    mode: int
    dev: int
    inode: int
    links: int
    offset: int
    size: int


class Xip:
    def __init__(self, path: Path, content_entry="Content"):
        self.path = path.resolve()
        self.file = self.path.open("rb")
        self.cache = OrderedDict()
        header = self.file.read(28)
        if len(header) != 28:
            raise ValueError("Truncated XAR header")
        magic, header_size, version, compressed, expanded, algorithm = struct.unpack(
            ">4sHHQQI", header
        )
        if magic != b"xar!" or version != 1 or header_size < 28:
            raise ValueError("Not a supported XIP/XAR archive")
        if compressed > 16 * 1024 * 1024 or expanded > 64 * 1024 * 1024:
            raise ValueError("XAR table of contents is too large")
        self.file.seek(header_size)
        toc_compressed = self.file.read(compressed)
        decoder = zlib.decompressobj()
        toc_xml = decoder.decompress(toc_compressed, expanded + 1)
        if len(toc_xml) != expanded or not decoder.eof:
            raise ValueError("Invalid XAR table of contents size")
        toc = ET.fromstring(toc_xml).find("toc")
        if toc is None:
            raise ValueError("Missing XAR table of contents")
        heap = header_size + compressed
        if algorithm == 1:
            checksum = toc.find("checksum")
            self.file.seek(heap + int(checksum.findtext("offset")))
            if self.file.read(20) != hashlib.sha1(toc_compressed).digest():
                raise ValueError("XAR table of contents checksum mismatch")
        entries = {entry.findtext("name"): entry for entry in toc.findall("file")}
        content = entries.get(content_entry)
        if content is None:
            raise ValueError(f"XAR archive has no {content_entry} entry")
        self.start = heap + int(content.findtext("data/offset"))
        self.length = int(content.findtext("data/length"))
        self.sha1 = content.findtext("data/archived-checksum")
        self.end = self.start + self.length
        if self.end > self.path.stat().st_size:
            raise ValueError("Truncated XIP Content entry")
        self.metadata = None
        if "Metadata" in entries:
            entry = entries["Metadata"]
            self.file.seek(heap + int(entry.findtext("data/offset")))
            payload = self.file.read(int(entry.findtext("data/length")))
            if entry.find("data/encoding").get("style") == "application/x-bzip2":
                payload = bz2.decompress(payload)
            import plistlib

            self.metadata = plistlib.loads(payload)
        self.file.seek(self.start)
        magic = self.file.read(4)
        block_size = struct.unpack(">Q", self.file.read(8))[0]
        if magic != b"pbzx" or not 0 < block_size <= 64 * 1024 * 1024:
            raise ValueError("Unsupported PBZX stream")
        self.blocks = []
        self.positions = []
        self.size = 0
        while self.file.tell() < self.end:
            if self.end - self.file.tell() < 16:
                raise ValueError("Truncated PBZX block header")
            raw_size, packed_size = struct.unpack(">QQ", self.file.read(16))
            if not 0 < raw_size <= block_size or not 0 < packed_size <= block_size + 65536:
                raise ValueError("Invalid PBZX block sizes")
            offset = self.file.tell()
            if offset + packed_size > self.end:
                raise ValueError("Truncated PBZX block")
            self.positions.append(self.size)
            self.blocks.append((offset, packed_size, raw_size))
            self.size += raw_size
            self.file.seek(packed_size, os.SEEK_CUR)

    def close(self):
        self.file.close()

    def verify(self):
        """Verify archive bytes against the XAR checksum, not Apple's signature."""
        digest = hashlib.sha1()
        self.file.seek(self.start)
        remaining = self.length
        while remaining:
            chunk = self.file.read(min(8 * 1024 * 1024, remaining))
            if not chunk:
                raise ValueError("Truncated XIP while verifying checksum")
            digest.update(chunk)
            remaining -= len(chunk)
        if digest.hexdigest() != self.sha1:
            raise ValueError("XIP Content checksum mismatch")
        return digest.hexdigest()

    def block(self, index):
        if index in self.cache:
            self.cache.move_to_end(index)
            return self.cache[index]
        offset, packed_size, raw_size = self.blocks[index]
        self.file.seek(offset)
        packed = self.file.read(packed_size)
        if packed.startswith(b"\xfd7zXZ\x00"):
            decoder = lzma.LZMADecompressor(memlimit=256 * 1024 * 1024)
            data = decoder.decompress(packed, max_length=raw_size + 1)
            if not decoder.eof or decoder.unused_data:
                raise ValueError("Invalid PBZX XZ block")
        else:
            data = packed
        if len(data) != raw_size:
            raise ValueError("PBZX uncompressed block size mismatch")
        self.cache[index] = data
        if len(self.cache) > 3:
            self.cache.popitem(last=False)
        return data

    def read(self, offset, length):
        if offset < 0 or length < 0 or offset + length > self.size:
            raise ValueError("Read outside PBZX stream")
        chunks = []
        while length:
            index = bisect.bisect_right(self.positions, offset) - 1
            data = self.block(index)
            start = offset - self.positions[index]
            take = min(length, len(data) - start)
            chunks.append(data[start : start + take])
            offset += take
            length -= take
        return b"".join(chunks)

    def members(self):
        position = 0
        count = 0
        while position < self.size:
            header = self.read(position, 76)
            if header[:6] != b"070707":
                raise ValueError(f"Unsupported CPIO header at {position}")
            dev, inode, mode, uid, gid, links, rdev = (
                int(header[x : x + 6], 8) for x in range(6, 48, 6)
            )
            name_size = int(header[59:65], 8)
            size = int(header[65:76], 8)
            if not 0 < name_size <= 65536:
                raise ValueError("Invalid CPIO name size")
            name = self.read(position + 76, name_size)
            if not name.endswith(b"\0"):
                raise ValueError("Unterminated CPIO filename")
            path = name[:-1].decode("utf-8", errors="surrogateescape")
            if path == "TRAILER!!!":
                return
            path = str(PurePosixPath(path))
            if path.startswith("/") or ".." in PurePosixPath(path).parts:
                raise ValueError(f"Unsafe archive path: {path!r}")
            offset = position + 76 + name_size
            if offset + size > self.size:
                raise ValueError("Truncated CPIO file")
            yield Member(path, mode, dev, inode, links, offset, size)
            position = offset + size
            count += 1
            if count % 10000 == 0:
                print(f"Indexed {count:,} entries", file=sys.stderr, flush=True)
        raise ValueError("CPIO stream has no trailer")

    def index(self, cache_path: Path):
        source = self.path.stat()
        identity = [str(self.path), source.st_size, source.st_mtime_ns, self.sha1]
        if cache_path.is_file():
            saved = json.loads(cache_path.read_text())
            if saved.get("source") == identity:
                return [Member(**entry) for entry in saved["members"]]
        self.verify()
        entries = list(self.members())
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = cache_path.with_suffix(".tmp")
        temporary.write_text(json.dumps({"source": identity, "members": [asdict(x) for x in entries]}))
        temporary.replace(cache_path)
        return entries

    def extract(self, entries, destination: Path, predicate):
        destination.mkdir(parents=True, exist_ok=True)
        destination = destination.resolve()
        sources = {
            (entry.dev, entry.inode): entry
            for entry in entries
            if stat.S_ISREG(entry.mode) and entry.links > 1 and entry.size
        }
        selected = [entry for entry in entries if predicate(entry.path)]
        bytes_written = 0
        for entry in selected:
            target = destination / entry.path
            # Never traverse an archive-created or existing symlink while writing.
            parent = target.parent
            while parent != destination:
                if parent.is_symlink():
                    raise ValueError(f"Symlink in extraction path: {parent}")
                parent = parent.parent
            target.parent.mkdir(parents=True, exist_ok=True)
            if stat.S_ISDIR(entry.mode):
                if target.is_symlink():
                    raise ValueError(f"Directory path is a symlink: {target}")
                target.mkdir(exist_ok=True)
            elif stat.S_ISLNK(entry.mode):
                link = os.fsdecode(self.read(entry.offset, entry.size))
                if target.is_symlink():
                    if os.readlink(target) == link:
                        continue
                    target.unlink()
                elif target.exists():
                    raise ValueError(f"Refusing to replace existing file with symlink: {target}")
                target.symlink_to(link)
            elif stat.S_ISREG(entry.mode):
                if target.is_symlink():
                    raise ValueError(f"File path is a symlink: {target}")
                source = entry
                if entry.links > 1 and not entry.size:
                    source = sources.get((entry.dev, entry.inode), entry)
                with target.open("wb") as output:
                    offset, remaining = source.offset, source.size
                    while remaining:
                        take = min(remaining, 1024 * 1024)
                        output.write(self.read(offset, take))
                        offset += take
                        remaining -= take
                target.chmod(entry.mode & 0o777)
                bytes_written += source.size
        return {"entries": len(selected), "bytes_written": bytes_written}


def simulator_component(path):
    parts = PurePosixPath(path).parts
    if any(part.endswith(".simruntime") for part in parts):
        return True
    frameworks = {
        "CoreSimulator.framework", "SimulatorKit.framework",
        "SimulatorRemoteClient.framework", "DVTFoundation.framework",
        "DVTDeviceFoundation.framework", "DVTSimulatorFoundation.framework",
        "DVTiPhoneSimulatorRemoteClient.framework", "DTDeviceKitBase.framework",
    }
    if any(part in frameworks or part in {"Simulator.app", "DeviceHub.app"} for part in parts):
        return True
    if path.endswith("/simctl") or path == "Xcode.app/Contents/version.plist":
        return True
    if path.endswith("/Packages/XcodeSystemResources.pkg"):
        return True
    return "CoreSimulator" in parts and "SDKs" not in parts
