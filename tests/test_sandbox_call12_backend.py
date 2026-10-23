"""Real filesystem checks for the narrow Intel call-12 implementation.

These are host component checks. The live qualification must separately call
the unchanged original libsystem_sandbox through its real server transport.
"""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SandboxCall12BackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("c++")
        data = ROOT / ".cache/large"
        if not compiler or not data.is_dir():
            raise unittest.SkipTest("C++ compiler and DATA filesystem required")
        cls.directory = tempfile.TemporaryDirectory(prefix="call12-test-", dir=data)
        cls.binary = Path(cls.directory.name) / "fixture"
        subprocess.run([compiler, "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror",
                        "-I", str(ROOT / "native"), str(ROOT / "tests/sandbox_call12_fixture.cpp"),
                        "-o", str(cls.binary)], check=True, capture_output=True, text=True)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def run_fixture(self, mode):
        with tempfile.TemporaryDirectory(prefix=mode+"-", dir=self.directory.name) as directory:
            result = subprocess.run([str(self.binary), mode, directory],
                                    capture_output=True, text=True, timeout=15)
            if result.returncode == 77:
                self.skipTest(result.stdout.strip())
            self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
            self.assertIn("failures=0", result.stdout)

    def test_selected_parent_survives_hardlinks_renames_and_unlinks(self):
        self.run_fixture("parent")

    def test_pidfd_pin_survives_close_reuse_shared_offset_and_target_exit(self):
        self.run_fixture("pidfd")

    @unittest.skipIf(os.geteuid() == 0, "host non-root owner case")
    def test_actual_modes_unknown_membership_and_unmodeled_metadata(self):
        self.run_fixture("permissions")


if __name__ == "__main__":
    unittest.main()
