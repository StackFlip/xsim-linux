"""Offline build and output-parser tests for tools/probe_sim_networking_l1.py."""
from __future__ import annotations

from pathlib import Path
import struct
import tempfile
import unittest

from tools import probe_sim_networking_l1 as l1p


def _read_macho_build_platforms(path: Path) -> list[int]:
    data = path.read_bytes()
    magic, _cputype, _cpusubtype, _filetype, ncmds, _sizeofcmds, _flags, _res = struct.unpack_from(
        "<IIIIIIII", data, 0
    )
    assert magic == 0xFEEDFACF, f"Unexpected Mach-O magic {magic:#x}"
    off = 32
    platforms: list[int] = []
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from("<II", data, off)
        if cmd == 0x32:  # LC_BUILD_VERSION
            platform = struct.unpack_from("<I", data, off + 8)[0]
            platforms.append(platform)
        off += cmdsize
    return platforms


class SimNetworkingL1ProbeTests(unittest.TestCase):
    def test_build_produces_ios_simulator_platform7_macho(self):
        with tempfile.TemporaryDirectory() as tmp:
            info = l1p.build_probe(Path(tmp))
            exe = Path(info["executable"])
            self.assertTrue(exe.is_file())
            self.assertEqual(info["platform"], 7)
            platforms = _read_macho_build_platforms(exe)
            self.assertIn(7, platforms)

    def test_parse_probe_output_pass_and_fail_cases(self):
        sample_ok = "\n".join(
            [
                "CHECK getifaddrs PASS lo=127.0.0.1 eth0=172.17.0.2",
                "CHECK ioctl PASS eth0_flags=0x8843 eth0_mtu=1500 eth0_ftype=2 lo_ftype=1",
                "CHECK pf_route PASS r0=0 r1=0 default_if=2(want=2) lo_if=1(want=1)",
                "CHECK sockopt PASS bound_if=2 tc=700 cto=3",
                "CHECK connectx PASS lo_port=12345 drc=0 out_rc=0 out_err=0 out_drc=0",
                "CHECK nw_path PASS status=1 types=[other:0,wifi:0,cell:0,wired:1,loopback:0]",
                "CHECK sc_reachability INFO target=0x6000 ok=0 flags=0x0",
            ]
        )
        parsed = l1p.parse_probe_output(sample_ok)
        self.assertTrue(parsed["all_required_passed"])
        self.assertTrue(parsed["nw_path_satisfied"])
        self.assertEqual(parsed["failed_checks"], [])
        self.assertEqual(parsed["missing_required_checks"], [])

        sample_unsat = sample_ok.replace(
            "CHECK nw_path PASS status=1",
            "CHECK nw_path FAIL status=2",
        )
        parsed_bad = l1p.parse_probe_output(sample_unsat)
        self.assertFalse(parsed_bad["all_required_passed"])
        self.assertFalse(parsed_bad["nw_path_satisfied"])
        self.assertEqual(parsed_bad["failed_checks"], ["nw_path"])

    def test_container_runner_script_compiles_cleanly(self):
        compile(l1p._CONTAINER_RUNNER_SCRIPT, "<container_runner>", "exec")
        self.assertIn("+sys_admin", l1p._CAP_BOUNDING_SET)
        self.assertIn("+net_raw", l1p._CAP_BOUNDING_SET)
        self.assertIn("PR_SET_CHILD_SUBREAPER", l1p._CONTAINER_RUNNER_SCRIPT)
