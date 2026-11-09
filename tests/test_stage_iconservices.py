import json
from pathlib import Path
import plistlib
import tempfile
import unittest

from tools.prepare_simulator_bootstrap import prepare
from tools.stage_iconservices import LABEL, stage


class IconServicesStagingTests(unittest.TestCase):
    def test_original_policy_and_existing_configuration_are_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime = root / "runtime"
            (runtime / "sbin").mkdir(parents=True)
            for name in ("launchd_sim", "launchd_sim_trampoline"):
                (runtime / "sbin" / name).write_bytes(b"synthetic")
            jobs = runtime / "System/Library/LaunchDaemons"
            jobs.mkdir(parents=True)
            original = plistlib.dumps({"Label": LABEL, "UserName": "_iconservices",
                "MachServices": {"com.apple.iconservices": True}, "RunAtLoad": False,
                "EnablePressuredExit": True, "POSIXSpawnType": "Adaptive"})
            (jobs / (LABEL + ".plist")).write_bytes(original)
            result = prepare(runtime, root / "device", "/Volumes/SystemRoot/runtime",
                             str(root / "prefix"), "test", None, "bootstrap", "/home/test")
            config = Path(result["configuration"])
            before = (config / "manifest.json").read_bytes()
            output = root / "staged"
            stage(config, config, output)
            link = output / "jobs" / (LABEL + ".plist")
            self.assertTrue(link.is_symlink())
            self.assertFalse(link.readlink().is_absolute())
            self.assertEqual(link.read_bytes(), original)
            self.assertEqual((config / "manifest.json").read_bytes(), before)
            after = json.loads((output / "manifest.json").read_text())
            self.assertEqual(set(after["generated_files"]) - set(result["generated_files"]),
                             {"jobs/" + LABEL + ".plist"})
            for name in result["generated_files"]:
                if name in {"parent-job.plist", "launchd_bootstrap.plist"}:
                    continue
                self.assertEqual((config / name).read_bytes(), (output / name).read_bytes())
            bootstrap = plistlib.loads((output / "launchd_bootstrap.plist").read_bytes())["Bootstrap"]
            self.assertEqual(bootstrap["Paths"], ["/Volumes/SystemRoot" + str(output / "jobs")])
            parent = plistlib.loads((output / "parent-job.plist").read_bytes())
            self.assertIn("/Volumes/SystemRoot" + str(output / "launchd_bootstrap.plist"),
                          parent["ProgramArguments"])
            other = root / "other"
            other.mkdir()
            (other / "launchd_bootstrap.plist").write_bytes(plistlib.dumps({
                "Bootstrap": {"Self": {"XPC_SIMULATOR_LAUNCHD_NAME": "different"}}}))
            with self.assertRaisesRegex(ValueError, "same simulator namespace"):
                stage(config, other, root / "refused")
            self.assertFalse((root / "refused").exists())
