#!/usr/bin/env python3
"""Check a staged bootstrap, or run it with bounded evidence and cleanup.

The default performs read-only checks and writes a launch plan. --execute
loads the staged jobs in xsim-bootstrap only. Process mappings are execution
observations, never proof of daemon main, a SpringBoard frame or input.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import plistlib
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path("/mnt/DATA/xsim-linux-cache")
INSTALLED = {
    "darlingserver": "/usr/bin/darlingserver",
    "dyld": "/usr/libexec/darling/usr/lib/dyld",
    "mldr": "/usr/libexec/darling/usr/libexec/darling/mldr",
    **{name: "/usr/libexec/darling/usr/lib/system/" + name for name in (
        "libsystem_kernel.dylib", "libsystem_pthread.dylib",
        "libsystem_platform.dylib", "libxsim_kernel.dylib")},
}


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def checked_path(root, relative):
    name = PurePosixPath(relative)
    if name.is_absolute() or ".." in name.parts:
        raise ValueError("manifest path escapes its root: " + relative)
    return root / relative


def verify_snapshot(path):
    path = path.resolve()
    manifest_path = path / "snapshot.json"
    if not manifest_path.resolve().is_relative_to(path):
        raise ValueError("snapshot manifest escapes its directory: " + str(path))
    manifest = json.loads(manifest_path.read_text())
    if not isinstance(manifest, dict):
        raise ValueError("snapshot manifest must be an object")
    if manifest.get("runtime_apple_files_modified") is not False:
        raise ValueError("provider must explicitly preserve the Apple runtime")
    if not isinstance(manifest.get("files"), dict) or not manifest["files"]:
        raise ValueError("snapshot files must be a nonempty path-to-SHA256 object")
    for name, expected in manifest["files"].items():
        if not name or name == "." or not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
            raise ValueError("snapshot file requires a relative path and lowercase SHA256: " + name)
        file = checked_path(path, name)
        if not file.resolve().is_relative_to(path):
            raise ValueError("snapshot payload escapes its directory: " + str(file))
        if not file.is_file():
            raise ValueError("snapshot payload must be a regular file: " + str(file))
        if file.stat().st_mode & 0o222:
            raise ValueError("snapshot payload is writable: " + str(file))
        if sha256(file) != expected:
            raise ValueError("snapshot payload hash differs: " + str(file))
    if manifest_path.stat().st_mode & 0o222:
        raise ValueError("snapshot manifest is writable: " + str(path))
    return manifest


def staged_configuration(path):
    path = path.resolve()
    manifest = json.loads((path / "manifest.json").read_text())
    if manifest.get("tool") != "xsim-linux-isolated-bootstrap-v1":
        raise ValueError("configuration was not staged by this repository")
    if manifest["container"] != "xsim-bootstrap" or manifest.get("container_user") != "root":
        raise ValueError("runner requires the bootstrap owner's genuine root container")
    prefix = Path(manifest["prefix"])
    if prefix.parent != CACHE or ".." in prefix.parts or not prefix.name.startswith("bootstrap-"):
        raise ValueError("prefix does not belong to bootstrap")
    if path != Path(manifest["configuration"]).resolve():
        raise ValueError("configuration moved since staging")
    overlay = manifest["darwin_runtime_root"]
    overlay_path = PurePosixPath(overlay.removeprefix("/Volumes/SystemRoot"))
    if overlay_path.parent != CACHE or not overlay_path.name.startswith("bootstrap-"):
        raise ValueError("runtime overlay does not belong to bootstrap")
    for name, expected in manifest["generated_files"].items():
        file = checked_path(path, name)
        if sha256(file) != expected:
            raise ValueError("staged file changed: " + str(file))
        if name.endswith(".plist") and file.stat().st_mode & 0o022:
            raise ValueError("launchctl rejects writable staged plist: " + str(file))
    commands = json.loads((path / "commands.json").read_text())
    for command in [*commands["prepare_prefix"], commands["load"], commands["unload"]]:
        if command[:8] != ["docker", "exec", "--user", "root", "--env", "DPREFIX=" + str(prefix),
                           "xsim-bootstrap", "darling"]:
            raise ValueError("staged command selects a different owner or prefix")
    return manifest, commands


def host_commands(snapshot, manifest, evidence, provenance=None):
    """Reuse the frozen, proven host argv after replacing owner-specific fields."""
    jobs, removals = [], []
    frame = evidence / "frame.sock"
    input_socket = evidence / "input.sock"
    darwin_evidence = "/Volumes/SystemRoot/workspace/" + str(evidence.relative_to(ROOT))
    for example in snapshot["managed_job_commands"]:
        name = example["phase"].removeprefix("submit-")
        original = example["command"]
        shell = original.index("shell")
        arguments = original[shell + 1:]
        label_index = arguments.index("-l") + 1
        old_label = arguments[label_index]
        label = "org.xsim.bootstrap.Managed" + name + "." + evidence.name
        arguments = arguments[:]
        arguments[label_index] = label
        for option in ("-o", "-e"):
            arguments[arguments.index(option) + 1] = darwin_evidence + "/" + name + ".log"
        arguments = [argument.replace("/Volumes/SystemRoot/workspace/.cache/display-managed-v2a-frame.sock",
                                      darwin_evidence + "/frame.sock").replace(
                     "/Volumes/SystemRoot/workspace/.cache/display-managed-v2a-input.sock",
                     darwin_evidence + "/input.sock") for argument in arguments]
        if provenance and name == "SFB":
            listener_positions = [index for index, argument in enumerate(arguments)
                                  if Path(argument).name == "sfb-listener"]
            if len(listener_positions) != 1:
                raise ValueError("frozen SFB command must select exactly one listener")
            arguments[listener_positions[0]] = "/Volumes/SystemRoot" + str(
                Path(provenance["snapshot_directory"]) / "sfb-listener")
            arguments += ["--trace-origin", "1"]
        caller = ["docker", "exec", "--user", "root", "--env", "DPREFIX=" + manifest["prefix"],
                  "xsim-bootstrap", "timeout", "--kill-after=3", "15", "darling", "shell"]
        jobs.append({"label": label, "original_label": old_label, "command": caller + arguments})
        removals.append(caller + [arguments[arguments.index("submit") - 1], "remove", label])
    display_directory = provenance["snapshot_directory"] if provenance else snapshot["snapshot_directory"]
    return jobs, removals, [str(Path(display_directory) / "xsim-display"),
                           "--socket", str(frame), "--input-socket", str(input_socket)]


def bounded_darling(command, seconds):
    """Bound the process inside the owned container, including lost docker clients."""
    index = command.index("darling")
    return command[:index] + ["timeout", "--kill-after=3", str(seconds)] + command[index:]


def child_initializer_command(manifest, environment, evidence, hosts, initializer, launcher):
    """Use original liblaunch_sim spawn/wait and the real staged child label."""
    libraries = ["/Volumes/SystemRoot" + str(hosts / name) for name in (
        "XsimXPCShmemSim.dylib", "XsimIOSurfaceHostSim.dylib", "XsimHIDHostSim.dylib")]
    libraries.append("/Volumes/SystemRoot" + str(initializer / "XsimRuntimeHostInitSim.dylib"))
    child_environment = dict(environment)
    child_environment.update(XPC_SIMULATOR_LAUNCHD_NAME=manifest["parent_service"],
                             XSIM_RUNTIME_HOST_INIT="1", XSIM_IOSURFACE_HOST_BRIDGE="1",
                             DYLD_INSERT_LIBRARIES=":".join(libraries))
    if "SIMULATOR_FRAMEBUFFER_FRAMEWORK" not in child_environment:
        raise ValueError("original child initializer requires the staged Apple framebuffer executable")
    logs = "/Volumes/SystemRoot/workspace/" + str(evidence.relative_to(ROOT))
    return ["docker", "exec", "--user", "root", "--env", "DPREFIX=" + manifest["prefix"],
            "xsim-bootstrap", "timeout", "--kill-after=3", "130", "darling", "shell",
            "/Volumes/SystemRoot" + str(launcher / "bootstrap-runtime-launch"),
            manifest["darwin_runtime_root"] + "/usr/lib/system/host/liblaunch_sim.dylib",
            manifest["parent_service"], manifest["darwin_data_root"],
            logs + "/child.stdout.log", logs + "/child.stderr.log",
            "/xsim/runtime-host-init-probe-sim", "--expect-ready", "--",
            *[key + "=" + value for key, value in sorted(child_environment.items())]]


class Recorder:
    def __init__(self, evidence):
        self.evidence = evidence
        self.records = []
        self._written_count = 0
        self._written_size = None

    def _write_records(self):
        path = self.evidence / "commands.json"
        if self._written_size is not None and len(self.records) == self._written_count + 1:
            try:
                with path.open("r+b") as stream:
                    stream.seek(0, os.SEEK_END)
                    if stream.tell() == self._written_size:
                        stream.seek(-3, os.SEEK_END)
                        if stream.read() == b"\n]\n":
                            # Keep the live JSON array, but serialize only the new record.
                            # Readers already retry JSONDecodeError during writes.
                            tail = "," + json.dumps([self.records[-1]], indent=2)[1:] + "\n"
                            stream.seek(-3, os.SEEK_END)
                            stream.write(tail.encode())
                            self._written_size = stream.tell()
                            self._written_count = len(self.records)
                            return
            except FileNotFoundError:
                pass
        # Cached drivers restore preflight records or append/write records themselves.
        # Rebuild once when the recorder does not own the current file contents.
        self._written_size = path.write_text(json.dumps(self.records, indent=2) + "\n")
        self._written_count = len(self.records)

    def run(self, phase, command, timeout=25):
        started_unix_time = time.time()
        started = time.monotonic()
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
            code, stdout, stderr = result.returncode, result.stdout, result.stderr
        except subprocess.TimeoutExpired as error:
            code = None
            stdout = error.stdout or b""
            stderr = error.stderr or b""
            if isinstance(stdout, bytes):
                stdout = stdout.decode(errors="replace")
            if isinstance(stderr, bytes):
                stderr = stderr.decode(errors="replace")
        record = {"phase": phase, "command": command, "exit_code": code,
                  "stdout": stdout, "stderr": stderr, "elapsed_seconds": time.monotonic() - started,
                  "started_unix_time": started_unix_time, "finished_unix_time": time.time()}
        self.records.append(record)
        self._write_records()
        print(json.dumps({"phase": phase, "exit_code": code, "elapsed_seconds": record["elapsed_seconds"]}), flush=True)
        return record


def container_python(recorder, phase, script, *arguments):
    record = recorder.run(phase, ["docker", "exec", "--user", "root", "xsim-bootstrap",
                                 "python3", "-c", script, *arguments])
    if record["exit_code"] != 0:
        raise RuntimeError(phase + " failed; see commands.json")
    return json.loads(record["stdout"])


PROCESS_SCRIPT = """
import json,pathlib
items=[]
for directory in pathlib.Path('/proc').iterdir():
 if not directory.name.isdigit(): continue
 try:
  command=(directory/'cmdline').read_bytes().replace(b'\\0',b' ').decode(errors='replace')
  status=(directory/'status').read_text()
  maps=(directory/'maps').read_text()
  stat=(directory/'stat').read_text(); starttime=stat[stat.rfind(')')+2:].split()[19]
  executable=pathlib.Path(command.split()[0]).name if command.split() else ''
  if executable in ('darlingserver','iosurface-remote-server','sfb-listener','indigo-input-bridge') or 'RuntimeRoot/' in maps:
   items.append(dict(pid=int(directory.name),starttime=starttime,command=command,status=status,maps=maps))
 except (OSError,ProcessLookupError): pass
print(json.dumps(items))
"""


SERVER_STATE_SCRIPT = """
import json,pathlib,sys
pid=int(sys.argv[1]); expected_starttime=sys.argv[2]; directory=pathlib.Path('/proc')/str(pid)
result={'pid':pid,'expected_starttime':expected_starttime}
try:
 stat=(directory/'stat').read_text(); fields=stat[stat.rfind(')')+2:].split()
 result.update(stat=stat,status=(directory/'status').read_text(),state=fields[0],
               starttime=fields[19],same_identity=fields[19]==expected_starttime)
 if fields[0]=='Z' and result['same_identity']:
  wait_status=int(fields[49]); signal=wait_status&0x7f
  result.update(wait_status=wait_status,termination_signal=signal or None,
                core_bit_set=bool(wait_status&0x80),exit_status=None if signal else wait_status>>8)
except OSError as error:
 result['inspection_error']=str(error)
print(json.dumps(result))
"""


def process_capture(recorder, phase):
    processes = container_python(recorder, phase, PROCESS_SCRIPT)
    (recorder.evidence / (phase + ".json")).write_text(json.dumps(processes, indent=2) + "\n")
    return processes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--provider-snapshot", type=Path, required=True)
    parser.add_argument("--host-snapshot", type=Path, required=True)
    parser.add_argument("--display-provenance-snapshot", type=Path,
                        help="Frozen listener and Qt observer with actual sender audit and payload hashes")
    parser.add_argument("--rendezvous-snapshot", type=Path,
                        help="Frozen bootstrap helper to register actual host rights before deferred UI import")
    parser.add_argument("--canonical-parent-only", action="store_true",
                        help="Register the original canonical parent endpoint after verifying all actual managed services")
    parser.add_argument("--runtime-host-init-snapshot", type=Path,
                        help="Frozen opt-in constructor and original platform-7 initializer diagnostic")
    parser.add_argument("--child-launch-snapshot", type=Path,
                        help="Frozen original liblaunch_sim spawn/wait client; requires canonical rendezvous")
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--large-evidence", action="store_true",
                        help="Store capture files under .cache/large with an evidence-directory symlink")
    parser.add_argument("--observe-seconds", type=int, default=45)
    parser.add_argument("--headless", action="store_true", help="Use Qt's offscreen platform without opening a window")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    started = time.monotonic()
    if not 1 <= args.observe_seconds <= 300:
        parser.error("observe-seconds must be between 1 and 300")
    evidence = args.evidence.absolute()
    if evidence.parent != ROOT / ".cache/evidence" or evidence.exists() or evidence.is_symlink():
        parser.error("evidence must be a new directory directly under .cache/evidence")
    if args.large_evidence:
        storage = (ROOT / ".cache/large" / ("evidence-" + evidence.name)).resolve()
        if storage.exists():
            parser.error("large evidence storage already exists")
        storage.mkdir(parents=True)
        evidence.parent.mkdir(parents=True, exist_ok=True)
        evidence.symlink_to(storage, target_is_directory=True)
    else:
        evidence.mkdir(parents=True)
    recorder = Recorder(evidence)
    report = {"simulator_booted": False, "acceptance_checks_verified": [False] * 4,
              "selected_kevent_engine_verified": False,
              "full_ui_clean_shutdown_verified": False,
              "execution_requested": args.execute, "evidence": str(evidence)}
    loaded, submitted, commands, removals, rendezvous_cleanup = False, [], None, [], None
    viewer_process, viewer_streams, viewer_started = None, [], None
    try:
        provider = verify_snapshot(args.provider_snapshot)
        hosts = verify_snapshot(args.host_snapshot)
        provenance = verify_snapshot(args.display_provenance_snapshot) if args.display_provenance_snapshot else None
        if provenance:
            if not {"sfb-listener", "xsim-display"}.issubset(provenance["files"]):
                raise ValueError("display provenance snapshot lacks the production listener or viewer")
            provenance["snapshot_directory"] = str(args.display_provenance_snapshot.resolve())
            report["display_provenance_snapshot_sha256"] = sha256(args.display_provenance_snapshot / "snapshot.json")
            report["display_provenance_payload_hashes"] = {name: provenance["files"][name]
                                                         for name in ("sfb-listener", "xsim-display")}
        rendezvous = verify_snapshot(args.rendezvous_snapshot) if args.rendezvous_snapshot else None
        if bool(args.runtime_host_init_snapshot) != bool(args.child_launch_snapshot):
            raise ValueError("initializer and child-launch snapshots must be selected together")
        initializer = verify_snapshot(args.runtime_host_init_snapshot) if args.runtime_host_init_snapshot else None
        launcher = verify_snapshot(args.child_launch_snapshot) if args.child_launch_snapshot else None
        if initializer:
            if not rendezvous or not args.canonical_parent_only:
                raise ValueError("original child initialization requires canonical rendezvous")
            if not {"XsimRuntimeHostInitSim.dylib", "runtime-host-init-probe-sim"}.issubset(initializer["files"]):
                raise ValueError("initializer snapshot lacks the constructor or platform-7 diagnostic")
            if "bootstrap-runtime-launch" not in launcher["files"]:
                raise ValueError("child-launch snapshot lacks the original spawn/wait client")
            for name in ("XsimXPCShmemSim.dylib", "XsimIOSurfaceHostSim.dylib", "XsimHIDHostSim.dylib"):
                if name not in hosts["files"]:
                    raise ValueError("host snapshot lacks the required original-child adapter: " + name)
            if launcher.get("original_client_sha256") != rendezvous["original_client_sha256"]:
                raise ValueError("child launcher and rendezvous select different original Apple clients")
            report.update(runtime_host_init_snapshot_sha256=sha256(args.runtime_host_init_snapshot / "snapshot.json"),
                          child_launch_snapshot_sha256=sha256(args.child_launch_snapshot / "snapshot.json"),
                          positive_original_child_initializer_verified=False)
        hosts["snapshot_directory"] = str(args.host_snapshot.resolve())
        manifest, commands = staged_configuration(args.configuration)
        report.update(provider_snapshot_sha256=sha256(args.provider_snapshot / "snapshot.json"),
                      host_snapshot_sha256=sha256(args.host_snapshot / "snapshot.json"),
                      prefix=manifest["prefix"], configuration_sha256=sha256(args.configuration / "manifest.json"))
        overlay = manifest["darwin_runtime_root"].removeprefix("/Volumes/SystemRoot")
        from prepare_bootstrap_provider import host_launchd_payload
        expected = {path: provider["files"][name] for name, path in INSTALLED.items()}
        if host_launchd_payload(args.provider_snapshot, provider):
            expected["/usr/libexec/darling/sbin/launchd"] = provider["files"]["host-launchd"]
        expected[overlay + "/usr/lib/system/libxsim_kernel.dylib"] = provider["files"]["libxsim_kernel_sim.dylib"]
        expected[overlay + "/usr/lib/system/libsystem_sim_kernel.dylib"] = provider["files"]["libsystem_sim_kernel.dylib"]
        if rendezvous:
            expected[overlay + "/usr/lib/system/host/liblaunch_sim.dylib"] = rendezvous["original_client_sha256"]
            report["rendezvous_snapshot_sha256"] = sha256(args.rendezvous_snapshot / "snapshot.json")
        if initializer:
            expected[overlay + "/xsim/runtime-host-init-probe-sim"] = initializer["files"]["runtime-host-init-probe-sim"]
        originals = {entry["runtime_path"]: entry["sha256"] for entry in manifest["source_files"] if "runtime_path" in entry}
        runtime = Path(manifest["runtime_root"])
        if rendezvous:
            originals["usr/lib/system/host/liblaunch_sim.dylib"] = rendezvous["original_client_sha256"]
        for job_path in (args.configuration / "jobs").glob("*.plist"):
            job = plistlib.loads(job_path.read_bytes())
            executable = job.get("Program") or job["ProgramArguments"][0]
            if not executable.startswith(manifest["darwin_runtime_root"] + "/"):
                raise ValueError("staged job does not use the original runtime root")
            relative = executable.removeprefix(manifest["darwin_runtime_root"] + "/")
            originals[relative] = sha256(runtime / relative)
        for name in ("usr/libexec/xpcproxy_sim", "usr/lib/dyld_sim", "usr/lib/system/libdispatch.dylib",
                     "usr/lib/system/libxpc.dylib"):
            originals[name] = sha256(runtime / name)
        for name, digest in originals.items():
            if sha256(runtime / name) != digest:
                raise ValueError("original source changed since staging: " + name)
            expected[overlay + "/" + name] = digest
        actual = container_python(recorder, "installed-provider-and-apple-hashes", """
import hashlib,json,pathlib,sys
expected=json.loads(sys.argv[1]); actual={}
for name in expected:
 with pathlib.Path(name).open('rb') as f: actual[name]=hashlib.file_digest(f,'sha256').hexdigest()
print(json.dumps(actual))
""", json.dumps(expected))
        for path, digest in expected.items():
            if actual[path] != digest:
                raise ValueError("installed provider or original image differs: " + path)
        report["original_apple_images_sha256"] = originals
        report["installed_provider_matches_snapshot"] = True
        before = process_capture(recorder, "processes-before")
        servers = [process for process in before if process["command"].startswith("darlingserver ")]
        if len(servers) != 1 or servers[0]["command"].split()[1] != manifest["prefix"]:
            raise ValueError("expected exactly one live server using the bootstrap prefix")
        if any("RuntimeRoot/" in process["maps"] for process in before):
            raise ValueError("an original runtime process is already active; preserve that run")
        if any(Path(process["command"].split()[0]).name in (
                "iosurface-remote-server", "sfb-listener", "indigo-input-bridge") for process in before):
            raise ValueError("managed display hosts are already active; preserve their namespace")
        jobs, removals, viewer = host_commands(hosts, manifest, evidence, provenance)
        viewer += ["--report", str(evidence / "frame.json"), "--save-frame", str(evidence / "frame.png"),
                   "--timeout", str(args.observe_seconds + 120)]
        load_command = bounded_darling(commands["load"], 120)
        unload_command = bounded_darling(commands["unload"], 120)
        plan = {"prepare_prefix": [bounded_darling(command, 20) for command in commands["prepare_prefix"]], "submit_hosts": jobs,
                "load_original_bootstrap": load_command, "unload_original_bootstrap": unload_command,
                "remove_hosts": removals, "qt_viewer_command": viewer, "observe_seconds": args.observe_seconds,
                "limitations": "Mappings do not prove main entry. Window, original screen and input evidence require observation."}
        if rendezvous:
            helper = "/Volumes/SystemRoot" + str(args.rendezvous_snapshot.resolve() / "bootstrap-host-rendezvous")
            caller = ["docker", "exec", "--user", "root", "--env", "DPREFIX=" + manifest["prefix"],
                      "xsim-bootstrap", "timeout", "--kill-after=3", "130", "darling", "shell", helper]
            client = manifest["darwin_runtime_root"] + "/usr/lib/system/host/liblaunch_sim.dylib"
            register_mode = "register-parent" if args.canonical_parent_only else "register"
            unregister_mode = "unregister-parent" if args.canonical_parent_only else "unregister"
            plan["register_original_host_endpoints"] = caller + [register_mode, client, manifest["parent_service"]]
            plan["unregister_original_host_endpoints"] = caller + [unregister_mode, client, manifest["parent_service"]]
            report["original_endpoint_scope"] = "canonical-parent" if args.canonical_parent_only else "canonical-parent-and-three-child-aliases"
            if any(source.get("label") in ("com.apple.backboardd", "com.apple.SpringBoard") for source in manifest["source_files"]):
                raise ValueError("original UI jobs must remain deferred until host rendezvous succeeds")
        if initializer:
            environment = json.loads((args.configuration / "environment.json").read_text())
            plan["launch_original_child_initializer"] = child_initializer_command(manifest, environment, evidence,
                args.host_snapshot.resolve(), args.runtime_host_init_snapshot.resolve(), args.child_launch_snapshot.resolve())
        (evidence / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
        report["preflight_passed"] = True
        if args.execute:
            viewer_started = time.monotonic()
            viewer_streams = [(evidence / name).open("w") for name in ("qt.stdout.log", "qt.stderr.log")]
            viewer_environment = dict(os.environ, QT_QPA_PLATFORM="offscreen") if args.headless else None
            viewer_process = subprocess.Popen(viewer, stdout=viewer_streams[0], stderr=viewer_streams[1], env=viewer_environment)
            report["qt_viewer"] = {"command": viewer, "pid": viewer_process.pid,
                                   "environment": {key: (viewer_environment or os.environ).get(key) for key in (
                                       "DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "QT_QPA_PLATFORM")},
                                   "original_ios_screen_verified": False}
            deadline = time.monotonic() + 10
            while not (evidence / "frame.sock").exists():
                if viewer_process.poll() is not None:
                    raise RuntimeError("Qt viewer exited before opening its socket; see qt.stderr.log")
                if time.monotonic() >= deadline:
                    raise RuntimeError("Qt viewer did not open its socket within 10 seconds")
                time.sleep(0.1)
            report["qt_viewer"]["frame_socket_ready"] = True
            for command in plan["prepare_prefix"]:
                if recorder.run("prepare-prefix", command)["exit_code"] != 0:
                    raise RuntimeError("prefix preparation failed")
            for job, remove in zip(jobs, removals):
                submitted.append(remove)
                if recorder.run("submit-" + job["label"], job["command"])["exit_code"] != 0:
                    raise RuntimeError("managed host submission failed")
            loaded = True
            if recorder.run("load-original-bootstrap", load_command, timeout=130)["exit_code"] != 0:
                raise RuntimeError("original bootstrap load failed")
            if rendezvous:
                rendezvous_cleanup = plan["unregister_original_host_endpoints"]
                if recorder.run("register-original-host-endpoints", plan["register_original_host_endpoints"], timeout=140)["exit_code"] != 0:
                    raise RuntimeError("original host endpoint rendezvous failed")
                report["original_host_endpoint_registration_completed"] = True
                report["original_child_libxpc_host_lookup_verified"] = False
            if initializer:
                record = recorder.run("launch-original-child-initializer", plan["launch_original_child_initializer"], timeout=140)
                child_logs = container_python(recorder, "original-child-initializer-logs", """
import json,pathlib,sys
print(json.dumps({name:pathlib.Path(name).read_text(errors='replace') if pathlib.Path(name).exists() else None
                 for name in sys.argv[1:]}))
""", *["/workspace/" + str(evidence.relative_to(ROOT)) + "/child." + stream + ".log"
       for stream in ("stdout", "stderr")])
                report["original_child_initializer_logs"] = child_logs
                output = "\n".join(value for value in child_logs.values() if value)
                spawn = re.search(r"Original launch_sim_spawn result=0 actual_child_pid=([1-9][0-9]*)", record["stdout"])
                waited = re.search(r"Original launch_sim_waitpid result=0 actual_child_pid=([1-9][0-9]*) wait_status=0", record["stdout"])
                ready = "Runtime host initializer diagnostic entered main: ready_mask=7 result=0" in output
                passed = bool(record["exit_code"] == 0 and spawn and waited and spawn[1] == waited[1] and ready)
                report["positive_original_child_initializer_verified"] = passed
                report["original_child_libxpc_host_lookup_verified"] = passed
                if not passed:
                    raise RuntimeError("original child initializer did not prove readiness and clean wait; see commands.json")
            deadline = time.monotonic() + args.observe_seconds
            sample = 0
            while time.monotonic() < deadline:
                process_capture(recorder, "processes-observed-" + str(sample))
                sample += 1
                time.sleep(min(1, max(0, deadline - time.monotonic())))
            log_paths = [str(Path(manifest["prefix"]) / "private/var/tmp" / manifest["parent_service"] / "launchd.log")]
            log_paths += [str(Path(manifest["data_root"]) / "Library/Logs" / name) for name in (
                "launchd_sim.stdout.log", "launchd_sim.stderr.log")]
            report["logs"] = container_python(recorder, "original-bootstrap-logs", """
import json,pathlib,sys
items={}
for name in json.loads(sys.argv[1]):
 try: items[name]=pathlib.Path(name).read_text(errors='replace')
 except OSError as e: items[name]=str(e)
print(json.dumps(items))
""", json.dumps(log_paths))
    except (ValueError, KeyError, OSError, RuntimeError) as error:
        report["error"] = str(error)
    finally:
        if rendezvous_cleanup:
            record = recorder.run("unregister-original-host-endpoints", rendezvous_cleanup, timeout=140)
            report["original_host_endpoint_unregistration_completed"] = record["exit_code"] == 0
        if loaded:
            record = recorder.run("unload-original-bootstrap", unload_command, timeout=130)
            report["original_bootstrap_unload_completed"] = record["exit_code"] == 0
        for command in reversed(submitted):
            recorder.run("remove-managed-host", command)
        if viewer_process:
            if viewer_process.poll() is None:
                viewer_process.terminate()
                try:
                    viewer_process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    viewer_process.kill()
                    viewer_process.wait(timeout=5)
                    report["qt_viewer"]["cleanup_required_sigkill"] = True
            for stream in viewer_streams:
                stream.close()
            report["qt_viewer"].update(exit_code=viewer_process.returncode,
                elapsed_seconds=time.monotonic() - viewer_started,
                stdout=(evidence / "qt.stdout.log").read_text(errors="replace"),
                stderr=(evidence / "qt.stderr.log").read_text(errors="replace"), reaped=True)
        if loaded or submitted:
            try:
                after = process_capture(recorder, "processes-after-cleanup")
                report["original_processes_remaining"] = [item["pid"] for item in after if "RuntimeRoot/" in item["maps"]]
                report["managed_hosts_remaining"] = [item["pid"] for item in after if
                    Path(item["command"].split()[0]).name in ("iosurface-remote-server", "sfb-listener", "indigo-input-bridge")]
                report["same_server_survives"] = any(item["pid"] == servers[0]["pid"] and
                    item["starttime"] == servers[0]["starttime"] for item in after)
                report["original_server_after_cleanup"] = container_python(recorder,
                    "original-server-after-cleanup", SERVER_STATE_SCRIPT,
                    str(servers[0]["pid"]), servers[0]["starttime"])
                report["original_on_demand_cleanup_completed"] = (
                    report.get("original_bootstrap_unload_completed") is True and
                    not report["original_processes_remaining"] and not report["managed_hosts_remaining"] and
                    report.get("original_host_endpoint_unregistration_completed", True) and
                    report["same_server_survives"] and report.get("qt_viewer", {}).get("reaped", False))
            except RuntimeError as error:
                report["cleanup_inspection_error"] = str(error)
        exit_code = 1 if ("error" in report or report.get("original_processes_remaining") or
                          report.get("managed_hosts_remaining") or
                          report.get("original_bootstrap_unload_completed") is False or
                          report.get("original_host_endpoint_unregistration_completed") is False or
                          report.get("same_server_survives") is False) else 0
        report.update(command=[sys.executable, *sys.argv], exit_code=exit_code,
                      elapsed_seconds=time.monotonic() - started)
        (evidence / "verification.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
