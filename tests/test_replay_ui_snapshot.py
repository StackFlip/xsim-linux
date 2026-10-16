import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from tools.prepare_simulator_bootstrap import prepare
from tools.replay_ui_snapshot import (CACHE, INSTALLED, JOBS, PROGRAMS, children_summary, collect, derive_names, expected_installed_hashes,
                                      install_commands, jobs_equivalent, parse_launchd_log, plan, provider_hashes, required_payloads,
                                      reusable_names, version_token)

LOG = """2026-10-15 09:04:01.772755 <Notice>: hello, launchd UUID: 06B57277-DBF0-307F-8748-72D019EE8314
2026-10-15 09:04:02.000000 (user/0/com.apple.SpringBoard [10]) <Notice>: xpcproxy_sim spawned with pid 10
2026-10-15 09:22:11.772755 <Notice>: hello, launchd UUID: 06B57277-DBF0-307F-8748-72D019EE8314
2026-10-15 09:22:11.719205 (com.apple.backboardd) <Error>: Unknown key for plist importer (key: HighPriorityIO type: bool)
2026-10-15 09:22:11.747121 (user/0/com.apple.SpringBoard) <Warning>: (lint): Service specifies LimitLoadFromHardware which does not make sense for this launchd instance
2026-10-15 09:22:11.790776 (user/0/com.apple.SpringBoard [2795]) <Notice>: xpcproxy_sim spawned with pid 2795
2026-10-15 09:22:11.797790 (user/0/com.apple.runningboardd) <Notice>: trampoline spawn failed: 45: Operation not supported
2026-10-15 09:22:11.800582 (user/0/com.apple.runningboardd) <Error>: Could not spawn process /o//usr/libexec/xpcproxy_sim: 45: Operation not supported
2026-10-15 09:22:11.833043 (user/0/com.apple.backboardd [2804]) <Notice>: xpcproxy_sim spawned with pid 2804
2026-10-15 09:22:11.842048 (system) <Error>: Failed to bootstrap path: path = /o/jobs/com.apple.backboardd.plist, error = 134: Service cannot load in requested session
2026-10-15 09:22:11.846594 (user/0/com.apple.backboardd [2804]) <Notice>: Successfully spawned backboardd[2804] because speculative
2026-10-15 09:22:11.846547 (user/0/com.apple.backboardd [2804]) <Notice>: service state: running
2026-10-15 09:22:34.990595 (user/0/com.apple.SpringBoard [2795]) <Error>: Service could not initialize: posix_spawn(/o/System/Library/CoreServices/SpringBoard.app/SpringBoard), error 0x16 - Invalid argument
2026-10-15 09:22:35.016661 (user/0/com.apple.SpringBoard [2795]) <Notice>: xpcproxy exited due to exit(78)
2026-10-15 09:22:35.016684 (user/0/com.apple.SpringBoard [2795]) <Notice>: exited due to exit(78), ran for 0ms
2026-10-15 09:22:35.075820 (user/0/com.apple.backboardd [2804]) <Notice>: exited due to exit(78), ran for 0ms
"""


class ReplayNamingTests(unittest.TestCase):
    def test_version_token_requires_a_delimited_version(self):
        self.assertEqual(version_token("native-memory-entry-errors-provider-v24b-provisional"), "v24b")
        self.assertEqual(version_token("native-ui-provider-v31"), "v31")
        with self.assertRaisesRegex(ValueError, "version token"):
            version_token("native-provider-candidate")

    def test_names_advance_the_run_number_until_every_artifact_is_unused(self):
        taken = {str(CACHE / "bootstrap-ui-replay-v31-prefix"), str(CACHE / "device26-bootstrap-ui-replay-v31-r2")}
        names = derive_names("native-ui-provider-v31", exists=lambda path: str(path) in taken)
        self.assertEqual(names["run"], 3)
        self.assertEqual(names["prefix"], str(CACHE / "bootstrap-ui-replay-v31-r3-prefix"))
        self.assertEqual(names["overlay"], str(CACHE / "bootstrap-ui-replay-v31-r3-overlay"))
        self.assertEqual(names["device"], str(CACHE / "device26-bootstrap-ui-replay-v31-r3"))
        first = derive_names("native-ui-provider-v31", exists=lambda path: False)
        self.assertEqual((first["run"], first["evidence_name"]), (1, "bootstrap-ui-replay-v31"))


class ReplayInstallTests(unittest.TestCase):
    def test_current_prefix_is_reused_only_for_the_identical_provider_set(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory) / "state.json"
            manifest = {"files": {name: hashlib.sha256(name.encode()).hexdigest()
                                 for name in (*INSTALLED, "libxsim_kernel_sim.dylib", "libsystem_sim_kernel.dylib", "host-launchd")}}
            names = {"prefix": str(CACHE / "bootstrap-watchports-v24b-prefix"),
                     "overlay": str(CACHE / "bootstrap-watchports-v24b-overlay"),
                     "device": str(CACHE / "device26-bootstrap-ui-v24b"),
                     "smoke": str(CACHE / "bootstrap-watchports-v24b-truncate")}
            state.write_text(json.dumps({"providers": provider_hashes(manifest), "names": names}))
            from unittest.mock import patch
            with patch.object(Path, "exists", return_value=True):
                self.assertEqual(reusable_names(manifest, state), names)
                manifest["files"]["darlingserver"] = "0" * 64
                self.assertIsNone(reusable_names(manifest, state))
            names["prefix"] = "/tmp/another-owner-prefix"
            state.write_text(json.dumps({"providers": provider_hashes(manifest), "names": names}))
            with self.assertRaisesRegex(ValueError, "bootstrap domain"):
                reusable_names(manifest, state)

    def test_required_payloads_and_expected_hashes_cover_container_and_overlay(self):
        manifest = {"files": {name: hashlib.sha256(name.encode()).hexdigest() for name in (*INSTALLED, "libxsim_kernel_sim.dylib",
                                                                                            "libsystem_sim_kernel.dylib", "host-launchd")}}
        required_payloads(manifest)
        expected = expected_installed_hashes(manifest, "/mnt/DATA/xsim-linux-cache/bootstrap-ui-replay-v31-overlay", True)
        self.assertEqual(expected["/usr/bin/darlingserver"], manifest["files"]["darlingserver"])
        self.assertEqual(expected["/usr/libexec/darling/sbin/launchd"], manifest["files"]["host-launchd"])
        self.assertEqual(expected["/mnt/DATA/xsim-linux-cache/bootstrap-ui-replay-v31-overlay/usr/lib/system/libxsim_kernel.dylib"],
                         manifest["files"]["libxsim_kernel_sim.dylib"])
        with self.assertRaisesRegex(ValueError, "libsystem_sim_kernel.dylib"):
            required_payloads({"files": {name: "0" * 64 for name in (*INSTALLED, "libxsim_kernel_sim.dylib")}})

    def test_install_sequence_matches_the_v24b_installation(self):
        commands = install_commands("/snap", True)
        phases = [phase for phase, _ in commands]
        self.assertEqual(phases[0], "stop-container")
        self.assertEqual(phases[-3:], ["start-container", "executable-modes", "mount-readonly-runtime"])
        copies = [command for phase, command in commands if phase.startswith("install-")]
        self.assertEqual(len(copies), len(INSTALLED) + 1)
        self.assertIn(["docker", "cp", "/snap/host-launchd", "xsim-bootstrap:/usr/libexec/darling/sbin/launchd"], copies)
        self.assertIn(["docker", "cp", "/snap/darlingserver", "xsim-bootstrap:/usr/bin/darlingserver"], copies)
        self.assertEqual(len([c for _, c in install_commands("/snap", False) if c[:2] == ["docker", "cp"]]), len(INSTALLED))
        mount = dict(commands)["mount-readonly-runtime"]
        self.assertEqual(mount[-3:], ["ro,allow_other", "/runtime-image.dmg", "/ios-mount-root"])


class ReturnEvidenceTests(unittest.TestCase):
    def test_collector_rejects_wrong_worker_and_unpaired_returns_before_valid_result(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "verification.json").write_text("{}")
            thread, other = [1, 10, 0], [1, 11, 0]
            request = {"kind": "adapter-entry", "sequence": 0, "thread": thread, "registers": {"rsp": 100}, "argv": ["xpcproxy_sim", "com.apple.SpringBoard"]}
            wrong = {"kind": "adapter-return", "sequence": 0, "thread": other, "paired_same_thread": True, "result": 999, "registers": {"rsp": 108}}
            unpaired = {**wrong, "thread": thread, "paired_same_thread": False, "result": 998}
            nested = {**wrong, "thread": thread, "result": 146, "registers": {"rsp": 80}}
            call = {"kind": "public-call", "thread": thread, "registers": {"rsp": 108}}
            records = [call, {"kind": "adapter-entry", "thread": thread},
                       {**wrong, "kind": "public-return"}, {**unpaired, "kind": "public-return"},
                       {**nested, "kind": "public-return"}]
            summary = {"xpcproxy_expected_labels": ["com.apple.SpringBoard"],
                       "launchd": {"exit_code": 0, "gdb_summary": {"stop_reason": "limit"},
                                   "requests": [request], "returns": [wrong, unpaired, nested]},
                       "xpcproxy": {"com.apple.SpringBoard": {"exit_code": 0, "records": records}}}
            path = root / "capture-summary.json"
            path.write_text(json.dumps(summary))
            result = collect(root, root)
            self.assertIsNone(result["capture_launchd_requests"][0]["result"])
            self.assertIsNone(result["capture_xpcproxy_returns"]["com.apple.SpringBoard"])
            self.assertFalse(result["capture_quality"]["passed"])
            summary["launchd"]["returns"].append({**wrong, "thread": thread, "result": 45})
            records.append({**wrong, "thread": thread, "kind": "public-return", "result": 22})
            path.write_text(json.dumps(summary))
            result = collect(root, root)
            self.assertEqual(result["capture_launchd_requests"][0]["result"], 45)
            self.assertEqual(result["capture_xpcproxy_returns"]["com.apple.SpringBoard"], 22)
            self.assertTrue(result["capture_quality"]["passed"])


class ReplayParsingTests(unittest.TestCase):
    def test_launchd_log_parser_uses_the_latest_instance_and_attributes_every_spawn_result(self):
        parsed = parse_launchd_log(LOG)
        self.assertEqual(parsed["instances_in_log"], 2)
        labels = parsed["labels"]
        self.assertEqual(labels["com.apple.SpringBoard"]["xpcproxy_namespace_pids"], ["2795"])
        self.assertEqual(labels["com.apple.SpringBoard"]["setexec_errnos"], [22])
        self.assertEqual(labels["com.apple.SpringBoard"]["exit_statuses"], [78])
        self.assertEqual(labels["com.apple.SpringBoard"]["counts"]["lint"], 1)
        self.assertEqual(labels["com.apple.runningboardd"]["trampoline_errnos"], [45])
        self.assertEqual(labels["com.apple.runningboardd"]["counts"]["could_not_spawn"], 1)
        self.assertEqual(labels["com.apple.backboardd"]["counts"]["running"], 1)
        self.assertEqual(labels["com.apple.backboardd"]["counts"]["bootstrap_path_failed"], 1)
        self.assertEqual(labels["com.apple.backboardd"]["counts"]["unknown_key"], 1)
        self.assertEqual(labels["com.apple.backboardd"]["events"][-1]["namespace_pid"], 2804)
        self.assertEqual(parsed["unattributed"], [])

    def test_children_summary_tracks_states_and_target_mapping_per_child(self):
        maps = "100000000-100007000 r-xp 00004000 00:8d 1 /ios-mount-root/x/RuntimeRoot/usr/libexec/xpcproxy_sim\n"
        target = maps + "200000000-200007000 r-xp 00000000 00:8d 2 /ios-mount-root/x/RuntimeRoot/usr/libexec/backboardd\n"
        samples = [(0, [{"pid": 5, "starttime": "1", "command": "xpcproxy_sim com.apple.SpringBoard ", "status": "State:\tR (running)\n", "maps": maps}]),
                   (1, [{"pid": 5, "starttime": "1", "command": "xpcproxy_sim com.apple.SpringBoard ", "status": "State:\tZ (zombie)\n", "maps": maps},
                        {"pid": 6, "starttime": "2", "command": "xpcproxy_sim com.apple.backboardd", "status": "State:\tS (sleeping)\n", "maps": target},
                        {"pid": 7, "starttime": "3", "command": "darlingserver /p", "status": "State:\tS\n", "maps": ""}])]
        summary = children_summary(samples, PROGRAMS)
        self.assertEqual([child["pid"] for child in summary["children"]], [5, 6])
        self.assertEqual(summary["children"][0]["states"], ["R (running)", "Z (zombie)"])
        self.assertFalse(summary["children"][0]["target_executable_mapped"])
        self.assertTrue(summary["children"][1]["target_executable_mapped"])
        self.assertEqual(summary["per_label"], {"com.apple.SpringBoard": {"children": 1, "target_executable_mapped": 0},
                                                "com.apple.backboardd": {"children": 1, "target_executable_mapped": 1}})

    def test_target_mapping_survives_command_change_but_never_pid_reuse(self):
        target = "200000000-200007000 r-xp 00000000 00:8d 2 /ios-mount-root/x/RuntimeRoot/usr/libexec/backboardd\n"
        def row(pid, start, command, maps):
            return {"pid": pid, "starttime": start, "command": command, "maps": maps, "status": "State:\tS (sleeping)\n"}
        samples = [(0, [row(6, "2", "xpcproxy_sim com.apple.backboardd", "")]),
                   (1, [row(6, "2", "backboardd", target)]),
                   (2, [row(6, "3", "backboardd", target)])]
        summary = children_summary(samples, PROGRAMS)
        self.assertEqual(len(summary["children"]), 1)
        self.assertTrue(summary["children"][0]["target_executable_mapped"])
        self.assertEqual(summary["children"][0]["last_sample"], 1)
        self.assertEqual(len(summary["target_processes"]), 2)
        self.assertEqual(summary["target_processes"][0]["observed_xpcproxy_label"], "com.apple.backboardd")
        self.assertIsNone(summary["target_processes"][1]["observed_xpcproxy_label"])


class ReplayStagingTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.runtime = self.root / "runtime"
        for name in ("launchd_sim", "launchd_sim_trampoline"):
            path = self.runtime / "sbin" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(name.encode())
        daemons = self.runtime / "System/Library/LaunchDaemons"
        daemons.mkdir(parents=True)
        import plistlib
        for label in JOBS:
            daemons.joinpath(label + ".plist").write_bytes(plistlib.dumps({"Label": label, "ProgramArguments": ["/usr/libexec/" + label],
                                                                           "POSIXSpawnType": "Adaptive"}))

    def stage(self, version):
        return prepare(self.runtime, self.root / ("device-" + version), "/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/bootstrap-" + version + "-overlay",
                       "/mnt/DATA/xsim-linux-cache/bootstrap-" + version + "-prefix", "xsim-bootstrap",
                       "6d9e9396-3ecf-4ed2-8ff6-dbd0cc34934b", "ui", "/home/test", None, None, None, None, "iPhone 17e", list(JOBS), "root")

    def test_staged_jobs_are_equivalent_across_overlay_prefix_and_device_paths_only(self):
        baseline = self.stage("v24b")
        replay = self.stage("v31")
        substitutions = [(baseline["darwin_runtime_root"], replay["darwin_runtime_root"]),
                         (baseline["darwin_data_root"], replay["darwin_data_root"]), (baseline["prefix"], replay["prefix"])]
        equivalent, found = jobs_equivalent(replay["configuration"], baseline["configuration"], substitutions)
        self.assertTrue(equivalent, found)
        import plistlib
        changed = Path(replay["configuration"]) / "jobs/com.apple.notifyd.plist"
        job = plistlib.loads(changed.read_bytes())
        job["POSIXSpawnType"] = "Interactive"
        changed.write_bytes(plistlib.dumps(job))
        equivalent, found = jobs_equivalent(replay["configuration"], baseline["configuration"], substitutions)
        self.assertFalse(equivalent)
        self.assertEqual(found, ["com.apple.notifyd.plist/POSIXSpawnType: differs"])


class ReplayPlanTests(unittest.TestCase):
    def test_plan_validates_the_snapshot_and_refuses_existing_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            snapshot = Path(directory) / "native-ui-provider-v31-provisional"
            snapshot.mkdir()
            files = {}
            for name in (*INSTALLED, "libxsim_kernel_sim.dylib", "libsystem_sim_kernel.dylib"):
                payload = snapshot / name
                payload.write_bytes(name.encode())
                payload.chmod(0o444)
                files[name] = hashlib.sha256(name.encode()).hexdigest()
            manifest = snapshot / "snapshot.json"
            manifest.write_text(json.dumps({"runtime_apple_files_modified": False, "files": files}))
            manifest.chmod(0o444)
            evidence_taken = set()
            result = plan(snapshot, exists=lambda path: str(path) in evidence_taken or "bootstrap-ui-replay" not in str(path))
            self.assertEqual(result["names"]["token"], "v31")
            self.assertFalse(result["has_host_launchd"])
            self.assertEqual(result["jobs"], list(JOBS))
            self.assertEqual(result["install"][0], ["docker", "stop", "--timeout", "10", "xsim-bootstrap"])
            self.assertIn("/usr/bin/darlingserver", result["expected_installed_hashes"])
            evidence_taken.add(result["evidence"])
            next_run = plan(snapshot, exists=lambda path: str(path) in evidence_taken or "bootstrap-ui-replay" not in str(path))
            self.assertTrue(next_run["evidence"].endswith("-r2"))
            with self.assertRaisesRegex(ValueError, "evidence must be a new directory"):
                plan(snapshot, evidence=result["evidence"], exists=lambda path: str(path) in evidence_taken or "bootstrap-ui-replay" not in str(path))
            with self.assertRaisesRegex(ValueError, "fixed input missing"):
                plan(snapshot, exists=lambda path: False)


if __name__ == "__main__":
    unittest.main()
