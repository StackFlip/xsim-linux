import hashlib
import json
from pathlib import Path
import plistlib
import tempfile
import unittest
from tools.prepare_simulator_bootstrap import regenerate_exception_logging, TOOL_MARKER


class ExceptionLoggingConfigurationTests(unittest.TestCase):
    def test_added_original_service_preserves_credentials_and_endpoints(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, output, runtime = root / "old", root / "new", root / "runtime"
            source.mkdir()
            jobs = runtime / "System/Library/LaunchDaemons"
            jobs.mkdir(parents=True)
            original = plistlib.dumps(dict(Label="com.apple.lsd", UserName="mobile",
                MachServices={"com.apple.lsd.mapdb": True}, ProgramArguments=["/usr/libexec/lsd"],
                EnvironmentVariables={"ORIGINAL": "yes"}))
            (jobs / "com.apple.lsd.plist").write_bytes(original)
            environment = json.dumps({"HOME": "/shared/data"}).encode()
            (source / "environment.json").write_bytes(environment)
            (source / "manifest.json").write_text(json.dumps(dict(tool=TOOL_MARKER,
                prefix="/old-prefix", configuration=str(source), runtime_root=str(runtime),
                darwin_runtime_root="/overlay", source_files=[],
                generated_files={"environment.json": hashlib.sha256(environment).hexdigest()})))
            result = regenerate_exception_logging(source, output, "/new-prefix", "/logs", ["com.apple.lsd"])
            job = plistlib.loads((output / "jobs/com.apple.lsd.plist").read_bytes())
            self.assertEqual(job["UserName"], "mobile")
            self.assertEqual(job["MachServices"], {"com.apple.lsd.mapdb": True})
            self.assertEqual(job["ProgramArguments"], ["/overlay/usr/libexec/lsd"])
            self.assertEqual(job["EnvironmentVariables"]["HOME"], "/shared/data")
            self.assertEqual(job["EnvironmentVariables"]["ORIGINAL"], "yes")
            self.assertEqual(job["StandardErrorPath"], "/logs/com.apple.lsd.stderr.log")
            self.assertEqual((jobs / "com.apple.lsd.plist").read_bytes(), original)
            self.assertEqual(result["source_files"][0]["sha256"], hashlib.sha256(original).hexdigest())

    def test_only_target_jobs_gain_switches_and_sinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "old"
            output = Path(tmp) / "new"
            (source / "jobs").mkdir(parents=True)
            files = {}
            for label in ("com.apple.backboardd", "com.apple.SpringBoard", "com.apple.runningboardd"):
                name = "jobs/" + label + ".plist"
                data = plistlib.dumps(dict(Label=label, ProgramArguments=["/owned/numeric-exec", "/original/program"], EnvironmentVariables={"EXISTING": "yes"}))
                (source / name).write_bytes(data)
                files[name] = hashlib.sha256(data).hexdigest()
            manifest = dict(tool=TOOL_MARKER, prefix="/old-prefix", configuration=str(source), generated_files=files)
            (source / "manifest.json").write_text(json.dumps(manifest))
            regenerate_exception_logging(source, output, "/new-prefix", "/owned/logs")
            for name, digest in files.items():
                self.assertEqual(hashlib.sha256((source / name).read_bytes()).hexdigest(), digest)
                job = plistlib.loads((output / name).read_bytes())
                self.assertEqual(job["ProgramArguments"], ["/owned/numeric-exec", "/original/program"])
                if "runningboardd" in name:
                    self.assertEqual((source / name).read_bytes(), (output / name).read_bytes())
                else:
                    self.assertEqual(job["EnvironmentVariables"]["OBJC_PRINT_EXCEPTIONS"], "YES")
                    self.assertEqual(job["EnvironmentVariables"]["OBJC_PRINT_EXCEPTION_THROW"], "YES")
                    self.assertEqual(job["StandardErrorPath"], "/owned/logs/" + job["Label"] + ".stderr.log")
            all_output = Path(tmp) / "all-jobs"
            result = regenerate_exception_logging(source, all_output, "/new-prefix", "/all/logs",
                                                   log_all_jobs=True)
            self.assertEqual(set(result["exception_logging"]["labels"]),
                             {"com.apple.backboardd", "com.apple.SpringBoard", "com.apple.runningboardd"})
            runningboard = plistlib.loads((all_output / "jobs/com.apple.runningboardd.plist").read_bytes())
            self.assertEqual(runningboard["EnvironmentVariables"]["OBJC_PRINT_EXCEPTION_THROW"], "YES")
            self.assertEqual(runningboard["StandardErrorPath"], "/all/logs/com.apple.runningboardd.stderr.log")
            self.assertEqual(runningboard["ProgramArguments"], ["/owned/numeric-exec", "/original/program"])
            (source / next(iter(files))).write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                regenerate_exception_logging(source, Path(tmp) / "rejected", "/new-prefix", "/owned/logs")

    def test_user_paths_separate_agent_from_system_daemon(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, output = Path(tmp) / "old", Path(tmp) / "new"
            (source / "jobs").mkdir(parents=True)
            files = {}
            for label, session in (("com.apple.containermanagerd", None),
                                   ("com.apple.containermanagerd.system", "System")):
                job = dict(Label=label, EnvironmentVariables={}, MachServices={label: True})
                if session:
                    job["LimitLoadToSessionType"] = session
                files["jobs/" + label + ".plist"] = plistlib.dumps(job)
            files["launchd_bootstrap.plist"] = plistlib.dumps(dict(Bootstrap=dict(
                Paths=["/Volumes/SystemRoot" + str(source) + "/jobs"])))
            for name, data in files.items():
                (source / name).write_bytes(data)
            (source / "manifest.json").write_text(json.dumps(dict(tool=TOOL_MARKER,
                prefix="/old-prefix", configuration=str(source),
                generated_files={name: hashlib.sha256(data).hexdigest() for name, data in files.items()})))
            result = regenerate_exception_logging(source, output, "/new-prefix", "/logs",
                log_all_jobs=True, user_job_labels=["com.apple.containermanagerd"])
            bootstrap = plistlib.loads((output / "launchd_bootstrap.plist").read_bytes())["Bootstrap"]
            self.assertEqual(bootstrap["Paths"], ["/Volumes/SystemRoot" + str(output) + "/jobs"])
            self.assertEqual(bootstrap["UserPaths"], ["/Volumes/SystemRoot" + str(output) + "/user-jobs"])
            self.assertFalse((output / "jobs/com.apple.containermanagerd.plist").exists())
            agent = plistlib.loads((output / "user-jobs/com.apple.containermanagerd.plist").read_bytes())
            self.assertEqual(agent["MachServices"], {"com.apple.containermanagerd": True})
            daemon = plistlib.loads((output / "jobs/com.apple.containermanagerd.system.plist").read_bytes())
            self.assertEqual(daemon["LimitLoadToSessionType"], "System")
            for name, data in files.items():
                self.assertEqual((source / name).read_bytes(), data)
            regenerated = Path(tmp) / "again"
            regenerate_exception_logging(output, regenerated, "/again-prefix", "/again-logs",
                log_all_jobs=True, user_job_labels=result["user_job_labels"])
            self.assertTrue((regenerated / "user-jobs/com.apple.containermanagerd.plist").exists())
