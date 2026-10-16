import json
import unittest

from tools.capture_ui_spawn_requests import (LAUNCHD_TEMPLATE, XPCPROXY_TEMPLATE, XPCPROXY_PUBLIC_CALL, SpawnPairs, apple_mapping,
                                             capture_quality, label_of, launchd_sites, mapping_base, parse_records, render, xpcproxy_sites)

MAPS = """100000000-100007000 r-xp 00004000 00:8d 759624                           /ios-mount-root/root/RuntimeRoot/usr/libexec/xpcproxy_sim
7337f03c8000-7337f03e0000 r-xp 00000000 00:7d 1 /mnt/DATA/xsim-linux-cache/bootstrap-test-overlay/usr/lib/system/libxsim_kernel.dylib
7337f00d7000-7337f016a000 r-xp 00000000 00:7d 2 /usr/lib/system/libsystem_kernel.dylib
7337f0200000-7337f0210000 rw-p 00000000 00:00 0
"""


class Image:
    """Minimal stand-in for xsim.macho.MachO with one file-backed segment at 0."""

    def __init__(self, symbols, data):
        self.symbols = symbols
        self.data = data

    def file_offset(self, address):
        if 0 <= address < len(self.data):
            return address
        raise ValueError("outside")


class CaptureToolTests(unittest.TestCase):
    def test_interleaved_returns_preserve_each_thread_and_the_shared_breakpoint(self):
        pairs = SpawnPairs()
        first, second, unrelated = (10, 1, 0), (10, 2, 0), (10, 3, 0)
        pairs.begin(0, first, 42, 100, "first")
        self.assertIsNone(pairs.finish(unrelated, 42, 100))
        self.assertTrue(pairs.waiting_at(42))
        self.assertIsNone(pairs.finish(first, 42, 80))
        self.assertTrue(pairs.waiting_at(42))
        pairs.begin(1, second, 42, 200, "second")
        self.assertEqual(pairs.finish(second, 42, 200)["sequence"], 1)
        self.assertTrue(pairs.waiting_at(42))
        self.assertIsNone(pairs.finish(first, 43, 100))
        with self.assertRaisesRegex(RuntimeError, "nested"):
            pairs.begin(2, first, 43, 100, "nested")
        self.assertEqual(pairs.finish(first, 42, 100)["sequence"], 0)
        self.assertFalse(pairs.waiting_at(42))
        self.assertIsNone(pairs.finish(first, 42, 100))

    def test_failed_or_empty_observers_cannot_pass_capture_quality(self):
        self.assertFalse(capture_quality({}, ["com.apple.SpringBoard"])["passed"])
        summary = {"launchd": {"exit_code": 1, "gdb_summary": None, "requests": [], "returns": []}}
        self.assertFalse(capture_quality(summary, ["com.apple.SpringBoard"])["passed"])

    def test_observer_errors_after_a_valid_pair_still_fail_capture_quality(self):
        thread = [1, 2, 0]
        launchd = {"exit_code": 0, "gdb_summary": {"stop_reason": "limit"},
                   "requests": [{"sequence": 0, "thread": thread, "registers": {"rsp": 100}}],
                   "returns": [{"kind": "adapter-return", "sequence": 0, "thread": thread,
                                "paired_same_thread": True, "result": 45, "registers": {"rsp": 108}}]}
        summary = {"launchd": launchd}
        self.assertTrue(capture_quality(summary, [])["passed"])
        for reason in ("continue-error: connection closed", "signal", "unexpected-stop", "observer-error", "interrupted"):
            with self.subTest(reason=reason):
                launchd["gdb_summary"]["stop_reason"] = reason
                self.assertFalse(capture_quality(summary, [])["passed"])
        launchd["exit_code"] = 124
        self.assertTrue(capture_quality(summary, [])["passed"])

    def test_label_comes_only_from_original_xpcproxy_command(self):
        self.assertEqual(label_of("xpcproxy_sim com.apple.SpringBoard      "), "com.apple.SpringBoard")
        self.assertIsNone(label_of("darlingserver /prefix 0 0 4 1"))
        self.assertIsNone(label_of("xpcproxy_sim"))

    def test_mapping_base_subtracts_the_file_offset_of_the_executable_segment(self):
        base, path = mapping_base(MAPS, "/usr/lib/system/libxsim_kernel.dylib")
        self.assertEqual(base, 0x7337F03C8000)
        self.assertTrue(path.endswith("bootstrap-test-overlay/usr/lib/system/libxsim_kernel.dylib"))
        self.assertEqual(mapping_base(MAPS, "/missing.dylib"), (None, None))
        self.assertTrue(apple_mapping(MAPS, "/usr/libexec/xpcproxy_sim").startswith("/ios-mount-root/"))

    def test_sites_use_absolute_original_addresses_and_slid_adapter_symbols(self):
        adapter = Image({"_xsim_sys_posix_spawn": 0x30D0}, bytes(range(256)) * 64)
        kernel = Image({"_sys_posix_spawn": 0x100}, bytes(range(256)) * 64)
        apple = Image({}, bytes(0x100003000))
        sites, path = xpcproxy_sites(MAPS, apple, adapter, kernel)
        by_kind = {site["kind"]: site for site in sites}
        self.assertEqual(by_kind["public-call"]["address"], XPCPROXY_PUBLIC_CALL)
        self.assertEqual(by_kind["adapter-entry"]["address"], 0x7337F03C8000 + 0x30D0)
        self.assertEqual(by_kind["adapter-entry"]["expected_bytes"], adapter.data[0x30D0:0x30E0].hex())
        self.assertEqual(by_kind["legacy-backend-entry"]["address"], 0x7337F00D7000 + 0x100)
        launchd, _ = launchd_sites(MAPS, adapter, kernel)
        self.assertEqual([site["kind"] for site in launchd], ["adapter-entry", "legacy-backend-entry"])
        self.assertEqual(xpcproxy_sites("", apple, adapter, kernel), (None, None))

    def test_rendered_scripts_embed_identity_sites_and_detach(self):
        live = {"pid": 7, "starttime": "1", "apple_path": "/a", "apple_sha256": "0" * 64, "providers": {}}
        sites = [{"kind": "adapter-entry", "address": 1, "expected_bytes": "00"}]
        script = render(XPCPROXY_TEMPLATE, live, sites)
        self.assertIn(repr(live), script)
        self.assertIn("handle SIGINT stop print nopass", script)
        self.assertTrue(script.rstrip().endswith("detach"))
        self.assertNotIn("LIVE_DATA", script)
        limit = {"seconds": 5, "max_requests": 3, "labels": ["com.apple.runningboardd"]}
        launchd = render(LAUNCHD_TEMPLATE, live, sites, limit)
        self.assertIn(repr(limit), launchd)
        self.assertNotIn("LIMIT_DATA", launchd)
        self.assertIn("pairs.finish(tid,r['rip'],r['rsp'])", launchd)

    def test_parse_records_separates_identity_sites_records_and_summary(self):
        stdout = "\n".join(["noise", "XSIM_UI_IDENTITY " + json.dumps({"pid": 1}), "XSIM_UI_SITES " + json.dumps([1]),
                            "XSIM_LAUNCHD_SPAWN " + json.dumps({"kind": "adapter-entry", "sequence": 0}),
                            "XSIM_LAUNCHD_SPAWN " + json.dumps({"kind": "adapter-return", "sequence": 0, "result": 45}),
                            "XSIM_UI_SPAWN " + json.dumps({"kind": "public-return", "result": 22}),
                            "XSIM_LAUNCHD_SUMMARY " + json.dumps({"requests": 1})])
        parsed = parse_records(stdout)
        self.assertEqual(parsed["identity"], {"pid": 1})
        self.assertEqual([r["kind"] for r in parsed["records"]], ["adapter-entry", "adapter-return", "public-return"])
        self.assertEqual(parsed["summary"], {"requests": 1})


if __name__ == "__main__":
    unittest.main()
