import json
from pathlib import Path
import plistlib
import tempfile
import unittest

from tools.prepare_simulator_bootstrap import GUI_JOBS, prepare


class SimulatorBootstrapTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.runtime = self.root / "runtime"
        for name in ("launchd_sim", "launchd_sim_trampoline"):
            path = self.runtime / "sbin" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(name.encode())
        self.output = self.root / "device"
        self.prefix = str(self.root / "separate-prefix")

    def prepare(self, stage="bootstrap"):
        return prepare(self.runtime, self.output, "/Volumes/SystemRoot/runtime-overlay", self.prefix,
                       "test-container", "01234567-89ab-cdef-0123-456789abcdef", stage, "/home/test")

    def test_parent_declares_the_exact_trampoline_checkin_service_and_real_roots(self):
        result = self.prepare()
        configuration = Path(result["configuration"])
        parent = plistlib.loads((configuration / "parent-job.plist").read_bytes())
        self.assertEqual((configuration / "parent-job.plist").stat().st_mode & 0o777, 0o644)
        bootstrap = plistlib.loads((configuration / "launchd_bootstrap.plist").read_bytes())["Bootstrap"]
        label = bootstrap["Self"]["XPC_SIMULATOR_LAUNCHD_NAME"]
        self.assertTrue(parent["MachServices"][label])
        self.assertEqual(parent["Label"], label)
        self.assertEqual(parent["ProgramArguments"][:2], ["/Volumes/SystemRoot/runtime-overlay/sbin/launchd_sim_trampoline",
                                                          "/Volumes/SystemRoot/runtime-overlay/sbin/launchd_sim"])
        self.assertNotIn("DYLD_ROOT_PATH", parent["EnvironmentVariables"])
        environment = bootstrap["Self"]
        self.assertEqual(environment["IPHONE_SIMULATOR_ROOT"], result["darwin_runtime_root"])
        self.assertEqual(environment["CFFIXED_USER_HOME"], result["darwin_data_root"])
        self.assertTrue(environment["TMPDIR"].endswith("/tmp/"))
        self.assertEqual(bootstrap["Child"], environment)
        self.assertFalse(result["bootstrap_execution_verified"])
        self.assertEqual(list((configuration / "jobs").iterdir()), [])

    def test_original_job_symlink_preserves_conditions_and_bytes(self):
        from tools.prepare_simulator_bootstrap import regenerate_runtime_service
        result = self.prepare()
        configuration = Path(result["configuration"])
        source = self.runtime / "System/Library/LaunchDaemons/com.apple.systemstatusd.plist"
        source.parent.mkdir(parents=True)
        data = plistlib.dumps({"Label": "com.apple.systemstatusd",
            "_LimitLoadFromVariant": "HasFactoryContent",
            "ProgramArguments": ["/System/Library/PrivateFrameworks/SystemStatusServer.framework/Support/systemstatusd"],
            "MachServices": {"com.apple.systemstatus.publisher": {
                "#IfFeatureFlagEnabled": "SystemStatus/EmbeddedDaemon", "#Then": True}}})
        source.write_bytes(data)
        source.chmod(0o444)
        output = self.root / "with-systemstatus"
        manifest = regenerate_runtime_service(configuration, output,
            "com.apple.systemstatusd", original_symlink=True)
        link = output / "jobs/com.apple.systemstatusd.plist"
        self.assertTrue(link.is_symlink())
        self.assertFalse(link.readlink().is_absolute())
        self.assertEqual(link.resolve(), source)
        self.assertEqual(link.read_bytes(), data)
        self.assertEqual(source.read_bytes(), data)
        self.assertEqual(manifest["source_files"][-1]["changed_fields"], [])
        for relative in result["generated_files"]:
            self.assertEqual((output / relative).read_bytes(), (configuration / relative).read_bytes())

    def test_ui_preserves_service_policy_and_roots_only_executable_and_environment(self):
        jobs = self.runtime / "System/Library/LaunchDaemons"
        jobs.mkdir(parents=True)
        for label in GUI_JOBS:
            job = {"Label": label, "ProgramArguments": ["/usr/libexec/test", "--original"],
                   "UserName": "mobile", "KeepAlive": True, "MachServices": {label: {"ResetAtClose": True}},
                   "EnvironmentVariables": {"ORIGINAL": "retained"}}
            (jobs / (label + ".plist")).write_bytes(plistlib.dumps(job))
        result = self.prepare("ui")
        for label in GUI_JOBS:
            job = plistlib.loads((Path(result["configuration"]) / "jobs" / (label + ".plist")).read_bytes())
            self.assertEqual(job["UserName"], "mobile")
            self.assertTrue(job["MachServices"][label]["ResetAtClose"])
            self.assertEqual(job["ProgramArguments"], ["/Volumes/SystemRoot/runtime-overlay/usr/libexec/test", "--original"])
            self.assertEqual(job["EnvironmentVariables"]["ORIGINAL"], "retained")
            self.assertTrue(job["RootedSimulatorPath"])

    def test_deferred_configuration_shares_identity_and_limits_adapters_to_children(self):
        first = self.prepare()
        original_manifest = Path(first["configuration"]) / "manifest.json"
        before = original_manifest.read_bytes()
        jobs = self.runtime / "System/Library/LaunchDaemons"
        jobs.mkdir(parents=True)
        for label in GUI_JOBS:
            (jobs / (label + ".plist")).write_bytes(plistlib.dumps({"Label": label,
                "ProgramArguments": ["/usr/libexec/test"], "UserName": "mobile", "KeepAlive": True}))
        result = prepare(self.runtime, self.output, "/Volumes/SystemRoot/runtime-overlay", self.prefix,
            "test-container", None, "ui", "/home/test", configuration_name="deferred-ui",
            child_environment={"DYLD_INSERT_LIBRARIES": "/frozen/initializer.dylib", "XSIM_RUNTIME_HOST_INIT": "1"})
        self.assertEqual(result["device_udid"], first["device_udid"])
        self.assertEqual(result["parent_service"], first["parent_service"])
        self.assertEqual(result["data_root"], first["data_root"])
        self.assertEqual(original_manifest.read_bytes(), before)
        configuration = Path(result["configuration"])
        bootstrap = plistlib.loads((configuration / "launchd_bootstrap.plist").read_bytes())["Bootstrap"]
        self.assertNotIn("DYLD_INSERT_LIBRARIES", bootstrap["Self"])
        self.assertEqual(bootstrap["Child"]["XSIM_RUNTIME_HOST_INIT"], "1")
        job = plistlib.loads((configuration / "jobs" / (GUI_JOBS[0] + ".plist")).read_bytes())
        self.assertEqual(job["UserName"], "mobile")
        self.assertTrue(job["KeepAlive"])
        self.assertEqual(job["EnvironmentVariables"]["XPC_SIMULATOR_LAUNCHD_NAME"], first["parent_service"])

    def test_edited_generated_files_and_unmanaged_output_are_preserved(self):
        result = self.prepare()
        path = Path(result["configuration"]) / "parent-job.plist"
        path.write_text("user change")
        with self.assertRaisesRegex(ValueError, "was edited"):
            self.prepare()
        self.assertEqual(path.read_text(), "user change")
        (Path(result["configuration"]) / "manifest.json").unlink()
        with self.assertRaisesRegex(ValueError, "unmanaged"):
            self.prepare()

    def test_original_runtime_and_active_prefix_are_not_output_targets(self):
        self.output = self.runtime / "data"
        with self.assertRaisesRegex(ValueError, "separate"):
            self.prepare()
        self.output = Path(self.prefix) / "data"
        with self.assertRaisesRegex(ValueError, "separate"):
            self.prepare()

    def test_stages_share_one_device_identity(self):
        first = self.prepare()
        identity = json.loads((self.output / "device.json").read_text())
        self.assertEqual(first["device_udid"], identity["device_udid"])
        with self.assertRaisesRegex(ValueError, "same device UUID"):
            prepare(self.runtime, self.output, "/runtime", self.prefix, "container",
                    "01234567-89ab-cdef-0123-456789abcdee", "ui", "/home/test")

    def test_root_owned_prefix_uses_actual_root_for_setup_load_and_unload(self):
        result = prepare(self.runtime, self.output, "/runtime", self.prefix, "test-container", None,
                         "bootstrap", "/home/test", container_user="root")
        configuration = Path(result["configuration"])
        commands = json.loads((configuration / "commands.json").read_text())
        for command in [*commands["prepare_prefix"], commands["load"], commands["unload"]]:
            self.assertEqual(command[:4], ["docker", "exec", "--user", "root"])
            self.assertIn("DPREFIX=" + self.prefix, command)
            self.assertNotIn("sudo", command)
            self.assertEqual(command[command.index("shell") + 1],
                             "/bin/launchctl" if command in [commands["load"], commands["unload"]]
                             else "/bin/mkdir" if "-p" in command else "/bin/chmod")
        self.assertEqual(result["container_user"], "root")
        self.assertFalse(Path(self.prefix).exists())


    def test_platform7_plugin_paths_are_only_in_the_simulator_environment(self):
        result = prepare(self.runtime, self.output, "/runtime", self.prefix, "test-container", None,
                         "bootstrap", "/home/test", framebuffer_framework="/supplied/SimFramebuffer",
                         hid_system_manager="/supplied/SimulatorHID")
        configuration = Path(result["configuration"])
        child = json.loads((configuration / "environment.json").read_text())
        parent = plistlib.loads((configuration / "parent-job.plist").read_bytes())["EnvironmentVariables"]
        self.assertEqual(child["SIMULATOR_FRAMEBUFFER_FRAMEWORK"], "/supplied/SimFramebuffer")
        self.assertEqual(child["SIMULATOR_HID_SYSTEM_MANAGER"], "/supplied/SimulatorHID")
        self.assertNotIn("SIMULATOR_FRAMEBUFFER_FRAMEWORK", parent)
        self.assertNotIn("SIMULATOR_HID_SYSTEM_MANAGER", parent)

    def test_ordered_jobs_and_original_device_profile_are_recorded(self):
        jobs = self.runtime / "System/Library/LaunchDaemons"
        jobs.mkdir(parents=True)
        for label in ("com.apple.notifyd", "com.apple.runningboardd"):
            (jobs / (label + ".plist")).write_bytes(plistlib.dumps({
                "Label": label, "ProgramArguments": ["/usr/sbin/notifyd"],
                "MachServices": {label: True}, "LimitLoadToSessionType": "System"}))
        resources = self.root / "iPhone 17e.simdevicetype/Contents/Resources"
        resources.mkdir(parents=True)
        profile = resources / "profile.plist"
        profile.write_bytes(plistlib.dumps({"mainScreenWidth": 1170, "mainScreenHeight": 2532,
            "mainScreenScale": 3.0, "modelIdentifier": "iPhone18,5", "productClass": "V159",
            "mainScreenWidthDPI": 460, "mainScreenHeightDPI": 460,
            "supportedFeaturesConditionalOnRuntime": {"com.apple.carplay": True},
            "environment": {"SIMULATOR_LEGACY_ASSET_SUFFIX": "iphone"}}))
        (resources / "capabilities.plist").write_bytes(plistlib.dumps({"capabilities": {}}))
        result = prepare(self.runtime, self.output, "/runtime", self.prefix, "test-container", None,
                         "ui", "/home/test", device_type_profile=profile, device_name="Linux iPhone",
                         job_labels=("com.apple.notifyd", "com.apple.runningboardd"),
                         coresimulator_version="1051.55")
        configuration = Path(result["configuration"])
        environment = json.loads((configuration / "environment.json").read_text())
        self.assertEqual(environment["SIMULATOR_MAINSCREEN_WIDTH"], "1170")
        self.assertEqual(environment["SIMULATOR_MODEL_IDENTIFIER"], "iPhone18,5")
        self.assertEqual(environment["SIMULATOR_DEVICE_NAME"], "Linux iPhone")
        # Original CoreSimulator's SimDeviceType and SimDevice environment values.
        self.assertEqual(environment["SIMULATOR_PRODUCT_CLASS"], "V159")
        self.assertEqual(environment["SIMULATOR_MAINSCREEN_PITCH"], "460.000000")
        self.assertEqual(environment["SIMULATOR_CAPABILITIES"],
                         "/Volumes/SystemRoot" + str(resources / "capabilities.plist"))
        data = Path(result["data_root"])
        darwin_data = "/Volumes/SystemRoot" + str(data)
        self.assertEqual(environment["SIMULATOR_MEMORY_WARNINGS"], darwin_data + "/var/run/memory_warning_simulation")
        self.assertTrue((data / "var/run/memory_warning_simulation").is_file())
        self.assertEqual((data / "var/run/memory_warning_simulation").stat().st_size, 0)
        self.assertEqual(environment["IPHONE_TVOUT_EXTENDED_PROPERTIES"],
                         darwin_data + "/Library/Application Support/Simulator/extended_display.plist")
        self.assertEqual(environment["SIMULATOR_EXTENDED_DISPLAY_PROPERTIES"], environment["IPHONE_TVOUT_EXTENDED_PROPERTIES"])
        self.assertEqual(environment["DYLD_FALLBACK_FRAMEWORK_PATH"], "/runtime/System/Library/Frameworks")
        self.assertEqual(environment["DYLD_FALLBACK_LIBRARY_PATH"], "/runtime/usr/lib")
        self.assertEqual(environment["PATH"], "/runtime/usr/bin:/runtime/bin:/runtime/usr/sbin:/runtime/sbin:/runtime/usr/local/bin")
        self.assertEqual(environment["SIMULATOR_VERSION_INFO"],
                         "CoreSimulator 1051.55 - Device: Linux iPhone (%s) - Runtime: iOS  () - DeviceType: iPhone 17e"
                         % result["device_udid"].upper())
        self.assertEqual(result["source_files"][0]["device_type_profile"], str(profile))
        prepare(self.runtime, self.output, "/runtime", self.prefix, "test-container", None,
                "ui", "/home/test", job_labels=("com.apple.notifyd",))
        self.assertFalse((configuration / "jobs/com.apple.runningboardd.plist").exists())
        notify = plistlib.loads((configuration / "jobs/com.apple.notifyd.plist").read_bytes())
        self.assertEqual(notify["LimitLoadToSessionType"], "System")

    def test_child_environment_allows_metal_bridge_vars_and_rejects_unknown(self):
        jobs = self.runtime / "System/Library/LaunchDaemons"
        jobs.mkdir(parents=True)
        for label in GUI_JOBS:
            (jobs / (label + ".plist")).write_bytes(plistlib.dumps({
                "Label": label, "ProgramArguments": ["/usr/libexec/test"], "UserName": "mobile", "KeepAlive": True
            }))
        result = prepare(
            self.runtime,
            self.output,
            "/Volumes/SystemRoot/runtime-overlay",
            self.prefix,
            "test-container",
            None,
            "ui",
            "/home/test",
            child_environment={
                "DYLD_INSERT_LIBRARIES": "/frozen/XsimMetalHostSim.dylib",
                "XSIM_METAL_HOST_BRIDGE": "1",
                "XSIM_METAL_HOST_TARGET_PROG": "backboardd,iconservicesagent,SpringBoard,Preferences",
            },
        )
        configuration = Path(result["configuration"])
        bootstrap = plistlib.loads((configuration / "launchd_bootstrap.plist").read_bytes())["Bootstrap"]
        self.assertEqual(bootstrap["Child"]["XSIM_METAL_HOST_BRIDGE"], "1")
        self.assertEqual(
            bootstrap["Child"]["XSIM_METAL_HOST_TARGET_PROG"],
            "backboardd,iconservicesagent,SpringBoard,Preferences",
        )
        job = plistlib.loads((configuration / "jobs/com.apple.backboardd.plist").read_bytes())
        self.assertEqual(job["EnvironmentVariables"]["XSIM_METAL_HOST_BRIDGE"], "1")
        self.assertEqual(
            job["EnvironmentVariables"]["XSIM_METAL_HOST_TARGET_PROG"],
            "backboardd,iconservicesagent,SpringBoard,Preferences",
        )
        with self.assertRaisesRegex(ValueError, "source-owned runtime adapters"):
            prepare(
                self.runtime,
                self.output,
                "/Volumes/SystemRoot/runtime-overlay",
                self.prefix,
                "test-container",
                None,
                "ui",
                "/home/test",
                configuration_name="rejected-env",
                child_environment={"XSIM_UNAPPROVED_KEY": "1"},
            )


if __name__ == "__main__":
    unittest.main()
