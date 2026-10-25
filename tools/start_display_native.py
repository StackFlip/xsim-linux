#!/usr/bin/env python3
"""Start the owned display prefix after its original runtime mount is ready.

The installer must have stopped the preceding server. This tool never stops a
container or server. It checks the complete frozen provider, waits for the
read-only original image before Darling creates its mount namespace, and gives
the server a persistent regular-file stdout/stderr sink.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import stat
import subprocess
import time

from run_simulator_bootstrap import INSTALLED, verify_snapshot

CONTAINER = "xsim-display"
LARGE = Path("/mnt/DATA/xsim-linux-cache")
ORIGINAL = "/ios-mount-root/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/usr/lib/libSystem.B.dylib"
CAPABILITIES = "-all,+chown,+dac_override,+fowner,+fsetid,+kill,+setgid,+setuid,+setpcap,+net_bind_service,+net_raw,+sys_chroot,+sys_ptrace,+sys_admin,+mknod,+audit_write,+setfcap"
DOCKER = ["docker", "exec", "--user", "root", CONTAINER]


def original_mount_ready(mountinfo: str) -> bool:
    for line in mountinfo.splitlines():
        fields = line.split()
        if len(fields) > 6 and fields[4] == "/ios-mount-root":
            return "ro" in fields[5].split(",") and " - fuse " in line
    return False


def owned_path(value: str | Path, label: str) -> Path:
    path = Path(value).resolve()
    parts = path.relative_to(LARGE).parts if path.is_relative_to(LARGE) else ()
    if not parts or not parts[0].startswith("display-"):
        raise ValueError(label + " must be under an owned display directory in the large cache")
    return path


def power_bridge_socket(value: Path) -> Path:
    """Require the owned bridge before server startup publishes its IOKit port."""
    if not value.is_absolute() or value.resolve() != value:
        raise ValueError("IOKit power bridge socket must be an absolute canonical path")
    parts = value.relative_to(LARGE).parts if value.is_relative_to(LARGE) else ()
    if parts and parts[0] == "evidence":
        parts = parts[1:]
    if not parts or not parts[0].startswith("display-"):
        raise ValueError("IOKit power bridge socket must be in a display-owned cache directory")
    if len(os.fsencode(value)) >= 108:
        raise ValueError("IOKit power bridge socket path does not fit sockaddr_un")
    if not stat.S_ISSOCK(value.stat().st_mode):
        raise ValueError("IOKit power bridge socket is not a socket: " + str(value))
    return value


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--provider", type=Path, required=True, help="installed display provider report")
    parser.add_argument("--overlay", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--log", type=Path, required=True, help="persistent server stdout/stderr file in the large cache")
    parser.add_argument("--debug-server", action="store_true")
    parser.add_argument("--iokit-power-bridge", type=Path, help="already listening display-owned logind bridge socket")
    args = parser.parse_args()
    prefix = owned_path(args.prefix, "prefix")
    provider = owned_path(args.provider, "provider")
    overlay = owned_path(args.overlay, "overlay")
    log = owned_path(args.log, "log")
    power_bridge = power_bridge_socket(args.iokit_power_bridge) if args.iokit_power_bridge else None
    evidence = args.evidence.resolve()
    evidence.mkdir(parents=True, exist_ok=True)
    log.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    report = {"tool": "start_display_native", "container": CONTAINER, "prefix": str(prefix),
              "overlay": str(overlay), "log": str(log), "passed": False,
              "runtime_apple_files_modified": False, "simulator_boot_verified": False, "records": []}

    def run(phase: str, command: list[str], bound: float = 20, allowed: tuple[int, ...] = (0,)) -> dict:
        tick = time.monotonic()
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=bound)
            code, out, err = result.returncode, result.stdout, result.stderr
        except subprocess.TimeoutExpired as error:
            code = None
            out = error.stdout.decode(errors="replace") if isinstance(error.stdout, bytes) else error.stdout or ""
            err = error.stderr.decode(errors="replace") if isinstance(error.stderr, bytes) else error.stderr or ""
        record = {"phase": phase, "command": command, "exit_code": code, "stdout": out,
                  "stderr": err, "elapsed_seconds": time.monotonic() - tick}
        report["records"].append(record)
        (evidence / (phase + ".json")).write_text(json.dumps(record, indent=2) + "\n")
        if code not in allowed:
            raise RuntimeError(f"{phase} failed with exit {code}: {err}")
        return record

    def servers(phase: str) -> list[tuple[str, str]]:
        result = run(phase, DOCKER + ["ps", "-eo", "pid,stat,args"])
        found = []
        for line in result["stdout"].splitlines():
            fields = line.split(None, 2)
            if len(fields) == 3 and not fields[1].startswith("Z") and fields[2].startswith("darlingserver "):
                found.append((fields[0], fields[2]))
        return found

    try:
        installed = json.loads(provider.read_text())
        if Path(installed["prefix"]).resolve() != prefix or Path(installed["overlay"]).resolve() != overlay:
            raise ValueError("installed provider report names a different owned prefix or overlay")
        source = Path(installed["coherent_source_snapshot"]).parent
        snapshot = verify_snapshot(source)
        report["provider"] = {"path": str(provider), "sha256": hashlib.sha256(provider.read_bytes()).hexdigest(),
                              "source": str(source), "source_snapshot_sha256": hashlib.sha256((source / "snapshot.json").read_bytes()).hexdigest()}
        names = {**INSTALLED, "host-launchd": "/usr/libexec/darling/sbin/launchd",
                 "libxsim_kernel_sim.dylib": str(overlay / "usr/lib/system/libxsim_kernel.dylib"),
                 "libsystem_sim_kernel.dylib": str(overlay / "usr/lib/system/libsystem_sim_kernel.dylib")}
        expected = {}
        for name, target in names.items():
            digest = installed["files"][name]["sha256"]
            if digest != snapshot["files"][name]:
                raise ValueError("installed report differs from frozen provider: " + name)
            expected[target] = digest
        if servers("servers-before"):
            raise ValueError("owned display server is already running; preserve it or stop it through the installer")
        hashes = run("installed-hashes", DOCKER + ["sha256sum", *expected])
        actual = {line.split(maxsplit=1)[1]: line.split(maxsplit=1)[0] for line in hashes["stdout"].splitlines()}
        if actual != expected:
            raise ValueError("installed provider hashes differ from the frozen source")
        mounts = run("mountinfo-before", DOCKER + ["cat", "/proc/self/mountinfo"])
        if not original_mount_ready(mounts["stdout"]):
            run("mount-original-readonly", ["docker", "exec", "--user", "root", "--env",
                "LD_LIBRARY_PATH=/mnt/DATA/xsim-linux-cache/display-root-runtime-environment-v5/fuse-lib",
                "-d", CONTAINER, str(LARGE / "apfs-fuse/build/apfs-fuse"), "-o", "ro,allow_other",
                "/runtime-image.dmg", "/ios-mount-root"])
        # No Darling invocation may precede both the file and mount checks.
        run("original-file-ready", DOCKER + ["timeout", "30", "sh", "-c",
            "while ! test -r " + shlex.quote(ORIGINAL) + "; do sleep 0.1; done"], 35)
        mounts = run("mountinfo-ready", DOCKER + ["cat", "/proc/self/mountinfo"])
        if not original_mount_ready(mounts["stdout"]):
            raise ValueError("original runtime is not mounted read-only at /ios-mount-root")
        command = ["docker", "exec", "--privileged", "--user", "root", "--env", "DPREFIX=" + str(prefix)]
        if power_bridge is not None:
            command += ["--env", "XSIM_IOKIT_POWER_BRIDGE=" + str(power_bridge)]
        if args.debug_server:
            command += ["--env", "DSERVER_LOG_LEVEL=debug"]
        command += [CONTAINER, "sh", "-c", "ulimit -r 63 && exec setpriv --bounding-set=" +
                    CAPABILITIES + " timeout --kill-after=5 40 darling shell /usr/bin/true > " +
                    shlex.quote(str(log)) + " 2>&1"]
        run("start-smoke", command, 50)
        found = servers("servers-after")
        if len(found) != 1 or not found[0][1].startswith("darlingserver " + str(prefix) + " "):
            raise ValueError("started server identity does not match the owned prefix")
        pid = found[0][0]
        status = run("server-stat", DOCKER + ["cat", "/proc/" + pid + "/stat"])
        report["server"] = {"pid": int(pid), "starttime": status["stdout"].split(") ", 1)[1].split()[19]}
        run("server-status", DOCKER + ["cat", "/proc/" + pid + "/status"])
        sink = run("server-stderr", DOCKER + ["readlink", "/proc/" + pid + "/fd/2"])
        if sink["stdout"].strip() != str(log):
            raise ValueError("server stderr is not the requested persistent regular-file sink")
        run("guest-original-visible", ["docker", "exec", "--user", "root", "--env", "DPREFIX=" + str(prefix),
            CONTAINER, "timeout", "--kill-after=3", "15", "darling", "shell", "/bin/ls", "-l",
            "/Volumes/SystemRoot" + ORIGINAL], 20)
        report["passed"] = True
    except (ValueError, RuntimeError, OSError, KeyError, subprocess.SubprocessError) as error:
        report["failure"] = repr(error)
    finally:
        report["elapsed_seconds"] = time.monotonic() - started
        (evidence / "verification.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({key: value for key, value in report.items() if key != "records"}, indent=2))
    raise SystemExit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
