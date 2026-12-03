"""Offline build and Mach-O verification tests for Metal Step 2 artifacts."""

import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.build_metal_sim_step2 import DEFAULT_SYSROOT, sha256
from xsim.macho import MachO


def load_build_versions(image: MachO) -> list[tuple[int, int, int]]:
    versions = []
    for kind, at, size in image.commands:
        if kind == 0x32 and size >= 24:  # LC_BUILD_VERSION
            platform, minos, sdk, _ = struct.unpack_from("<4I", image.data, at + 8)
            versions.append((platform, minos, sdk))
    return versions


def load_dylibs(image: MachO) -> list[str]:
    dylibs = []
    for kind, at, size in image.commands:
        if kind == 0x0C and size >= 24:  # LC_LOAD_DYLIB
            name_offset = struct.unpack_from("<I", image.data, at + 8)[0]
            raw = image.data[at + name_offset:at + size]
            dylibs.append(raw.split(b"\0", 1)[0].decode("utf-8"))
    return dylibs


def load_sections(image: MachO) -> list[tuple[str, str]]:
    sections = []
    for kind, at, size in image.commands:
        if kind == 0x19 and size >= 72:  # LC_SEGMENT_64
            nsects = struct.unpack_from("<I", image.data, at + 64)[0]
            for idx in range(nsects):
                sec_at = at + 72 + idx * 80
                sectname = image.data[sec_at:sec_at + 16].split(b"\0", 1)[0].decode("ascii")
                segname = image.data[sec_at + 16:sec_at + 32].split(b"\0", 1)[0].decode("ascii")
                sections.append((segname, sectname))
    return sections


class MetalSimStep2BuildTests(unittest.TestCase):
    def test_offline_build_produces_valid_x86_64_macho_artifacts(self):
        if not (DEFAULT_SYSROOT / "usr/lib/libSystem.B.dylib").exists():
            self.skipTest(f"macOS display sysroot unavailable at {DEFAULT_SYSROOT}")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "metal-step2"
            res = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "tools/build_metal_sim_step2.py"),
                    "--output",
                    str(out),
                    "--runtime",
                    str(Path(tmp) / "absent-runtime"),
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            summary = json.loads(res.stdout)
            self.assertTrue(summary["built"])
            self.assertFalse(summary["installed"])

            manifest_path = out / "manifest.json"
            self.assertTrue(manifest_path.is_file())
            manifest = json.loads(manifest_path.read_text())

            server_path = out / "metal-sim-server"
            probe_path = out / "metal-sim-probe-sim"
            bridge_path = out / "XsimMetalHostSim.dylib"
            self.assertTrue(server_path.is_file())
            self.assertTrue(probe_path.is_file())
            self.assertTrue(bridge_path.is_file())
            self.assertEqual(
                sha256(server_path), manifest["artifacts"]["metal-sim-server"]["sha256"]
            )
            self.assertEqual(
                sha256(probe_path), manifest["artifacts"]["metal-sim-probe-sim"]["sha256"]
            )
            self.assertEqual(
                sha256(bridge_path), manifest["artifacts"]["XsimMetalHostSim.dylib"]["sha256"]
            )

            server_macho = MachO.open(server_path)
            self.assertEqual(struct.unpack_from("<I", server_macho.data, 12)[0], 2)  # MH_EXECUTE
            server_vers = load_build_versions(server_macho)
            self.assertTrue(server_vers)
            self.assertEqual(server_vers[0][0], 1)  # PLATFORM_MACOS
            server_libs = load_dylibs(server_macho)
            self.assertIn("/usr/lib/libSystem.B.dylib", server_libs)
            self.assertIn("/usr/lib/system/libxpc.dylib", server_libs)

            probe_macho = MachO.open(probe_path)
            self.assertEqual(struct.unpack_from("<I", probe_macho.data, 12)[0], 2)  # MH_EXECUTE
            probe_vers = load_build_versions(probe_macho)
            self.assertTrue(probe_vers)
            self.assertEqual(probe_vers[0][0], 7)  # PLATFORM_IOSSIMULATOR
            self.assertEqual(probe_vers[0][1], (26 << 16) | (5 << 8))  # 26.5
            probe_libs = load_dylibs(probe_macho)
            self.assertIn("/usr/lib/libSystem.B.dylib", probe_libs)
            self.assertIn("/usr/lib/libobjc.A.dylib", probe_libs)
            self.assertIn(
                "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation",
                probe_libs,
            )
            self.assertIn("/System/Library/Frameworks/Metal.framework/Metal", probe_libs)

            bridge_macho = MachO.open(bridge_path)
            self.assertEqual(struct.unpack_from("<I", bridge_macho.data, 12)[0], 6)  # MH_DYLIB
            bridge_vers = load_build_versions(bridge_macho)
            self.assertTrue(bridge_vers)
            self.assertEqual(bridge_vers[0][0], 7)  # PLATFORM_IOSSIMULATOR
            self.assertEqual(bridge_vers[0][1], (26 << 16) | (5 << 8))  # 26.5
            self.assertIn(("__DATA", "__interpose"), load_sections(bridge_macho))
            self.assertIn("_xsim_metal_host_use_parent_port", bridge_macho.symbols)
            bridge_libs = load_dylibs(bridge_macho)
            self.assertIn("/usr/lib/libSystem.B.dylib", bridge_libs)
            self.assertIn("/usr/lib/system/libxpc.dylib", bridge_libs)


if __name__ == "__main__":
    unittest.main()
