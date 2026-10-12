import struct
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.inventory_runtime_abi import inspect
from tools.summarize_runtime_providers import x86_uuid


def stripped_chained_image():
    """One ordinary nlist import plus a stripped Swift-style chained import."""
    dependency = b"/usr/lib/libexample.dylib\0"
    command_size = (24 + len(dependency) + 7) & ~7
    dylib = struct.pack("<6I", 0xC, command_size, 24, 0, 0, 0)
    dylib += dependency + bytes(command_size - 24 - len(dependency))
    commands_size = command_size + 24 + 16
    symbol_offset = 32 + commands_size
    names = b"\0_ordinary\0"
    strings_offset = symbol_offset + 16
    fixups_offset = strings_offset + len(names)
    chained_names = b"_ordinary\0_$sStrippedSwift\0"
    fixups = struct.pack("<7I", 0, 0, 28, 36, 2, 1, 0)
    fixups += struct.pack("<2I", 1, 1 | (10 << 9)) + chained_names
    header = struct.pack("<8I", 0xFEEDFACF, 0x01000007, 3, 6, 3, commands_size, 0, 0)
    symtab = struct.pack("<6I", 2, 24, symbol_offset, 1, strings_offset, len(names))
    chain_command = struct.pack("<4I", 0x80000034, 16, fixups_offset, len(fixups))
    symbol = struct.pack("<IBBHQ", 1, 1, 0, 0x100, 0)
    return header + dylib + symtab + chain_command + symbol + names + fixups


CHAINED = """dyld chained import[0]
  lib_ordinal = 1 (libexample)
  weak_import = 0
  name_offset = 0 (_ordinary)
dyld chained import[1]
  lib_ordinal = 1 (libexample)
  weak_import = 0
  name_offset = 10 (_$sStrippedSwift)
"""


class RuntimeABIInventoryTests(unittest.TestCase):
    def inspect_fixture(self, chained):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.dylib"
            path.write_bytes(stripped_chained_image())
            outputs = ["", "                 (undefined) external _ordinary\n", chained]
            with patch("tools.inventory_runtime_abi.subprocess.run", side_effect=[
                    SimpleNamespace(stdout=output) for output in outputs]):
                return inspect(path, "objdump", "nm", Path(directory) / "raw")

    def test_stripped_nlist_keeps_verified_chained_binding(self):
        result = self.inspect_fixture(CHAINED)
        self.assertEqual([entry["symbol"] for entry in result["binding_imports"]],
                         ["_ordinary", "_$sStrippedSwift"])
        self.assertEqual(result["chained_imports_without_nlist_entry"],
                         [{"symbol": "_$sStrippedSwift", "ordinal": 1, "weak": False}])
        self.assertTrue(result["symbol_metadata_verified"])

    def test_disagreement_with_independent_chained_decoder_fails(self):
        with self.assertRaisesRegex(ValueError, "disagree with LLVM objdump"):
            self.inspect_fixture(CHAINED.replace("weak_import = 0", "weak_import = 1", 1))

    def test_uuid_identity_reads_the_intel_slice_of_a_universal_image(self):
        identifier = bytes.fromhex("123456789abcdef0123456789abcdef0")
        thin = struct.pack("<8I", 0xFEEDFACF, 0x01000007, 3, 6, 1, 24, 0, 0)
        thin += struct.pack("<2I", 0x1B, 24) + identifier
        fat = struct.pack(">2I5I", 0xCAFEBABE, 1, 0x01000007, 3, 64, len(thin), 3)
        fat += bytes(64 - len(fat)) + thin
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "universal"
            path.write_bytes(fat)
            self.assertEqual(x86_uuid(path), ["12345678-9ABC-DEF0-1234-56789ABCDEF0"])

    def test_uuid_identity_rejects_truncated_load_commands(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "truncated"
            path.write_bytes(struct.pack("<8I", 0xFEEDFACF, 0x01000007, 3, 6, 1, 24, 0, 0))
            with self.assertRaisesRegex(ValueError, "truncated load commands"):
                x86_uuid(path)


if __name__ == "__main__":
    unittest.main()
