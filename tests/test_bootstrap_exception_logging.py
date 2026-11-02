import hashlib
import json
from pathlib import Path
import plistlib
import tempfile
import unittest
from tools.prepare_simulator_bootstrap import regenerate_exception_logging, TOOL_MARKER


class ExceptionLoggingConfigurationTests(unittest.TestCase):
    def test_stderr_mirror_removes_inherited_developer_mode_everywhere(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, output = Path(tmp)/"old", Path(tmp)/"new"
            (source/"jobs").mkdir(parents=True)
            env = {"OS_ACTIVITY_DT_MODE": "YES", "RETAIN": "yes"}
            jobs = {"parent-job.plist": {"EnvironmentVariables": env},
                    "launchd_bootstrap.plist": {"Bootstrap": {"Self": env, "Child": env}},
                    "jobs/com.apple.lsd.plist": {"Label": "com.apple.lsd", "EnvironmentVariables": env}}
            files = {}
            for name, job in jobs.items():
                data = plistlib.dumps(job)
                (source/name).write_bytes(data)
                files[name] = hashlib.sha256(data).hexdigest()
            (source/"manifest.json").write_text(json.dumps(dict(tool=TOOL_MARKER,
                prefix="/prefix", generated_files=files,
                exception_logging={"os_log_environment": env})))
            result = regenerate_exception_logging(source, output, "/prefix", "/logs", mirror_os_log=True)
            self.assertEqual(result["exception_logging"]["os_log_environment"], {"ACTIVITY_LOG_STDERR": "1"})
            for name in jobs:
                job = plistlib.loads((output/name).read_bytes())
                environments = list(job["Bootstrap"].values()) if "Bootstrap" in job else [job["EnvironmentVariables"]]
                for environment in environments:
                    self.assertNotIn("OS_ACTIVITY_DT_MODE", environment)
                    self.assertEqual(environment["ACTIVITY_LOG_STDERR"], "1")
                    self.assertEqual(environment["RETAIN"], "yes")

    def test_explicit_parent_trace_library_replaces_only_inherited_parent_insertion(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, output = Path(tmp) / "old", Path(tmp) / "new"
            source.mkdir()
            old_adapter = "/Volumes/SystemRoot/workspace/.cache/native-bootstrap/XsimBootstrapSpawn.dylib"
            new_adapter = "/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/bootstrap-frozen-adapter/XsimBootstrapSpawn.dylib"
            parent = dict(Label="parent", ProgramArguments=["/unchanged/trampoline", "/unchanged/original"],
                          EnvironmentVariables={"DYLD_INSERT_LIBRARIES": old_adapter, "RETAIN": "yes"})
            child = dict(Bootstrap={"Self": {"DYLD_INSERT_LIBRARIES": "/unchanged/child"}, "Child": {}})
            originals = {"parent-job.plist": plistlib.dumps(parent),
                         "launchd_bootstrap.plist": plistlib.dumps(child)}
            for name, data in originals.items():
                (source / name).write_bytes(data)
            (source / "manifest.json").write_text(json.dumps(dict(tool=TOOL_MARKER,
                prefix="/old-prefix", configuration=str(source),
                generated_files={name: hashlib.sha256(data).hexdigest() for name, data in originals.items()})))
            result = regenerate_exception_logging(source, output, "/old-prefix", "/logs",
                                                   parent_trace_library=new_adapter)
            actual = plistlib.loads((output / "parent-job.plist").read_bytes())
            expected = {**parent, "EnvironmentVariables": {**parent["EnvironmentVariables"],
                                                          "DYLD_INSERT_LIBRARIES": new_adapter}}
            self.assertEqual(actual, expected)
            self.assertEqual(plistlib.loads((output / "launchd_bootstrap.plist").read_bytes()), child)
            self.assertEqual(result["parent_trace_library"], {"previous_path": old_adapter, "path": new_adapter})
            for name, data in originals.items():
                self.assertEqual((source / name).read_bytes(), data)
                self.assertEqual(result["generated_files"][name], hashlib.sha256((output / name).read_bytes()).hexdigest())

    def test_parent_trace_library_override_rejects_missing_parent_or_relative_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "old"
            source.mkdir()
            (source / "manifest.json").write_text(json.dumps(dict(tool=TOOL_MARKER,
                prefix="/old-prefix", configuration=str(source), generated_files={})))
            for name, path in (("relative", "adapter.dylib"), ("missing-parent", "/frozen/adapter.dylib"),
                               ("multiple", "/frozen/adapter.dylib:/other/adapter.dylib")):
                with self.subTest(name=name):
                    output = root / name
                    with self.assertRaises(ValueError):
                        regenerate_exception_logging(source, output, "/old-prefix", "/logs",
                                                       parent_trace_library=path)
                    self.assertFalse(output.exists())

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
