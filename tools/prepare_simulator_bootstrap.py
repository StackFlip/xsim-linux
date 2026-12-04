#!/usr/bin/env python3
"""Stage an isolated launchd_sim experiment; never load jobs or touch a prefix."""

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import plistlib
import shlex
import uuid

GUI_JOBS = ("com.apple.runningboardd", "com.apple.backboardd", "com.apple.SpringBoard")
TOOL_MARKER = "xsim-linux-isolated-bootstrap-v1"
MEMORY_WARNING_FILE = "var/run/memory_warning_simulation"
LOGGING_DIRECTORIES = ("Library/Preferences/Logging", "Library/Preferences/Logging/Subsystems")
INSTALLD_DIRECTORIES = ("Library/MobileInstallation", "Library/MobileInstallation/BackedUpState",
                       "Library/MobileInstallation/Journal", "Library/MobileInstallation/LaunchServicesOperations",
                       "Library/Caches", "Library/Logs/MobileInstallation")
RUNTIME_JOB_DIRS = ("System/Library/LaunchDaemons", "System/Library/LaunchAngels")


def resolve_runtime_job_plist(runtime_root, label):
    """Resolve an original Apple job plist across LaunchDaemons and LaunchAngels."""
    if not label or "/" in label or not label.startswith("com.apple."):
        raise ValueError(f"expected original Apple job label: {label}")
    root = Path(runtime_root)
    filename = label + ".plist"
    for rel_dir in RUNTIME_JOB_DIRS:
        candidate = root / rel_dir / filename
        if candidate.exists() or candidate.is_symlink():
            return candidate
    return root / RUNTIME_JOB_DIRS[0] / filename


def regenerate_applications_scan(configuration, output, entries, *, directory_bind=None):
    """Bind scanner roots to this composition and seal its runtime app links."""
    configuration, output = Path(configuration), Path(output)
    manifest = json.loads((configuration / "manifest.json").read_text())
    if manifest.get("tool") != TOOL_MARKER or output.exists():
        raise ValueError("expected owned configuration and a new output directory")
    root = manifest["darwin_runtime_root"]

    def rooted(value):
        if isinstance(value, dict):
            return {key: root if key in ("SIMULATOR_ROOT", "IPHONE_SIMULATOR_ROOT")
                    else rooted(item) for key, item in value.items()}
        if isinstance(value, list):
            return [rooted(item) for item in value]
        return value

    files = {}
    for name, digest in manifest["generated_files"].items():
        data = (configuration / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"generated file was edited: {name}")
        if name.endswith(".plist"):
            data = plistlib.dumps(rooted(plistlib.loads(data)), sort_keys=False)
        elif name.endswith(".json"):
            data = (json.dumps(rooted(json.loads(data)), indent=2) + "\n").encode()
        files[name] = data
    for name, data in files.items():
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        path.chmod(0o755 if name.endswith(".sh") else 0o444)
    manifest = rooted(manifest)
    manifest["runtime_applications"] = dict(path=root + "/Applications", kind="directory",
        children={name: entries[name] for name in sorted(entries)})
    if directory_bind is not None:
        if directory_bind.get("kind") != "read-only-directory-bind" or directory_bind.get("options") != ["bind", "ro"]:
            raise ValueError("Applications requires a read-only directory bind")
        manifest["runtime_applications"] = dict(path=root + "/Applications", **directory_bind)
    manifest["generated_files"] = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def regenerate_springboard_service(configuration, output):
    """Append the shipped UI job without changing any existing generated input."""
    return regenerate_runtime_service(configuration, output, "com.apple.SpringBoard")


def regenerate_installd_service(configuration, output):
    """Stage the shipped installation service using the ordinary job conventions."""
    manifest = regenerate_runtime_service(configuration, output, "com.apple.mobile.installd")
    manifest["device_installd_directories"] = list(INSTALLD_DIRECTORIES)
    (Path(output) / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def prepare_installd_directories(data):
    """Create empty Simulator installd paths; no Apple or seeded-state bytes."""
    data = Path(data)
    if data.is_symlink():
        raise ValueError("installd directory preparation requires the owner's data tree")
    for relative in INSTALLD_DIRECTORIES:
        target = data / relative
        if not target.resolve().is_relative_to(data.resolve()):
            raise ValueError("installd path escapes the owned data tree")
        target.mkdir(mode=0o755, parents=True, exist_ok=True)


def regenerate_runtime_service(configuration, output, label, *, original_symlink=False):
    """Append an original job, preserving all existing generated file bytes."""
    import shutil
    configuration, output = Path(configuration), Path(output)
    manifest = json.loads((configuration / "manifest.json").read_text())
    if manifest.get("tool") != TOOL_MARKER or output.exists():
        raise ValueError("expected owned configuration and a new output directory")
    if not label.startswith("com.apple.") or "/" in label:
        raise ValueError("expected original Apple job label")
    name = "jobs/" + label + ".plist"
    if name in manifest["generated_files"]:
        raise ValueError(label + " is already staged")
    for relative, digest in manifest["generated_files"].items():
        if hashlib.sha256((configuration / relative).read_bytes()).hexdigest() != digest:
            raise ValueError(f"generated file was edited: {relative}")
    source = resolve_runtime_job_plist(manifest["runtime_root"], label)
    original = source.read_bytes()
    job = plistlib.loads(original)
    if job.get("Label") != label:
        raise ValueError("unexpected original job label: " + label)
    if original_symlink:
        # launchd_sim applies SimulatorRuntimeRoot and Child itself. Preserve
        # the original feature/variant expressions and every other job byte.
        shutil.copytree(configuration, output, symlinks=True)
        # A relative target retains Darling's /Volumes/SystemRoot escape when
        # the same configuration is opened from inside the Darwin namespace.
        link_target = os.path.relpath(source.absolute(), output / name.rsplit('/', 1)[0])
        (output / name).symlink_to(link_target)
        digest = hashlib.sha256(original).hexdigest()
        manifest["generated_files"][name] = digest
        manifest["source_files"].append(dict(
            runtime_path=str(source.relative_to(manifest["runtime_root"])),
            sha256=digest, label=label, changed_fields=[], symlink=link_target))
        if "receiving_selection" in manifest:
            manifest["receiving_selection"]["labels"].append(label)
        target = output / "manifest.json"
        target.chmod(0o644)
        target.write_text(json.dumps(manifest, indent=2) + "\n")
        return manifest
    job["RootedSimulatorPath"] = True
    if "Program" in job:
        job["Program"] = manifest["darwin_runtime_root"] + absolute(job["Program"])
    if "ProgramArguments" in job:
        job["ProgramArguments"][0] = manifest["darwin_runtime_root"] + absolute(job["ProgramArguments"][0])
    environment = json.loads((configuration / "environment.json").read_text())
    job["EnvironmentVariables"] = {**job.get("EnvironmentVariables", {}), **environment,
        "ACTIVITY_LOG_STDERR": "1", "OBJC_PRINT_EXCEPTIONS": "YES", "OBJC_PRINT_EXCEPTION_THROW": "YES"}
    job["EnvironmentVariables"].pop("OS_ACTIVITY_DT_MODE", None)
    logs = manifest["exception_logging"]["log_directory"]
    for field, suffix in (("StandardOutPath", "stdout"), ("StandardErrorPath", "stderr")):
        job[field] = logs + "/" + label + "." + suffix + ".log"
    data = plistlib.dumps(job, sort_keys=False)
    shutil.copytree(configuration, output)
    path = output / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    manifest["generated_files"][name] = hashlib.sha256(data).hexdigest()
    manifest["source_files"].append(dict(runtime_path=str(source.relative_to(manifest["runtime_root"])),
        sha256=hashlib.sha256(original).hexdigest(), label=label,
        changed_fields=["Program/ProgramArguments[0] root", "RootedSimulatorPath", "EnvironmentVariables",
                        "StandardOutPath", "StandardErrorPath"]))
    if "receiving_selection" in manifest:
        manifest["receiving_selection"]["labels"].append(label)
    manifest["exception_logging"]["labels"] = list(dict.fromkeys(
        manifest["exception_logging"]["labels"] + [label]))
    target = output / "manifest.json"
    target.chmod(0o644)
    target.write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def regenerate_diagnostic_filter_directory(configuration, output):
    """Preserve the composition and record diagnosticd's writable output directory."""
    import shutil
    configuration, output = Path(configuration), Path(output)
    manifest = json.loads((configuration / "manifest.json").read_text())
    if manifest.get("tool") != TOOL_MARKER or output.exists():
        raise ValueError("expected owned configuration and a new output directory")
    for name, digest in manifest["generated_files"].items():
        if hashlib.sha256((configuration / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"generated file was edited: {name}")
    shutil.copytree(configuration, output)
    manifest["device_logging_directories"] = list(LOGGING_DIRECTORIES)
    target = output / "manifest.json"
    target.chmod(0o644)
    target.write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def prepare_logging_directories(data):
    """Create directories only; original diagnosticd owns all filter contents."""
    for relative in LOGGING_DIRECTORIES:
        (Path(data) / relative).mkdir(mode=0o755, parents=True, exist_ok=True)


def regenerate_log_stream_service(configuration, output, prefix, log_directory):
    """Add the runtime's diagnosticd endpoint for libtrace's default stream mask.

    Keep the shipped Mach service, launch conditions and credentials. Only the
    existing simulator rooting, inherited environment and log sinks are applied.
    No provider installation or prefix creation occurs here.
    """
    return regenerate_exception_logging(configuration, output, prefix, log_directory,
                                        added_job_labels=("com.apple.diagnosticd",),
                                        log_all_jobs=True, mirror_os_log=True)


def regenerate_exception_logging(configuration, output, prefix, log_directory, added_job_labels=(),
                                 log_all_jobs=False, mirror_os_log=False, parent_trace_library=None):
    """Regenerate verified, source-owned staging with per-job libobjc diagnostics.

    Preserve the numeric credential wrapper, shared device data and adapter
    selection of a measured configuration. Apple source files are read only.
    Backboardd, SpringBoard and explicitly added original jobs receive the
    documented libobjc switches. Added jobs retain their original service and
    credential declarations and use the verified configuration's environment.
    log_all_jobs also gives every retained staged job its own diagnostics.
    mirror_os_log enables the original libsystem_trace direct stderr
    mirror on every generated job, including the launchd_sim parent.
    parent_trace_library explicitly replaces only the inherited parent interposer
    path. The caller must freeze and verify identical adapter bytes beforehand;
    this generator neither copies nor modifies the adapter.
    """
    configuration, output = Path(configuration), Path(output)
    prefix, log_directory = absolute(prefix), absolute(log_directory)
    manifest = json.loads((configuration / "manifest.json").read_text())
    if manifest.get("tool") != TOOL_MARKER or output.exists():
        raise ValueError("expected owned configuration and a new output directory")
    if parent_trace_library is not None:
        parent_trace_library = absolute(parent_trace_library)
        if ":" in parent_trace_library or "parent-job.plist" not in manifest["generated_files"]:
            raise ValueError("parent trace library requires one path and an existing generated parent job")
    trace_replacement = None
    replacements = ((str(configuration), str(output)),
                    (manifest["prefix"], prefix))

    def repath(value):
        if isinstance(value, str):
            for old, new in replacements:
                value = value.replace(old, new)
            return value
        if isinstance(value, list):
            return [repath(item) for item in value]
        if isinstance(value, dict):
            return {key: repath(item) for key, item in value.items()
                    if key != "OS_ACTIVITY_DT_MODE"}
        return value

    files = {}
    logging_labels = ["com.apple.backboardd", "com.apple.SpringBoard", *added_job_labels]
    if log_all_jobs:
        logging_labels = list(dict.fromkeys([
            name.removeprefix("jobs/").removesuffix(".plist")
            for name in manifest["generated_files"]
            if name.startswith("jobs/") and name.endswith(".plist")
        ] + list(added_job_labels)))
    for name, digest in manifest["generated_files"].items():
        data = (configuration / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"generated file was edited: {name}")
        if name.endswith(".plist"):
            job = repath(plistlib.loads(data))
            if name == "parent-job.plist" and parent_trace_library is not None:
                environment = job.get("EnvironmentVariables", {})
                previous = environment.get("DYLD_INSERT_LIBRARIES")
                if not isinstance(previous, str) or not previous or ":" in previous:
                    raise ValueError("parent trace library requires one inherited parent interposer")
                environment["DYLD_INSERT_LIBRARIES"] = parent_trace_library
                trace_replacement = dict(previous_path=previous, path=parent_trace_library)
            if mirror_os_log and (name.startswith("jobs/") or name == "parent-job.plist"):
                job.setdefault("EnvironmentVariables", {})["ACTIVITY_LOG_STDERR"] = "1"
            if mirror_os_log and name == "launchd_bootstrap.plist":
                for domain in ("Self", "Child"):
                    job["Bootstrap"][domain]["ACTIVITY_LOG_STDERR"] = "1"
            if name in ("jobs/" + label + ".plist" for label in logging_labels):
                job["EnvironmentVariables"].update(OBJC_PRINT_EXCEPTIONS="YES",
                                                    OBJC_PRINT_EXCEPTION_THROW="YES")
                for field, suffix in (("StandardOutPath", "stdout"), ("StandardErrorPath", "stderr")):
                    job[field] = log_directory + "/" + job["Label"] + "." + suffix + ".log"
            data = plistlib.dumps(job, sort_keys=False)
        elif name.endswith(".json"):
            data = (json.dumps(repath(json.loads(data)), indent=2) + "\n").encode()
        else:
            data = repath(data.decode()).encode()
        files[name] = data
    for label in added_job_labels:
        source = resolve_runtime_job_plist(manifest["runtime_root"], label)
        name = "jobs/" + label + ".plist"
        if name in files:
            raise ValueError(f"job already staged: {label}")
        original = source.read_bytes()
        job = repath(plistlib.loads(original))
        if job.get("Label") != label:
            raise ValueError(f"unexpected job label: {source}")
        job["RootedSimulatorPath"] = True
        if "Program" in job:
            job["Program"] = manifest["darwin_runtime_root"] + absolute(job["Program"])
        if "ProgramArguments" in job:
            job["ProgramArguments"][0] = manifest["darwin_runtime_root"] + absolute(job["ProgramArguments"][0])
        job["EnvironmentVariables"] = {**job.get("EnvironmentVariables", {}),
                                       **json.loads(files["environment.json"]),
                                       "OBJC_PRINT_EXCEPTIONS": "YES",
                                       "OBJC_PRINT_EXCEPTION_THROW": "YES"}
        if mirror_os_log:
            job["EnvironmentVariables"]["ACTIVITY_LOG_STDERR"] = "1"
        for field, suffix in (("StandardOutPath", "stdout"), ("StandardErrorPath", "stderr")):
            job[field] = log_directory + "/" + label + "." + suffix + ".log"
        files[name] = plistlib.dumps(job, sort_keys=False)
        manifest["source_files"].append(dict(runtime_path=str(source.relative_to(manifest["runtime_root"])),
            sha256=hashlib.sha256(original).hexdigest(), label=label,
            changed_fields=["Program/ProgramArguments[0] root", "RootedSimulatorPath", "EnvironmentVariables",
                            "StandardOutPath", "StandardErrorPath"]))
    if added_job_labels and "receiving_selection" in manifest:
        manifest["receiving_selection"]["labels"] = list(dict.fromkeys(
            manifest["receiving_selection"]["labels"] + list(added_job_labels)))
    for name, data in files.items():
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        path.chmod(0o755 if name.endswith(".sh") else 0o644)
    manifest = repath(manifest)
    if trace_replacement is not None:
        manifest["parent_trace_library"] = trace_replacement
    manifest["generated_files"] = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    manifest["exception_logging"] = dict(labels=logging_labels,
                                         log_directory=log_directory)
    if mirror_os_log:
        manifest["exception_logging"]["os_log_environment"] = {"ACTIVITY_LOG_STDERR": "1"}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def prepare_device_data(data):
    """Create the device data entries original CoreSimulator creates at device creation.

    -[SimDevice _onBootstrapQueue_eraseContentsAndSettingsUsingInitialDataPath:error:]
    creates the memory-warning file's directory and the empty file with
    open(path, O_WRONLY|O_CREAT, 0644); libdispatch's simulator memory-pressure
    initializer later opens that path with O_EVTONLY and crashes on ENOENT.
    """
    data = Path(data)
    # Re-staging may link another owner's existing device tree. Directory
    # migration belongs to that owner, not to a configuration-only staging call.
    if not data.is_symlink():
        prepare_logging_directories(data)
    for relative in ("tmp", "var/run", "Library/Logs", "Library/Logs/DiagnosticReports",
                     "var/db/com.apple.dt.automationmode", "Containers"):
        (data / relative).mkdir(parents=True, exist_ok=True)
    warning = data / MEMORY_WARNING_FILE
    if not warning.exists():
        warning.touch(mode=0o644)
    return warning


def absolute(value):
    if not value.startswith("/") or ".." in PurePosixPath(value).parts:
        raise ValueError(f"expected absolute normalized Darwin/container path: {value}")
    return value.rstrip("/")


def prepare(runtime, output, darwin_runtime, prefix, container, udid, stage, host_home, trace_library=None,
            framebuffer_framework=None, hid_system_manager=None, device_type_profile=None, device_name=None,
            job_labels=None, container_user=None, configuration_name=None, child_environment=None,
            coresimulator_version=None):
    darwin_runtime, prefix = absolute(darwin_runtime), absolute(prefix)
    if container_user not in (None, "root"):
        raise ValueError("container_user must be root or omitted")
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
    configuration_name = configuration_name or stage
    if not configuration_name or "/" in configuration_name or configuration_name in (".", ".."):
        raise ValueError("configuration_name must be a directory name")
    configuration = output / configuration_name / "configuration"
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
    darwin_configuration = darwin_base + "/" + configuration_name + "/configuration"
    label = "org.xsim.device." + udid + ".launchd_sim"
    logs = darwin_data + "/Library/Logs"
    # Keys and values follow original CoreSimulator: -[SimRuntime environment],
    # -[SimDeviceType environment] and -[SimDevice environment] (see the
    # bootstrap progress note's environment table for the instruction ranges).
    environment = {"DYLD_ROOT_PATH": darwin_runtime, "IPHONE_SIMULATOR_ROOT": darwin_runtime,
        "SIMULATOR_ROOT": darwin_runtime,
        "DYLD_FALLBACK_FRAMEWORK_PATH": darwin_runtime + "/System/Library/Frameworks",
        "DYLD_FALLBACK_LIBRARY_PATH": darwin_runtime + "/usr/lib",
        "PATH": ":".join(darwin_runtime + suffix for suffix in ("/usr/bin", "/bin", "/usr/sbin", "/sbin", "/usr/local/bin")),
        "HOME": darwin_data, "CFFIXED_USER_HOME": darwin_data,
        "SIMULATOR_SHARED_RESOURCES_DIRECTORY": darwin_data, "IPHONE_SHARED_RESOURCES_DIRECTORY": darwin_data,
        "TMPDIR": darwin_data + "/tmp/", "SIMULATOR_UDID": udid, "SIMULATOR_ARCHS": "x86_64",
        "SIMULATOR_LOG_ROOT": logs, "SIMULATOR_HOST_HOME": absolute(host_home),
        "SIMULATOR_MEMORY_WARNINGS": darwin_data + "/" + MEMORY_WARNING_FILE,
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
    if device_type_profile:
        profile_bytes = device_type_profile.read_bytes()
        profile = plistlib.loads(profile_bytes)
        for field, variable in (("mainScreenWidth", "SIMULATOR_MAINSCREEN_WIDTH"),
                                ("mainScreenHeight", "SIMULATOR_MAINSCREEN_HEIGHT"),
                                ("mainScreenScale", "SIMULATOR_MAINSCREEN_SCALE"),
                                ("modelIdentifier", "SIMULATOR_MODEL_IDENTIFIER")):
            if field not in profile:
                raise ValueError(f"device-type profile lacks {field}")
            environment[variable] = str(profile[field])
        # -[SimDeviceType environment] also publishes productClass, the height
        # DPI through "%lf" and the bundle's capabilities.plist path.
        if "productClass" in profile:
            environment["SIMULATOR_PRODUCT_CLASS"] = str(profile["productClass"])
        if "mainScreenHeightDPI" in profile:
            environment["SIMULATOR_MAINSCREEN_PITCH"] = "%f" % float(profile["mainScreenHeightDPI"])
        capabilities = device_type_profile.resolve().with_name("capabilities.plist")
        if capabilities.is_file():
            environment["SIMULATOR_CAPABILITIES"] = "/Volumes/SystemRoot" + str(capabilities)
        if profile.get("supportedFeaturesConditionalOnRuntime", {}).get("com.apple.carplay"):
            # -[SimDevice environment] gates both names on the CarPlay feature.
            extended = darwin_data + "/Library/Application Support/Simulator/extended_display.plist"
            environment["IPHONE_TVOUT_EXTENDED_PROPERTIES"] = extended
            environment["SIMULATOR_EXTENDED_DISPLAY_PROPERTIES"] = extended
        environment.update(profile.get("environment", {}))
        sources.append({"device_type_profile": str(device_type_profile.resolve()),
                        "sha256": hashlib.sha256(profile_bytes).hexdigest()})
    if device_name:
        environment["SIMULATOR_DEVICE_NAME"] = device_name
    if coresimulator_version and device_name and device_type_profile:
        # -[SimDevice environment] format string; NSUUID prints upper case.
        environment["SIMULATOR_VERSION_INFO"] = (
            "CoreSimulator %s - Device: %s (%s) - Runtime: iOS %s (%s) - DeviceType: %s" % (
                coresimulator_version, device_name, udid.upper(),
                environment.get("SIMULATOR_RUNTIME_VERSION", ""),
                environment.get("SIMULATOR_RUNTIME_BUILD_VERSION", ""),
                device_type_profile.resolve().parent.parent.parent.name.removesuffix(".simdevicetype")))
    runtime_environment = dict(environment)
    if child_environment:
        if any(key not in ("DYLD_INSERT_LIBRARIES", "XSIM_RUNTIME_HOST_INIT", "XSIM_IOSURFACE_HOST_BRIDGE",
                           "XSIM_CA_SOFTWARE_RENDERER", "XSIM_METAL_HOST_BRIDGE",
                           "XSIM_METAL_HOST_TARGET_PROG") or not isinstance(value, str)
               for key, value in child_environment.items()):
            raise ValueError("child_environment may select only source-owned runtime adapters")
        runtime_environment.update(child_environment)
    for executable in ("sbin/launchd_sim", "sbin/launchd_sim_trampoline"):
        path = runtime / executable
        if not path.is_file():
            raise ValueError(f"missing actual runtime executable: {path}")
        sources.append({"runtime_path": executable, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    if stage == "ui":
        for label_name in GUI_JOBS if job_labels is None else job_labels:
            path = resolve_runtime_job_plist(runtime, label_name)
            original = path.read_bytes()
            job = plistlib.loads(original)
            if job.get("Label") != label_name:
                raise ValueError(f"unexpected job label: {path}")
            rewritten = copy.deepcopy(job)
            # Original launchd_sim prefixes SimulatorRuntimeRoot unless this
            # flag is true. The executable below already includes that root.
            rewritten["RootedSimulatorPath"] = True
            for key in ("Program",):
                if key in rewritten:
                    rewritten[key] = darwin_runtime + absolute(rewritten[key])
            if "ProgramArguments" in rewritten:
                rewritten["ProgramArguments"][0] = darwin_runtime + absolute(rewritten["ProgramArguments"][0])
            rewritten["EnvironmentVariables"] = {**rewritten.get("EnvironmentVariables", {}), **runtime_environment}
            files["jobs/" + path.name] = plistlib.dumps(rewritten, sort_keys=False)
            sources.append({"runtime_path": str(path.relative_to(runtime)),
                            "sha256": hashlib.sha256(original).hexdigest(), "label": label_name,
                            "changed_fields": ["Program/ProgramArguments[0] root", "RootedSimulatorPath", "EnvironmentVariables"]})

    bootstrap_path = darwin_configuration + "/launchd_bootstrap.plist"
    # Original 26.5 launchd_sim reads Child as a dictionary and installs its
    # entries as the child environment. It reads Self separately for its own
    # environment. ChildDefaults, binpref and checked-allocation values remain
    # omitted until execution requires their precise contracts.
    bootstrap = {"Bootstrap": {"Self": dict(environment), "Child": dict(runtime_environment),
                                "Paths": [darwin_configuration + "/jobs"],
                                "SimulatorRuntimeRoot": darwin_runtime},
                 "LogAllBootstrapErrors": True, "LogToFlatFile": True}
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
    caller = ["docker", "exec"]
    if container_user:
        caller += ["--user", container_user]
    caller += ["--env", "DPREFIX=" + prefix, container, "darling", "shell"]
    privileged = caller if container_user == "root" else [*caller, "sudo"]
    load = [*privileged, "/bin/launchctl", "load", darwin_configuration + "/parent-job.plist"]
    unload = [*load[:-2], "unload", load[-1]]
    # Actual original config mkdirs /private/var/tmp/<launchd-name>,0700 before
    # reading its plist. The packaged Darling filesystem lacks the parent.
    # These generated commands act only in the explicitly selected prefix;
    # source preparation itself never opens or mutates that running namespace.
    setup = [[*caller, "/bin/mkdir", "-p", "/private/var/tmp"],
             [*caller, "/bin/chmod", "1777", "/private/var/tmp"]]
    files["start.sh"] = ("#!/bin/sh\nset -eu\n" + "".join(shlex.join(command)+"\n" for command in setup)
                         + "exec " + shlex.join(load) + "\n").encode()
    files["stop.sh"] = ("#!/bin/sh\nset -eu\nexec " + shlex.join(unload) + "\n").encode()
    files["commands.json"] = (json.dumps({"prepare_prefix": setup, "load": load, "unload": unload}, indent=2) + "\n").encode()
    files["environment.json"] = (json.dumps(runtime_environment, indent=2) + "\n").encode()
    if previous:
        for name, digest in previous["generated_files"].items():
            path = configuration / name
            if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise ValueError(f"generated file was edited; preserve and review it: {path}")
        # An ordered bring-up may select fewer jobs on its next run. Remove only
        # the verified generated entries, never an unmanaged file or directory.
        for name in previous["generated_files"]:
            if name.startswith("jobs/") and name not in files:
                (configuration / name).unlink(missing_ok=True)
    prepare_device_data(data)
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
        "container_user": container_user,
        "configuration": str(configuration), "parent_service": label, "source_files": sources,
        "generated_files": {name: hashlib.sha256(content).hexdigest() for name, content in files.items()},
        "bootstrap_execution_verified": False, "gui_boot_verified": False,
        "schema_omissions_pending_runtime_evidence": ["ChildDefaults", "BinaryOrderPreference", "CheckedAllocationsPosixSpawnFlagsGlobal"],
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
    parser.add_argument("--container-user", choices=("root",),
                        help="Generate actual Linux root docker exec commands with direct launchctl for a root-owned prefix")
    parser.add_argument("--device-udid")
    parser.add_argument("--stage", choices=("bootstrap", "ui"), default="bootstrap")
    parser.add_argument("--host-home", default="/home/sal")
    parser.add_argument("--trace-library", help="Optional host trampoline diagnostic interposer; not inherited in child Self environment")
    parser.add_argument("--framebuffer-framework", help="Supplied platform7 SimFramebuffer binary's absolute Darwin path")
    parser.add_argument("--hid-system-manager", help="Supplied platform7 SimulatorHID framework bundle directory's absolute Darwin path")
    parser.add_argument("--device-type-profile", type=Path, help="Original read-only .simdevicetype Resources/profile.plist")
    parser.add_argument("--device-name", help="Name for the isolated device")
    parser.add_argument("--job", action="append", help="Original LaunchDaemon label to stage; repeat for ordered bring-up")
    parser.add_argument("--coresimulator-version", help="CFBundleVersion of the original CoreSimulator framework for SIMULATOR_VERSION_INFO")
    args = parser.parse_args()
    result = prepare(args.runtime_root, args.output, args.darwin_runtime_root, args.prefix,
                     args.container, args.device_udid, args.stage, args.host_home, args.trace_library,
                     args.framebuffer_framework, args.hid_system_manager, args.device_type_profile,
                     args.device_name, args.job, args.container_user,
                     coresimulator_version=args.coresimulator_version)
    print(json.dumps({key: result[key] for key in ("configuration", "data_root", "parent_service", "stage")}, indent=2))


if __name__ == "__main__":
    main()
