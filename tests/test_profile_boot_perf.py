"""Offline unit tests for tools/profile_boot_perf.py."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest import mock

from tools import profile_boot_perf as pbp


def _pack_sample(ip: int, pid: int, tid: int, chain: list[int]) -> bytes:
    body = struct.pack("<QIIQ", ip, pid, tid, len(chain))
    for addr in chain:
        body += struct.pack("<Q", addr)
    return struct.pack("<IHH", pbp.PERF_RECORD_SAMPLE, 2, 8 + len(body)) + body


def _pack_non_sample(rec_type: int, payload_len: int = 8) -> bytes:
    return struct.pack("<IHH", rec_type, 0, 8 + payload_len) + (b"\x00" * payload_len)


class ProfileBootPerfTests(unittest.TestCase):
    def test_parse_perf_ring_records_handles_wrap_and_context_markers(self) -> None:
        ring = bytearray(256)
        rec1 = _pack_non_sample(4, 16)  # COMM record (24 bytes), should be skipped
        rec2 = _pack_sample(
            0x7FF800001234,
            100,
            101,
            [0xFFFFFFFFFFFFFF00, 0x7FF800001234, 0x7FF800005678],
        )  # 8 + 24 + 24 = 56 bytes
        rec3 = _pack_sample(
            0xFFFFFFFF81000100,
            100,
            101,
            [0xFFFFFFFFFFFFFF80, 0xFFFFFFFF81000100, 0x555555551040],
        )  # 56 bytes -> total = 136 bytes, wraps around 256!

        stream = rec1 + rec2 + rec3
        start_tail = 200
        for i, b in enumerate(stream):
            ring[(start_tail + i) % 256] = b

        samples, new_tail = pbp.parse_perf_ring_records(
            bytes(ring), start_tail + len(stream), start_tail
        )
        self.assertEqual(new_tail, start_tail + len(stream))
        self.assertEqual(
            samples,
            [
                (0x7FF800001234, 100, 101, [0x7FF800001234, 0x7FF800005678]),
                (0xFFFFFFFF81000100, 100, 101, [0xFFFFFFFF81000100, 0x555555551040]),
            ],
        )

    def test_resolve_ip_in_maps_kernel_and_elf_symbols(self) -> None:
        maps_txt = (
            "555555550000-555555560000 r--p 00000000 08:01 123 /tmp/app\n"
            "555555560000-555555580000 r-xp 00010000 08:01 123 /tmp/app\n"
            "7fff00000000-7fff00010000 rw-p 00000000 00:00 0 \n"
        )
        maps = pbp.parse_proc_maps(maps_txt)
        self.assertEqual(
            pbp.resolve_ip_in_maps(0x555555561234, maps),
            ("/tmp/app", 0x11234, 0x11234),
        )
        self.assertEqual(
            pbp.resolve_ip_in_maps(0x7FFF00000ABC, maps),
            ("[anon]", 0, 0xABC),
        )
        self.assertIsNone(pbp.resolve_ip_in_maps(0x1234, maps))

        k_addrs = [0xFFFFFFFF81001000, 0xFFFFFFFF81002000]
        k_names = ["do_syscall_64", "entry_SYSCALL_64"]
        self.assertEqual(
            pbp.resolve_kernel_symbol(0xFFFFFFFF81001234, k_addrs, k_names),
            "do_syscall_64+0x234",
        )

        nm_txt = (
            "                 U malloc@GLIBC_2.2.5\n"
            "0000000000011000 T alpha_fn\n"
            "0000000000012000 t beta_fn\n"
            "0000000000020000 D global_data\n"
        )
        e_addrs, e_names = pbp.parse_nm_symbols(nm_txt)
        self.assertEqual(e_addrs, [0x11000, 0x12000])
        self.assertEqual(
            pbp.resolve_symbol_from_table(0x12150, e_addrs, e_names),
            "beta_fn+0x150",
        )

    def test_report_formats_real_elf_and_synthetic_collect_json(self) -> None:
        cc = shutil.which("cc")
        if not cc:
            self.skipTest("No C compiler available")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "sample_pie.c"
            elf = root / "sample_pie"
            src.write_text("int hot_work(int x) { return x * 3; }\nint main(void) { return hot_work(2); }\n")
            subprocess.run([cc, "-O2", "-fPIE", "-pie", str(src), "-o", str(elf)], check=True)
            nm_out = subprocess.check_output(["nm", "-nC", str(elf)], text=True)
            addrs, names = pbp.parse_nm_symbols(nm_out)
            hot_off = next(a for a, n in zip(addrs, names) if n == "hot_work")

            base = 0x555555550000
            data = {
                "labels": ["sample_pie"],
                "duration_seconds": 1.0,
                "freq_hz": 199,
                "event_kinds": {"hw_cycles": 1},
                "total_samples": {"sample_pie": 10},
                "kernel_symbols": {"0xffffffff81001010": "do_syscall_64+0x10"},
                "self_ip_counts": {
                    "sample_pie": {
                        f"0x{base + hot_off + 4:x}": 7,
                        "0xffffffff81001010": 3,
                    }
                },
                "incl_ip_counts": {
                    "sample_pie": {
                        f"0x{base + hot_off + 4:x}": 10,
                        "0xffffffff81001010": 3,
                    }
                },
                "maps": {
                    "sample_pie": [
                        [base, base + 0x20000, 0, str(elf)],
                    ]
                },
            }
            report_txt = pbp.format_perf_report(
                data, dyld_cache=root / "missing-cache", runtime_root=root / "missing-rt"
            )
            self.assertIn("[sample_pie] total_samples=10 user=7 (70.0%) kernel=3 (30.0%)", report_txt)
            self.assertIn("sample_pie:hot_work", report_txt)
            self.assertIn("[kernel] do_syscall_64", report_txt)


if __name__ == "__main__":
    unittest.main()
