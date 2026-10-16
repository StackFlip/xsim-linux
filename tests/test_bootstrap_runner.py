import hashlib
import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools.prepare_simulator_bootstrap import prepare
from tools.run_simulator_bootstrap import Recorder, ROOT, bounded_darling, child_initializer_command, host_commands, staged_configuration, verify_snapshot


class RecorderTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.evidence = Path(self.temporary.name)
        self.progress = io.StringIO()
        self.output = contextlib.redirect_stdout(self.progress)
        self.output.__enter__()
        self.addCleanup(self.output.__exit__, None, None, None)

    def run_record(self, recorder, phase, stdout, stderr="", code=0):
        command = ["captured-command", phase]
        with patch("tools.run_simulator_bootstrap.subprocess.run",
                   return_value=subprocess.CompletedProcess(command, code, stdout, stderr)):
            return recorder.run(phase, command)

    def assert_records(self, expected):
        text = (self.evidence / "commands.json").read_text()
        self.assertEqual(json.loads(text), expected)
        self.assertEqual(text, json.dumps(expected, indent=2) + "\n")

    def test_records_remain_readable_after_every_command_with_exact_output(self):
        recorder = Recorder(self.evidence)
        expected = []
        for phase, stdout, stderr, code in [
            ("first", "", "", 0),
            ("register-original-host-endpoints", 'quoted "text"\\path\n雪', "warning\t☃", 0),
            ("failed", "partial\n", "failure\r\n", 7),
        ]:
            record = self.run_record(recorder, phase, stdout, stderr, code)
            self.assertEqual(record["command"], ["captured-command", phase])
            self.assertEqual((record["stdout"], record["stderr"], record["exit_code"]), (stdout, stderr, code))
            self.assertGreaterEqual(record["elapsed_seconds"], 0)
            expected.append(record)
            self.assert_records(expected)
        # This is the live rendezvous reader's predicate.
        rows = json.loads((self.evidence / "commands.json").read_text())
        self.assertTrue(any(row["phase"] == "register-original-host-endpoints" and row["exit_code"] == 0 for row in rows))
        self.assertEqual([json.loads(line)["phase"] for line in self.progress.getvalue().splitlines()],
                         [record["phase"] for record in expected])

    def test_resumed_preflight_external_append_and_missing_file_keep_all_records(self):
        first = Recorder(self.evidence)
        preflight = self.run_record(first, "preflight", "original hash")
        recorder = Recorder(self.evidence)
        recorder.records = json.loads((self.evidence / "commands.json").read_text())
        resumed = self.run_record(recorder, "resumed", "process maps")
        self.assert_records([preflight, resumed])
        external = dict(resumed, phase="bounded-original-ui-run", stdout="see runner.stdout")
        recorder.records.append(external)
        (self.evidence / "commands.json").write_text(json.dumps(recorder.records, indent=2) + "\n")
        cleanup = self.run_record(recorder, "cleanup", "")
        self.assert_records([preflight, resumed, external, cleanup])
        (self.evidence / "commands.json").unlink()
        missing = self.run_record(recorder, "after-missing-file", "retained")
        self.assert_records([preflight, resumed, external, cleanup, missing])

    def test_timeout_keeps_partial_output_and_null_exit(self):
        recorder = Recorder(self.evidence)
        self.run_record(recorder, "before-timeout", "")
        with patch("tools.run_simulator_bootstrap.subprocess.run",
                   side_effect=subprocess.TimeoutExpired(["slow"], 1, output=b"partial\xff", stderr=b"error\n")):
            record = recorder.run("timeout", ["slow"], timeout=1)
        self.assertIsNone(record["exit_code"])
        self.assertEqual(record["stdout"], "partial\ufffd")
        self.assertEqual(record["stderr"], "error\n")
        self.assert_records(recorder.records)

    def test_repeated_process_outputs_have_linear_write_volume(self):
        recorder = Recorder(self.evidence)
        output = json.dumps([{"pid": 320, "starttime": "2227449", "maps":
                             "100000000-100010000 r-xp 00000000 00:00 1 /original/RuntimeRoot/SpringBoard\n" * 128}])
        original_open = Path.open
        writes = []

        def counted_open(path, *args, **kwargs):
            stream = original_open(path, *args, **kwargs)
            original_write = stream.write

            def write(value):
                writes.append(len(value.encode() if isinstance(value, str) else value))
                return original_write(value)

            stream.write = write
            return stream

        with patch.object(Path, "open", counted_open):
            for index in range(16):
                self.run_record(recorder, "processes-observed-" + str(index), output)
                self.assert_records(recorder.records)
        final_size = (self.evidence / "commands.json").stat().st_size
        self.assertLessEqual(sum(writes), 2 * final_size,
                             "recording each sample must not rewrite previous command outputs")


class BootstrapRunnerTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def snapshot(self):
        directory = self.root / "snapshot"
        directory.mkdir()
        payload = directory / "darlingserver"
        payload.write_bytes(b"checked server bytes")
        payload.chmod(0o444)
        manifest = directory / "snapshot.json"
        manifest.write_text(json.dumps({"runtime_apple_files_modified": False,
            "files": {"darlingserver": hashlib.sha256(payload.read_bytes()).hexdigest()}}))
        manifest.chmod(0o444)
        return directory

    def test_snapshot_rejects_modified_bytes_and_mutable_payloads(self):
        directory = self.snapshot()
        verify_snapshot(directory)
        payload = directory / "darlingserver"
        payload.chmod(0o644)
        with self.assertRaisesRegex(ValueError, "writable"):
            verify_snapshot(directory)
        payload.write_bytes(b"unverified bytes")
        payload.chmod(0o444)
        with self.assertRaisesRegex(ValueError, "hash differs"):
            verify_snapshot(directory)

    def test_snapshot_rejects_a_payload_symlink_outside_the_snapshot(self):
        directory = self.snapshot()
        payload = directory / "darlingserver"
        external = self.root / "external-server"
        external.write_bytes(payload.read_bytes())
        external.chmod(0o444)
        payload.unlink()
        payload.symlink_to(external)
        with self.assertRaisesRegex(ValueError, "escapes its directory"):
            verify_snapshot(directory)

    def test_snapshot_requires_preservation_attestation_and_nonempty_sha256_mapping(self):
        directory = self.snapshot()
        manifest_path = directory / "snapshot.json"
        original = json.loads(manifest_path.read_text())
        for manifest, message in [
            ({"files": original["files"]}, "preserve the Apple runtime"),
            ({**original, "files": {}}, "nonempty"),
            ({**original, "files": {"darlingserver": "unverified"}}, "lowercase SHA256"),
        ]:
            manifest_path.chmod(0o644)
            manifest_path.write_text(json.dumps(manifest))
            manifest_path.chmod(0o444)
            with self.assertRaisesRegex(ValueError, message):
                verify_snapshot(directory)

    def configuration(self):
        runtime = self.root / "runtime"
        (runtime / "sbin").mkdir(parents=True)
        for name in ("launchd_sim", "launchd_sim_trampoline"):
            (runtime / "sbin" / name).write_bytes(name.encode())
        manifest = prepare(runtime, self.root / "device",
            "/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/bootstrap-test-overlay",
            "/mnt/DATA/xsim-linux-cache/bootstrap-test-prefix", "xsim-bootstrap", None,
            "bootstrap", "/home/test", container_user="root")
        return Path(manifest["configuration"])

    def test_configuration_rejects_another_owner_and_stale_commands(self):
        configuration = self.configuration()
        staged_configuration(configuration)
        manifest_path = configuration / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["container"] = "xsim-display"
        manifest_path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, "bootstrap owner's"):
            staged_configuration(configuration)
        manifest["container"] = "xsim-bootstrap"
        command_path = configuration / "commands.json"
        commands = json.loads(command_path.read_text())
        commands["load"][6] = "xsim-display"
        command_path.write_text(json.dumps(commands))
        manifest["generated_files"]["commands.json"] = hashlib.sha256(command_path.read_bytes()).hexdigest()
        manifest_path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, "different owner or prefix"):
            staged_configuration(configuration)

    def test_configuration_rejects_group_writable_launch_plists(self):
        configuration = self.configuration()
        (configuration / "parent-job.plist").chmod(0o664)
        with self.assertRaisesRegex(ValueError, "launchctl rejects"):
            staged_configuration(configuration)

    def test_host_logs_and_socket_use_the_containers_workspace_mount(self):
        snapshot = {"snapshot_directory": "/mnt/DATA/xsim-linux-cache/frozen-hosts",
            "managed_job_commands": [{"phase": "submit-SFB", "command": [
                "docker", "exec", "xsim-display", "darling", "shell", "env",
                "/frozen/launchctl-context", "submit", "-l", "org.xsim.display.ManagedSFB",
                "-o", "/old/stdout", "-e", "/old/stderr", "--", "/frozen/sfb-listener",
                "/Volumes/SystemRoot/workspace/.cache/display-managed-v2a-frame.sock"]}]}
        jobs, removals, viewer = host_commands(snapshot,
            {"prefix": "/mnt/DATA/xsim-linux-cache/bootstrap-test-prefix"},
            ROOT / ".cache/evidence/bootstrap-test")
        command = jobs[0]["command"]
        self.assertIn("/Volumes/SystemRoot/workspace/.cache/evidence/bootstrap-test/SFB.log", command)
        self.assertIn("/Volumes/SystemRoot/workspace/.cache/evidence/bootstrap-test/frame.sock", command)
        self.assertEqual(removals[0][-3:], ["/frozen/launchctl-context", "remove", jobs[0]["label"]])
        self.assertEqual(viewer[2], str(ROOT / ".cache/evidence/bootstrap-test/frame.sock"))

    def test_provenance_listener_preserves_runtime_arguments_and_uses_matching_viewer(self):
        arguments = ["--runtime", "--width", "1170", "--height", "2532", "--apple-library", "/original/SFB"]
        snapshot = {"snapshot_directory": "/frozen/hosts", "managed_job_commands": [{
            "phase": "submit-SFB", "command": ["docker", "exec", "xsim-display", "darling", "shell", "env",
                "/frozen/launchctl-context", "submit", "-l", "org.xsim.display.ManagedSFB",
                "-o", "/old/stdout", "-e", "/old/stderr", "--", "/frozen/sfb-listener", *arguments]}]}
        jobs, removals, viewer = host_commands(snapshot,
            {"prefix": "/mnt/DATA/xsim-linux-cache/bootstrap-test-prefix"},
            ROOT / ".cache/evidence/bootstrap-test", {"snapshot_directory": "/frozen/provenance"})
        command = jobs[0]["command"]
        self.assertIn("/Volumes/SystemRoot/frozen/provenance/sfb-listener", command)
        self.assertEqual(command[-len(arguments)-2:], [*arguments, "--trace-origin", "1"])
        self.assertEqual(viewer[0], "/frozen/provenance/xsim-display")
        self.assertNotIn("host-process-observer", command)
        self.assertEqual(removals[0][-3:], ["/frozen/launchctl-context", "remove", jobs[0]["label"]])

    def test_timeout_bounds_the_darling_process_inside_its_owned_container(self):
        command = ["docker", "exec", "--user", "root", "--env", "DPREFIX=/owned-prefix",
                   "xsim-bootstrap", "darling", "shell", "/bin/launchctl", "unload", "/owned-job.plist"]
        bounded = bounded_darling(command, 120)
        self.assertEqual(bounded[:7], command[:7])
        self.assertEqual(bounded[7:11], ["timeout", "--kill-after=3", "120", "darling"])
        self.assertEqual(bounded[11:], command[8:])

    def test_child_initializer_uses_actual_staged_label_and_original_client(self):
        manifest = {"prefix": "/owned/prefix", "parent_service": "actual.child.label",
                    "darwin_runtime_root": "/original/runtime", "darwin_data_root": "/actual/device/data"}
        command = child_initializer_command(manifest,
            {"XPC_SIMULATOR_LAUNCHD_NAME": "stale.label", "SIMULATOR_FRAMEBUFFER_FRAMEWORK": "/original/SFB"},
            ROOT / ".cache/evidence/initializer-test", Path("/frozen/hosts"),
            Path("/frozen/initializer"), Path("/frozen/client"))
        self.assertEqual(command[5], "DPREFIX=/owned/prefix")
        self.assertIn("/original/runtime/usr/lib/system/host/liblaunch_sim.dylib", command)
        self.assertIn("XPC_SIMULATOR_LAUNCHD_NAME=actual.child.label", command)
        self.assertNotIn("XPC_SIMULATOR_LAUNCHD_NAME=stale.label", command)
        inserted = next(value for value in command if value.startswith("DYLD_INSERT_LIBRARIES="))
        self.assertTrue(inserted.endswith("/frozen/initializer/XsimRuntimeHostInitSim.dylib"))
        self.assertNotIn("DYLD_FORCE_FLAT_NAMESPACE=1", command)
        self.assertIn("SIMULATOR_FRAMEBUFFER_FRAMEWORK=/original/SFB", command)


if __name__ == "__main__":
    unittest.main()
