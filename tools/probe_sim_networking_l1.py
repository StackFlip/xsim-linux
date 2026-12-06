#!/usr/bin/env python3
"""Build and run the Layer 1 iOS Simulator networking verification probe."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT / "native/sim_networking_l1_probe.c"
DEFAULT_CONTAINER = "xsim-clean-metal-step2"
DEFAULT_TREE = Path("/mnt/DATA/xsim-linux-cache/w627a-boot-r3")
DEFAULT_BUILD = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_27a/b-fix")
DEFAULT_EVIDENCE = ROOT / ".cache/evidence/metal/20261206-wave6_27a-kernel-networking/l1-probe"

_CHECK_NAMES = (
    "getifaddrs",
    "ioctl",
    "pf_route",
    "sockopt",
    "connectx",
    "nw_path",
    "sc_reachability",
)

_CAP_BOUNDING_SET = (
    "-all,+chown,+dac_override,+fowner,+fsetid,+kill,+setgid,+setuid,+setpcap,"
    "+net_bind_service,+net_raw,+sys_chroot,+sys_ptrace,+sys_admin,+mknod,"
    "+audit_write,+setfcap"
)

_CONTAINER_RUNNER_SCRIPT = (
    "import ctypes, json, os, resource, signal, subprocess, sys, time\n"
    "from pathlib import Path\n"
    f"CAP_BOUNDING_SET = {_CAP_BOUNDING_SET!r}\n"
    """
prefix = Path(sys.argv[1])
boot_timeout = int(sys.argv[2])
probe_timeout = int(sys.argv[3])
stdout_file = Path(sys.argv[4])
stderr_file = Path(sys.argv[5])
probe_argv = json.loads(sys.argv[6])

removed_stale = []
init_pid_file = prefix / ".init.pid"
if init_pid_file.is_file():
    raw_pid = init_pid_file.read_text(encoding="utf-8", errors="replace").strip()
    if raw_pid.isdigit():
        pid = int(raw_pid)
        stat_path = Path("/proc") / str(pid) / "stat"
        if stat_path.exists():
            try:
                state = stat_path.read_text(errors="replace").rsplit(")", 1)[1].split()[0]
                cmdline = (Path("/proc") / str(pid) / "cmdline").read_bytes()
            except (FileNotFoundError, ProcessLookupError, IndexError):
                state = "Z"
                cmdline = b""
            if state != "Z" and b"darlingserver" in cmdline:
                raise RuntimeError(f"Refusing to clobber live darlingserver PID {pid} for {prefix}")

def unlink_prefix_runtime_files(record=False):
    for p in [*sorted(prefix.glob(".init.pid*")), prefix / ".darlingserver.sock"]:
        try:
            if p.exists() or p.is_symlink():
                p.unlink()
                if record:
                    removed_stale.append(str(p))
        except FileNotFoundError:
            pass

unlink_prefix_runtime_files(record=True)

libc = ctypes.CDLL(None, use_errno=True)
if libc.prctl(36, 1, 0, 0, 0) != 0:
    raise OSError(ctypes.get_errno(), "PR_SET_CHILD_SUBREAPER")
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
resource.setrlimit(resource.RLIMIT_RTPRIO, (63, 63))
cur_nofile, hard_nofile = resource.getrlimit(resource.RLIMIT_NOFILE)
if hard_nofile == resource.RLIM_INFINITY:
    new_nofile = max(cur_nofile, 16384)
else:
    new_nofile = min(hard_nofile, max(cur_nofile, 16384))
if new_nofile != cur_nofile:
    resource.setrlimit(resource.RLIMIT_NOFILE, (new_nofile, hard_nofile))

env = dict(os.environ)
env["DPREFIX"] = str(prefix)
env["DSERVER_LOG_LEVEL"] = "warning"

boot_rc = None
boot_stdout = ""
boot_stderr = ""
probe_rc = 1
shutdown_after = {"returncode": None, "stdout": "", "stderr": ""}
reaped_count = 0
echild = False

def drain():
    global reaped_count
    while True:
        try:
            wpid, _ = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            return True
        if wpid == 0:
            return False
        reaped_count += 1

def signal_children(sig):
    self_pid = os.getpid()
    rows = {}
    for p in Path("/proc").iterdir():
        if not p.name.isdigit():
            continue
        try:
            fields = (p / "stat").read_text(errors="replace").rsplit(")", 1)[1].split()
            rows[int(p.name)] = (int(fields[1]), fields[0])
        except (FileNotFoundError, ProcessLookupError, IndexError, ValueError):
            continue
    selected = {self_pid}
    while True:
        before = len(selected)
        selected |= {cpid for cpid, (ppid, _) in rows.items() if ppid in selected}
        if len(selected) == before:
            break
    for cpid in sorted(selected - {self_pid}, reverse=True):
        if rows.get(cpid, (0, "Z"))[1] != "Z":
            try:
                os.kill(cpid, sig)
            except (ProcessLookupError, PermissionError):
                pass

try:
    boot = subprocess.run(
        [
            "setpriv",
            f"--bounding-set={CAP_BOUNDING_SET}",
            "timeout",
            "--kill-after=5",
            str(boot_timeout),
            "darling",
            "shell",
            "/usr/bin/true",
        ],
        env=env,
        capture_output=True,
        text=True,
    )
    boot_rc = boot.returncode
    boot_stdout = boot.stdout
    boot_stderr = boot.stderr
    if boot.returncode != 0:
        stdout_file.write_text(boot.stdout, encoding="utf-8")
        stderr_file.write_text(boot.stderr, encoding="utf-8")
        probe_rc = boot.returncode
    else:
        probe = subprocess.run(
            ["timeout", "--kill-after=5", str(probe_timeout), "darling", "shell", *probe_argv],
            env=env,
            capture_output=True,
            text=True,
        )
        stdout_file.write_text(probe.stdout, encoding="utf-8")
        stderr_file.write_text(probe.stderr, encoding="utf-8")
        probe_rc = probe.returncode
finally:
    shut = subprocess.run(
        ["timeout", "--kill-after=3", "15", "darling", "shutdown"],
        env=env,
        capture_output=True,
        text=True,
    )
    shutdown_after = {"returncode": shut.returncode, "stdout": shut.stdout, "stderr": shut.stderr}
    echild = drain()
    if not echild:
        signal_children(signal.SIGTERM)
        deadline = time.monotonic() + 1.5
        while not echild and time.monotonic() < deadline:
            time.sleep(0.02)
            echild = drain()
    if not echild:
        signal_children(signal.SIGKILL)
        deadline = time.monotonic() + 2.5
        while not echild and time.monotonic() < deadline:
            time.sleep(0.02)
            echild = drain()
    if echild:
        unlink_prefix_runtime_files(record=False)

print(
    json.dumps(
        {
            "removed_stale": removed_stale,
            "boot_returncode": boot_rc,
            "boot_stdout": boot_stdout,
            "boot_stderr": boot_stderr,
            "probe_returncode": probe_rc,
            "shutdown_after": shutdown_after,
            "reaped_count": reaped_count,
            "echild": echild,
        }
    )
)
"""
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def build_probe(destination: Path, source: Path = DEFAULT_SOURCE) -> dict:
    """Compile the freestanding x86_64 iOS 26.5 Simulator Mach-O probe (platform 7)."""
    destination = Path(destination)
    source = Path(source)
    if not source.is_file():
        raise FileNotFoundError(f"Missing probe source: {source}")
    destination.mkdir(parents=True, exist_ok=True)
    stem = "sim_networking_l1_probe"
    obj = destination / f"{stem}.o"
    tbd = destination / f"{stem}.tbd"
    output = destination / stem

    compile_cmd = [
        "clang-19",
        "--target=x86_64-apple-ios26.5-simulator",
        "-ffreestanding",
        "-std=c11",
        "-O2",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-fno-stack-protector",
        "-c",
        str(source),
        "-o",
        str(obj),
    ]
    subprocess.run(compile_cmd, check=True)

    symbols = subprocess.check_output(
        ["llvm-nm-19", "--undefined-only", "--just-symbol-name", str(obj)],
        text=True,
    ).splitlines()
    tbd.write_text(
        "--- !tapi-tbd\n"
        "tbd-version: 4\n"
        "targets: [ x86_64-ios-simulator ]\n"
        "install-name: /usr/lib/libSystem.B.dylib\n"
        "exports:\n"
        "  - targets: [ x86_64-ios-simulator ]\n"
        f"    symbols: [ {', '.join(symbols)} ]\n"
        "...\n",
        encoding="utf-8",
    )
    link_cmd = [
        "ld64.lld",
        "-arch",
        "x86_64",
        "-platform_version",
        "ios-simulator",
        "26.5",
        "26.5",
        str(tbd),
        str(obj),
        "-o",
        str(output),
    ]
    subprocess.run(link_cmd, check=True)
    output.chmod(0o755)

    report = {
        "commands": [compile_cmd, link_cmd],
        "source": str(source.resolve()),
        "source_sha256": sha256_file(source),
        "executable": str(output.resolve()),
        "sha256": sha256_file(output),
        "platform": 7,
        "undefined_symbols": symbols,
    }
    (destination / f"{stem}.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def parse_probe_output(stdout_text: str) -> dict:
    """Parse structured `CHECK <name> <PASS|FAIL|INFO> ...` output lines."""
    checks: dict[str, dict[str, str]] = {}
    failed_checks: list[str] = []
    for raw in stdout_text.splitlines():
        line = raw.strip()
        if not line.startswith("CHECK "):
            continue
        parts = line.split(None, 3)
        if len(parts) < 3:
            continue
        name = parts[1]
        status = parts[2]
        details = parts[3] if len(parts) > 3 else ""
        checks[name] = {"status": status, "details": details, "line": line}
        if status == "FAIL":
            failed_checks.append(name)

    required = [n for n in _CHECK_NAMES if n != "sc_reachability"]
    missing = [n for n in required if n not in checks]
    nw = checks.get("nw_path", {})
    nw_ok = nw.get("status") == "PASS" and "status=1" in nw.get("details", "")
    return {
        "checks": checks,
        "failed_checks": failed_checks,
        "missing_required_checks": missing,
        "nw_path_satisfied": nw_ok,
        "all_required_passed": not failed_checks and not missing and nw_ok,
    }


def verify_installed_bundle(
    tree: Path,
    build: Path,
    *,
    container: str = DEFAULT_CONTAINER,
) -> dict:
    """Verify boot tree receiving.json and live container kernel provider SHAs match frozen b-fix."""
    tree = Path(tree)
    build = Path(build)
    snap_path = build / "provider/snapshot.json"
    if not snap_path.is_file():
        raise FileNotFoundError(f"Missing provider snapshot: {snap_path}")
    snap_sha = sha256_file(snap_path)
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    snap_files = snap.get("files") if isinstance(snap, dict) else None
    if not isinstance(snap_files, dict):
        raise ValueError(f"Invalid snapshot.json schema: {snap_path}")

    recv_path = tree / "receiving.json"
    if not recv_path.is_file():
        raise FileNotFoundError(f"Missing boot tree receiving.json: {recv_path}")
    recv = json.loads(recv_path.read_text(encoding="utf-8"))
    if recv.get("provider_sha256") != snap_sha:
        raise ValueError(
            f"Tree provider_sha256 mismatch ({recv.get('provider_sha256')!r} != {snap_sha!r})"
        )

    targets = {
        "darlingserver": "/usr/bin/darlingserver",
        "dyld": "/usr/libexec/darling/usr/lib/dyld",
        "mldr": "/usr/libexec/darling/usr/libexec/darling/mldr",
        "libsystem_kernel.dylib": "/usr/libexec/darling/usr/lib/system/libsystem_kernel.dylib",
    }
    paths = [targets[k] for k in targets]
    res = subprocess.run(
        ["docker", "exec", "--user", "root", container, "sha256sum", *paths],
        capture_output=True,
        text=True,
        check=True,
    )
    observed: dict[str, str] = {}
    for line in res.stdout.splitlines():
        if not line.strip():
            continue
        digest, fpath = line.split(None, 1)
        observed[fpath.strip()] = digest.strip()

    for name, cpath in targets.items():
        want = snap_files.get(name)
        got = observed.get(cpath)
        if not want or got != want:
            raise ValueError(
                f"Container provider SHA mismatch for {name} ({cpath}): got={got!r}, want={want!r}"
            )

    return {
        "provider_snapshot_sha256": snap_sha,
        "verified_paths": {name: observed[cpath] for name, cpath in targets.items()},
    }


def run_probe(
    *,
    tree: Path = DEFAULT_TREE,
    build: Path = DEFAULT_BUILD,
    evidence_dir: Path = DEFAULT_EVIDENCE,
    container: str = DEFAULT_CONTAINER,
    timeout_seconds: int = 60,
) -> dict:
    """Build probe, verify provider SHAs, run inside Darling Simulator environment, and record evidence."""
    tree = Path(tree)
    build = Path(build)
    evidence_dir = Path(evidence_dir)
    evidence_dir.mkdir(parents=True, exist_ok=True)

    subprocess.run(["python3", str(ROOT / "tools/disk_floor.py")], check=True)
    build_info = build_probe(evidence_dir / "build")
    provider_info = verify_installed_bundle(tree, build, container=container)

    prefix = tree / "prefix"
    overlay = tree / "overlay"
    home = tree / "device/data"
    tmp_dir = home / "tmp"
    if not prefix.is_dir() or not overlay.is_dir() or not home.is_dir():
        raise FileNotFoundError(f"Expected initialized tree with prefix/overlay/device/data at {tree}")
    tmp_dir.mkdir(parents=True, exist_ok=True)

    staged_bin = tmp_dir / "sim_networking_l1_probe"
    shutil.copyfile(build_info["executable"], staged_bin)
    staged_bin.chmod(0o755)

    tmp_stdout = tmp_dir / "sim_networking_l1_probe.stdout"
    tmp_stderr = tmp_dir / "sim_networking_l1_probe.stderr"
    for p in (tmp_stdout, tmp_stderr):
        p.unlink(missing_ok=True)

    guest_overlay = "/Volumes/SystemRoot" + str(overlay.resolve())
    guest_home = "/Volumes/SystemRoot" + str(home.resolve())
    guest_bin = "/Volumes/SystemRoot" + str(staged_bin.resolve())

    probe_argv = [
        "/usr/bin/env",
        f"DYLD_ROOT_PATH={guest_overlay}",
        f"IPHONE_SIMULATOR_ROOT={guest_overlay}",
        f"SIMULATOR_ROOT={guest_overlay}",
        f"HOME={guest_home}",
        f"CFFIXED_USER_HOME={guest_home}",
        f"SIMULATOR_SHARED_RESOURCES_DIRECTORY={guest_home}",
        f"IPHONE_SHARED_RESOURCES_DIRECTORY={guest_home}",
        f"TMPDIR={guest_home}/tmp/",
        guest_bin,
    ]
    cmd = [
        "docker",
        "exec",
        "--privileged",
        "--user",
        "root",
        container,
        "python3",
        "-c",
        _CONTAINER_RUNNER_SCRIPT,
        str(prefix),
        "40",
        str(timeout_seconds),
        str(tmp_stdout),
        str(tmp_stderr),
        json.dumps(probe_argv),
    ]

    started = time.monotonic()
    proc = subprocess.run(cmd, capture_output=True, text=True)
    elapsed = round(time.monotonic() - started, 3)

    runner: dict[str, object]
    try:
        runner = json.loads(proc.stdout.strip().splitlines()[-1]) if proc.stdout.strip() else {}
    except json.JSONDecodeError:
        runner = {"runner_parse_error": proc.stdout, "runner_stderr": proc.stderr}

    stdout_text = tmp_stdout.read_text(encoding="utf-8", errors="replace") if tmp_stdout.is_file() else ""
    if tmp_stderr.is_file():
        stderr_text = tmp_stderr.read_text(encoding="utf-8", errors="replace")
        if proc.stderr.strip():
            stderr_text = (stderr_text + "\n--- container runner stderr ---\n" + proc.stderr).lstrip("\n")
    else:
        stderr_text = proc.stderr

    (evidence_dir / "stdout.log").write_text(stdout_text, encoding="utf-8")
    (evidence_dir / "stderr.log").write_text(stderr_text, encoding="utf-8")
    parsed = parse_probe_output(stdout_text)

    probe_rc = runner.get("probe_returncode", proc.returncode)
    boot_rc = runner.get("boot_returncode")
    passed = (
        proc.returncode == 0
        and boot_rc == 0
        and probe_rc == 0
        and bool(runner.get("echild"))
        and parsed["all_required_passed"]
    )
    result = {
        "passed": passed,
        "returncode": probe_rc,
        "container_exec_returncode": proc.returncode,
        "elapsed_seconds": elapsed,
        "command": [*cmd[:8], "<_CONTAINER_RUNNER_SCRIPT>", *cmd[9:]],
        "probe_argv": probe_argv,
        "container": container,
        "tree": str(tree),
        "build": str(build),
        "probe_build": build_info,
        "provider": provider_info,
        "runner": runner,
        "parsed": parsed,
    }
    (evidence_dir / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tree", type=Path, default=DEFAULT_TREE)
    parser.add_argument("--build", type=Path, default=DEFAULT_BUILD)
    parser.add_argument("--evidence", type=Path, default=DEFAULT_EVIDENCE)
    parser.add_argument("--container", default=DEFAULT_CONTAINER)
    parser.add_argument("--timeout", type=int, default=60)
    args = parser.parse_args()

    result = run_probe(
        tree=args.tree,
        build=args.build,
        evidence_dir=args.evidence,
        container=args.container,
        timeout_seconds=args.timeout,
    )
    print(json.dumps({"passed": result["passed"], "returncode": result["returncode"], "parsed": result["parsed"]}, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
