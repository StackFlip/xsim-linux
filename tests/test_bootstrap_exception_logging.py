import hashlib
import json
from pathlib import Path
import plistlib
import tempfile
import unittest
from tools.prepare_simulator_bootstrap import regenerate_exception_logging, TOOL_MARKER


class ExceptionLoggingConfigurationTests(unittest.TestCase):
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
            (source / next(iter(files))).write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                regenerate_exception_logging(source, Path(tmp) / "rejected", "/new-prefix", "/owned/logs")
