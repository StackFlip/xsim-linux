#!/usr/bin/env python3
"""Stage an isolated launchd_sim experiment; never load jobs or touch a prefix."""

import argparse
import copy
import hashlib
import json
from pathlib import Path, PurePosixPath
import plistlib
import shlex
import uuid

GUI_JOBS = ("com.apple.runningboardd", "com.apple.backboardd", "com.apple.SpringBoard")
TOOL_MARKER = "xsim-linux-isolated-bootstrap-v1"


def absolute(value):
    if not value.startswith("/") or ".." in PurePosixPath(value).parts:
        raise ValueError(f"expected absolute normalized Darwin/container path: {value}")
    return value.rstrip("/")


def prepare(runtime, output, darwin_runtime, prefix, container, udid, stage, host_home, trace_library=None,
            framebuffer_framework=None, hid_system_manager=None, device_type_profile=None, device_name=None):
    darwin_runtime, prefix = absolute(darwin_runtime), absolute(prefix)
    output = output.resolve()
    if output.is_relative_to(runtime.resolve()) or output.is_relative_to(Path(prefix)):
        raise ValueError("device output must be separate from the original runtime and Darling prefix")
    identity_path = output / "device.json"
    identity = json.loads(identity_path.read_text()) if identity_path.exists() else None
    if identity and identity.get("tool") != TOOL_MARKER:
        raise ValueError("device identity has a different owner")
    if identity:
        if udid and str(uuid.UUID(udid)) != identity["device_udid"]:
            raise ValueError("stages sharing device data must use the same device UUID")
        udid = identity["device_udid"]
    configuration = output / stage / "configuration"
    manifest_path = configuration / "manifest.json"
    if configuration.exists() and any(configuration.iterdir()) and not manifest_path.exists():
        raise ValueError("configuration directory already contains unmanaged files")
    previous = json.loads(manifest_path.read_text()) if manifest_path.exists() else None
    if previous and previous.get("tool") != TOOL_MARKER:
        raise ValueError("configuration has a different owner")
    if previous and udid is None:
        udid = previous["device_udid"]
    udid = str(uuid.UUID(udid)) if udid else str(uuid.uuid4())
    darwin_base = "/Volumes/SystemRoot" + str(output)
    data = output / "data"
    darwin_data = darwin_base + "/data"
    darwin_configuration = darwin_base + "/" + stage + "/configuration"
    label = "org.xsim.device." + udid + ".launchd_sim"
    logs = darwin_data + "/Library/Logs"
    environment = {"DYLD_ROOT_PATH": darwin_runtime, "IPHONE_SIMULATOR_ROOT": darwin_runtime,
        "SIMULATOR_ROOT": darwin_runtime, "HOME": darwin_data, "CFFIXED_USER_HOME": darwin_data,
        "SIMULATOR_SHARED_RESOURCES_DIRECTORY": darwin_data, "IPHONE_SHARED_RESOURCES_DIRECTORY": darwin_data,
        "TMPDIR": darwin_data + "/tmp/", "SIMULATOR_UDID": udid, "SIMULATOR_ARCHS": "x86_64",
        "SIMULATOR_LOG_ROOT": logs, "SIMULATOR_HOST_HOME": absolute(host_home),
        "XPC_SIMULATOR_LAUNCHD_NAME": label, "LS_ENABLE_BUNDLE_LOCALIZATION_CACHING": "1"}
    for key, value in (("SIMULATOR_FRAMEBUFFER_FRAMEWORK", framebuffer_framework),
                       ("SIMULATOR_HID_SYSTEM_MANAGER", hid_system_manager)):
        if value:
            environment[key] = absolute(value)
    version_path = runtime / "System/Library/CoreServices/SystemVersion.plist"
    if version_path.exists():
        version = plistlib.loads(version_path.read_bytes())
        if "ProductVersion" in version:
            environment["SIMULATOR_RUNTIME_VERSION"] = version["ProductVersion"]
        if "ProductBuildVersion" in version:
            environment["SIMULATOR_RUNTIME_BUILD_VERSION"] = version["ProductBuildVersion"]

    files = {}
    sources = []
    for executable in ("sbin/launchd_sim", "sbin/launchd_sim_trampoline"):
        path = runtime / executable
        if not path.is_file():
            raise ValueError(f"missing actual runtime executable: {path}")
        sources.append({"runtime_path": executable, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    if stage == "ui":
        for label_name in GUI_JOBS:
            path = runtime / "System/Library/LaunchDaemons" / (label_name + ".plist")
            original = path.read_bytes()
            job = plistlib.loads(original)
            if job.get("Label") != label_name:
                raise ValueError(f"unexpected job label: {path}")
            rewritten = copy.deepcopy(job)
            for key in ("Program",):
                if key in rewritten:
                    rewritten[key] = darwin_runtime + absolute(rewritten[key])
            if "ProgramArguments" in rewritten:
                rewritten["ProgramArguments"][0] = darwin_runtime + absolute(rewritten["ProgramArguments"][0])
            rewritten["EnvironmentVariables"] = {**rewritten.get("EnvironmentVariables", {}), **environment}
            files["jobs/" + path.name] = plistlib.dumps(rewritten, sort_keys=False)
            sources.append({"runtime_path": str(path.relative_to(runtime)),
                            "sha256": hashlib.sha256(original).hexdigest(), "label": label_name,
                            "changed_fields": ["Program/ProgramArguments[0] root", "EnvironmentVariables"]})

    bootstrap_path = darwin_configuration + "/launchd_bootstrap.plist"
    # Minimal observed contract. Unknown CoreSimulator Child/ChildDefaults,
    # binpref and checked-allocation values are deliberately not invented.
    bootstrap = {"Bootstrap": {"Self": dict(environment), "Paths": [darwin_configuration + "/jobs"],
                                "SimulatorRuntimeRoot": darwin_runtime}}
    parent_environment = {"HOME": darwin_data, "TMPDIR": environment["TMPDIR"],
                          "XPC_SIMULATOR_LAUNCHD_NAME": label}
    if trace_library:
        parent_environment["DYLD_INSERT_LIBRARIES"] = absolute(trace_library)
    parent_job = {"Label": label, "MachServices": {label: True}, "LaunchOnlyOnce": True,
        "RunAtLoad": True, "ProgramArguments": [darwin_runtime + "/sbin/launchd_sim_trampoline",
                                                  darwin_runtime + "/sbin/launchd_sim", bootstrap_path],
        "EnvironmentVariables": parent_environment, "WorkingDirectory": darwin_data,
        "StandardOutPath": logs + "/launchd_sim.stdout.log", "StandardErrorPath": logs + "/launchd_sim.stderr.log"}
    files["launchd_bootstrap.plist"] = plistlib.dumps(bootstrap, sort_keys=False)
    files["parent-job.plist"] = plistlib.dumps(parent_job, sort_keys=False)
    load = ["docker", "exec", "--env", "DPREFIX=" + prefix, container,
            "darling", "shell", "/bin/launchctl", "load", darwin_configuration + "/parent-job.plist"]
    unload = [*load[:-2], "unload", load[-1]]
    # Actual original config mkdirs /private/var/tmp/<launchd-name>,0700 before
    # reading its plist. The packaged Darling filesystem lacks the parent.
    # These generated commands act only in the explicitly selected prefix;
    # source preparation itself never opens or mutates that running namespace.
    setup = [[*load[:7], "/bin/mkdir", "-p", "/private/var/tmp"],
             [*load[:7], "/bin/chmod", "1777", "/private/var/tmp"]]
    files["start.sh"] = ("#!/bin/sh\nset -eu\n" + "".join(shlex.join(command)+"\n" for command in setup)
                         + "exec " + shlex.join(load) + "\n").encode()
    files["stop.sh"] = ("#!/bin/sh\nset -eu\nexec " + shlex.join(unload) + "\n").encode()
    files["commands.json"] = (json.dumps({"prepare_prefix": setup, "load": load, "unload": unload}, indent=2) + "\n").encode()
    files["environment.json"] = (json.dumps(environment, indent=2) + "\n").encode()
    if previous:
        for name, digest in previous["generated_files"].items():
            path = configuration / name
            if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise ValueError(f"generated file was edited; preserve and review it: {path}")
    for relative in ("tmp", "var/run", "Library/Logs", "Library/Logs/DiagnosticReports",
                     "var/db/com.apple.dt.automationmode", "Containers"):
        (data / relative).mkdir(parents=True, exist_ok=True)
    identity_path.write_text(json.dumps({"tool": TOOL_MARKER, "device_udid": udid}, indent=2) + "\n")
    (configuration / "jobs").mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        path = configuration / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        # launchctl rejects group/world-writable job plists, even when the
        # host's umask normally creates files with mode 0664.
        path.chmod(0o755 if name.endswith(".sh") else 0o644)
    manifest = {"tool": TOOL_MARKER, "device_udid": udid, "stage": stage,
        "runtime_root": str(runtime.resolve()), "darwin_runtime_root": darwin_runtime,
        "data_root": str(data), "darwin_data_root": darwin_data, "prefix": prefix, "container": container,
        "configuration": str(configuration), "parent_service": label, "source_files": sources,
        "generated_files": {name: hashlib.sha256(content).hexdigest() for name, content in files.items()},
        "bootstrap_execution_verified": False, "gui_boot_verified": False,
        "schema_omissions_pending_runtime_evidence": ["Child", "ChildDefaults", "BinaryOrderPreference", "CheckedAllocationsPosixSpawnFlagsGlobal"],
        "remaining_gates": ["Actual trampoline check-in and launchd_sim config parsing",
                            "Simulator data/root filesystem routing", "mobile account resolution for original UI jobs",
                            "Host IOSurface.Remote/framebuffer endpoint registration in simulator namespace"]}
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--darwin-runtime-root", required=True)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--container", default="xsim-native")
    parser.add_argument("--device-udid")
    parser.add_argument("--stage", choices=("bootstrap", "ui"), default="bootstrap")
    parser.add_argument("--host-home", default="/home/sal")
    parser.add_argument("--trace-library", help="Optional host trampoline diagnostic interposer; not inherited in child Self environment")
    parser.add_argument("--framebuffer-framework", help="Supplied platform7 SimFramebuffer binary's absolute Darwin path")
    parser.add_argument("--hid-system-manager", help="Supplied platform7 SimulatorHID binary's absolute Darwin path")
    args = parser.parse_args()
    result = prepare(args.runtime_root, args.output, args.darwin_runtime_root, args.prefix,
                     args.container, args.device_udid, args.stage, args.host_home, args.trace_library,
                     args.framebuffer_framework, args.hid_system_manager)
    print(json.dumps({key: result[key] for key in ("configuration", "data_root", "parent_service", "stage")}, indent=2))


if __name__ == "__main__":
    main()
