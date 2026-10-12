"""Bounds-checked Mach-O slices and the symbols needed for native loader adapters."""

from dataclasses import dataclass
from pathlib import Path
import struct


@dataclass(frozen=True)
class Segment:
    name: str
    address: int
    size: int
    file_offset: int
    file_size: int


class MachO:
    def __init__(self, data: bytes, cpu=0x01000007):
        if data[:4] == b"\xca\xfe\xba\xbe":
            if len(data) < 8:
                raise ValueError("truncated fat header")
            count = struct.unpack_from(">I", data, 4)[0]
            if count > (len(data)-8)//20:
                raise ValueError("truncated architecture table")
            for i in range(count):
                arch, _, offset, size, _ = struct.unpack_from(">5I", data, 8+20*i)
                if arch == cpu:
                    if offset > len(data) or size > len(data)-offset:
                        raise ValueError("architecture outside file")
                    data = data[offset:offset+size]
                    break
            else:
                raise ValueError("requested architecture missing")
        if len(data) < 32 or data[:4] != b"\xcf\xfa\xed\xfe":
            raise ValueError("expected a little-endian 64-bit Mach-O")
        if struct.unpack_from("<I", data, 4)[0] != cpu:
            raise ValueError("unexpected architecture")
        self.data = data
        self.command_count, self.command_size = struct.unpack_from("<II", data, 16)
        end = 32+self.command_size
        if end > len(data):
            raise ValueError("load commands outside file")
        self.commands = []
        self.segments = []
        self.symbols = {}
        cursor = 32
        for _ in range(self.command_count):
            if end-cursor < 8:
                raise ValueError("truncated load command")
            kind, size = struct.unpack_from("<II", data, cursor)
            if size < 8 or size > end-cursor:
                raise ValueError("invalid load command size")
            self.commands.append((kind, cursor, size))
            if kind == 0x19:
                if size < 72:
                    raise ValueError("truncated segment")
                name = data[cursor+8:cursor+24].split(b"\0", 1)[0].decode("ascii")
                address, span, offset, length = struct.unpack_from("<4Q", data, cursor+24)
                if offset > len(data) or length > len(data)-offset or length > span:
                    raise ValueError("segment outside file or virtual memory")
                self.segments.append(Segment(name, address, span, offset, length))
            elif kind == 2:
                if size < 24:
                    raise ValueError("truncated symbol table command")
                table, count, strings, string_size = struct.unpack_from("<4I", data, cursor+8)
                if table > len(data) or count > (len(data)-table)//16 or \
                        strings > len(data) or string_size > len(data)-strings:
                    raise ValueError("symbol table outside file")
                names = data[strings:strings+string_size]
                for i in range(count):
                    index, kind, _, _, value = struct.unpack_from("<IBBHQ", data, table+16*i)
                    if index >= len(names):
                        raise ValueError("symbol name outside string table")
                    terminator = names.find(b"\0", index)
                    if terminator < 0:
                        raise ValueError("unterminated symbol name")
                    if kind & 0xE == 0xE and not kind & 0xE0:
                        self.symbols[names[index:terminator].decode("utf-8")] = value
            cursor += size
        if cursor != end:
            raise ValueError("load command count does not match size")

    @classmethod
    def open(cls, path):
        return cls(Path(path).read_bytes())

    def file_offset(self, address):
        for segment in self.segments:
            offset = address-segment.address
            if 0 <= offset < segment.file_size:
                return segment.file_offset+offset
        raise ValueError("address is not backed by file data")
