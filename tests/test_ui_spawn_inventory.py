import json
from pathlib import Path
import plistlib
import tempfile
import unittest

from tools.ui_spawn_inventory import build, decode_flags, measured_from_capture, static_expectation


def job(label, spawn_type, **extra):
    return {"Label": label, "ProgramArguments": ["/overlay/usr/libexec/" + label], "POSIXSpawnType": spawn_type, **extra}


class InventoryTests(unittest.TestCase):
    def test_flags_decode_to_cited_xnu_names(self):
        self.assertEqual(decode_flags(0x4240), ["POSIX_SPAWN_SETEXEC", "_POSIX_SPAWN_NANO_ALLOCATOR", "POSIX_SPAWN_CLOEXEC_DEFAULT"])
        self.assertEqual(decode_flags(0x10000), ["unknown:0x10000"])

    def test_static_expectation_maps_spawn_type_and_running_board_assertion(self):
        adaptive = static_expectation(job("com.apple.runningboardd", "Adaptive", RunAtLoad=True, KeepAlive=True, ThrottleInterval=1))
        self.assertEqual(adaptive["expected_apptype"]["value"], "0x600")
        self.assertEqual(adaptive["expected_darwin_role"]["value"], 0)
        self.assertTrue(any("0x600" in item for item in adaptive["kernel_must_honor"]))
        self.assertTrue(adaptive["run_at_load"])
        ui = static_expectation(job("com.apple.SpringBoard", "App", UserName="mobile", _ForceHardMemoryLimit={},
                                    _AdditionalProperties={"RunningBoard": {"UnderlyingAssertion": "UnderlyingDarwinRoleUI"}}))
        self.assertEqual(ui["expected_apptype"]["name"], "POSIX_SPAWN_PROC_TYPE_APP_DEFAULT")
        self.assertEqual(ui["expected_darwin_role"], {"value": 2, "name": "PRIO_DARWIN_ROLE_UI", "task_role": "TASK_DEFAULT_APPLICATION",
                                                      "citation": "bsd/sys/resource_private.h:148",
                                                      "mapping": ui["expected_darwin_role"]["mapping"]})
        self.assertIn("UserName=mobile", ui["account_note"])
        self.assertIn("_ForceHardMemoryLimit", ui["expected_jetsam"]["basis"])
        self.assertTrue(any("darwin_role 2" in item for item in ui["kernel_must_honor"]))
        self.assertEqual(ui["expected_port_actions"][0]["which"], 4)
        self.assertEqual([action["fd"] for action in ui["expected_file_actions"]], [0, 1, 2])
        interactive = static_expectation(job("com.apple.notifyd", "Interactive", LimitLoadToSessionType="System"))
        self.assertEqual(interactive["expected_apptype"]["value"], "0x400")
        self.assertEqual(interactive["limit_load_to_session_type"], "System")

    def test_measured_requests_pair_trampoline_returns_and_xpcproxy_public_return(self):
        summary = {"launchd": {"requests": [
                        {"sequence": 0, "path": "/o/usr/libexec/xpcproxy_sim", "argv": ["xpcproxy_sim", "com.apple.runningboardd"],
                         "attributes": {"flags": 0x4004, "apptype": 0x600, "darwin_role": 0}, "file_actions_bytes": "00" * 8},
                        {"sequence": 1, "path": "/o/usr/libexec/xpcproxy_sim", "argv": ["xpcproxy_sim", "com.apple.backboardd"],
                         "attributes": {"flags": 0x4004, "apptype": 0x400, "darwin_role": 0}}],
                               "returns": [{"sequence": 0, "result": 45, "paired_same_thread": True}]},
                   "xpcproxy": {"com.apple.backboardd": {"identity": {"pid": 9, "starttime": "3"}, "exit_code": 0, "records": [
                       {"kind": "public-call", "path": "/o/usr/libexec/backboardd", "attributes": {"flags": 0x4240, "apptype": 0, "darwin_role": 0},
                        "ports": {"count": 1}},
                       {"kind": "adapter-entry", "description": {"attr_size": 184}, "file_actions_bytes": "00" * 3128},
                       {"kind": "public-return", "result": 22, "paired_same_thread": True}]}}}
        running = measured_from_capture(summary, "com.apple.runningboardd")
        self.assertEqual(running["launchd_trampoline"][0]["result"], 45)
        self.assertEqual(running["launchd_trampoline"][0]["attributes"]["apptype_hex"], "0x600")
        self.assertEqual(running["launchd_trampoline"][0]["file_actions_bytes_length"], 8)
        self.assertIsNone(running["xpcproxy_setexec"])
        backboard = measured_from_capture(summary, "com.apple.backboardd")
        self.assertIsNone(backboard["launchd_trampoline"][0]["result"])
        self.assertEqual(backboard["xpcproxy_setexec"]["public_return"], 22)
        self.assertEqual(backboard["xpcproxy_setexec"]["attributes"]["flags_names"], decode_flags(0x4240))
        self.assertEqual(backboard["xpcproxy_setexec"]["adapter_file_actions_bytes_length"], 3128)

    def test_build_reads_staged_jobs_and_records_original_plist_hashes(self):
        with tempfile.TemporaryDirectory() as directory:
            configuration = Path(directory)
            (configuration / "jobs").mkdir()
            (configuration / "jobs/com.apple.runningboardd.plist").write_bytes(plistlib.dumps(job("com.apple.runningboardd", "Adaptive")))
            (configuration / "manifest.json").write_text(json.dumps({"source_files": [
                {"runtime_path": "sbin/launchd_sim", "sha256": "a" * 64},
                {"runtime_path": "System/Library/LaunchDaemons/com.apple.runningboardd.plist", "sha256": "b" * 64, "label": "com.apple.runningboardd"}]}))
            inventory = build(configuration, {"launchd": {"requests": [], "returns": []}, "xpcproxy": {}, "stop_reason": "deadline"})
            self.assertEqual(inventory["original_job_plists_sha256"], {"com.apple.runningboardd": "b" * 64})
            self.assertIn("com.apple.runningboardd", inventory["jobs"])
            self.assertEqual(inventory["jobs"]["com.apple.runningboardd"]["measured"]["launchd_trampoline"], [])
            self.assertFalse(inventory["runtime_apple_files_modified"])
            self.assertEqual(inventory["capture"]["stop_reason"], "deadline")


if __name__ == "__main__":
    unittest.main()
