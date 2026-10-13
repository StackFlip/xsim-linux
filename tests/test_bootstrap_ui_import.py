from pathlib import Path
import unittest

from tools.run_simulator_ui_import import ROOT, spawn_import_command


class BootstrapUIImportTests(unittest.TestCase):
    def test_original_launchctl_spawn_preserves_child_authority_and_uses_optional_fd_defaults(self):
        manifest = {"prefix": "/owned/prefix", "parent_service": "actual.child",
                    "darwin_runtime_root": "/original/runtime", "darwin_data_root": "/actual/device/data"}
        command = spawn_import_command(manifest, {"configuration": "/actual/device/deferred/configuration"},
            Path("/frozen/launcher"), ROOT / ".cache/evidence/ui-test",
            {"XPC_SIMULATOR_LAUNCHD_NAME": "stale", "DYLD_INSERT_LIBRARIES": "/ui/initializer"})
        self.assertIn("DPREFIX=/owned/prefix", command)
        self.assertIn("XSIM_BOOTSTRAP_SPAWN_DEFAULT_STDIO=1", command)
        self.assertIn("/original/runtime/usr/lib/system/host/liblaunch_sim.dylib", command)
        self.assertIn("/bin/launchctl", command)
        self.assertIn("XPC_SIMULATOR_LAUNCHD_NAME=actual.child", command)
        self.assertNotIn("DYLD_INSERT_LIBRARIES=/ui/initializer", command)
        self.assertEqual(command[command.index("/bin/launchctl") + 1:command.index("--")],
            ["bootstrap", "system", "/Volumes/SystemRoot/actual/device/deferred/configuration/jobs"])


if __name__ == "__main__":
    unittest.main()
