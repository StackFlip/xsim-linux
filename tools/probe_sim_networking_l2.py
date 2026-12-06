#!/usr/bin/env python3
"""Build and run the Layer 2 iOS Simulator networking verification probe inside launchd_sim."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import record_step6_video
from tools import run_metal_boot_trace as trace
from tools.build_sim_networking_l2 import verify_networking_l2_snapshot

DEFAULT_SOURCE = ROOT / "native/sim_networking_l2_probe.c"
DEFAULT_CONTAINER = trace.DEFAULT_CONTAINER
DEFAULT_TREE = Path("/mnt/DATA/xsim-linux-cache/w627b-boot-r2")
DEFAULT_BUILD = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_27b/b-fix")
DEFAULT_STEP2_BUILD = Path("/mnt/DATA/xsim-linux-cache/metal-step2-build-wave6_24")
DEFAULT_HOST_KIT = record_step6_video.DEFAULT_HOST_KIT
DEFAULT_DYLD_SHARED_CACHE_DIR = Path("/mnt/DATA/xsim-linux-cache/dyld-sim-cache-ios26_5-nocmp")
DEFAULT_VK_ICD = (
    record_step6_video.DEFAULT_NVIDIA_VK_ICD
    if Path(record_step6_video.DEFAULT_NVIDIA_VK_ICD).is_file()
    else trace.DEFAULT_VK_ICD
)
DEFAULT_NETWORKING_L2_SNAPSHOT = trace.DEFAULT_NETWORKING_L2_SNAPSHOT
DEFAULT_EVIDENCE = ROOT / ".cache/evidence/metal/20261206-wave6_27b-l2-networking/l2-probe"

_CHECK_NAMES = (
    "getaddrinfo",
    "dnssd_shared",
    "sc_dynamic_store",
    "nwi_dns_config",
    "https_nsurlsession",
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        while chunk := fh.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def build_probe(destination: Path, source: Path = DEFAULT_SOURCE) -> dict:
    """Compile the freestanding x86_64 iOS 26.5 Simulator Mach-O L2 probe (platform 7)."""
    destination = Path(destination)
    source = Path(source)
    if not source.is_file():
        raise FileNotFoundError(f"Missing probe source: {source}")
    destination.mkdir(parents=True, exist_ok=True)
    stem = "sim_networking_l2_probe"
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
    """Parse structured `CHECK <name> <PASS|FAIL> ...` output lines from the L2 probe."""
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
        if status != "PASS":
            failed_checks.append(name)

    missing = [n for n in _CHECK_NAMES if n not in checks]
    summary_ok = any(line.strip() == "SUMMARY failures=0" for line in stdout_text.splitlines())
    passed_checks = [n for n in _CHECK_NAMES if checks.get(n, {}).get("status") == "PASS"]
    return {
        "checks": checks,
        "passed_checks": passed_checks,
        "passed_count": len(passed_checks),
        "required_count": len(_CHECK_NAMES),
        "failed_checks": failed_checks,
        "missing_required_checks": missing,
        "summary_failures_zero": summary_ok,
        "all_required_passed": not failed_checks and not missing and len(passed_checks) == len(_CHECK_NAMES),
    }


def _read_guest_log_file(container: str, host_path: Path) -> str:
    try:
        if host_path.is_file():
            return host_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        pass
    proc = subprocess.run(
        ["docker", "exec", "--user", "root", container, "cat", str(host_path)],
        capture_output=True,
        text=True,
    )
    return proc.stdout if proc.returncode == 0 else ""


def _wait_for_launchd_sim_ready(
    tree: Path,
    stop_event: threading.Event,
    *,
    timeout_seconds: float = 180.0,
) -> bool:
    import_stdout = tree / "import-ui.stdout"
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline and not stop_event.is_set():
        if import_stdout.is_file():
            text = import_stdout.read_text(encoding="utf-8", errors="replace")
            if "Original launch_sim_waitpid" in text:
                return True
        stop_event.wait(0.25)
    return False


def make_l2_probe_worker(
    *,
    probe_executable: Path,
    build: Path,
    evidence_dir: Path,
    container: str,
    probe_timeout_seconds: int,
    diag_layers: bool = False,
    worker_result: dict,
) -> Callable[[Path, threading.Event, Callable[[dict], None] | None], None]:
    def _worker(
        tree: Path,
        stop_event: threading.Event,
        on_before_finish: Callable[[dict], None] | None,
    ) -> None:
        state: dict = {"phase": "waiting_launchd_sim", "passed": False}
        try:
            ready = _wait_for_launchd_sim_ready(tree, stop_event, timeout_seconds=180.0)
            if not ready:
                state.update(
                    {
                        "phase": "failed",
                        "error": "Timed out or stopped waiting for import-ui.stdout launch_sim_waitpid",
                    }
                )
                return

            # Allow newly bootstrapped LaunchDaemons/launchd_sim a brief moment to settle.
            if not stop_event.wait(2.5):
                pass
            if stop_event.is_set():
                state.update({"phase": "stopped_early", "error": "stop_event set before spawn"})
                return

            state["phase"] = "spawning_probe"
            staged_bin = tree / "l2-probe-bin"
            shutil.copyfile(probe_executable, staged_bin)
            staged_bin.chmod(0o755)

            probe_stdout = tree / "l2-probe.stdout.log"
            probe_stderr = tree / "l2-probe.stderr.log"
            for log_p in (probe_stdout, probe_stderr):
                try:
                    log_p.unlink(missing_ok=True)
                except PermissionError:
                    subprocess.run(
                        ["docker", "exec", "--user", "root", container, "rm", "-f", str(log_p)],
                        check=False,
                    )

            env_json = json.loads((tree / "configuration/environment.json").read_text(encoding="utf-8"))
            clean_env = {
                str(k): str(v)
                for k, v in env_json.items()
                if str(k) != "DYLD_INSERT_LIBRARIES"
            }
            probe_extra_args = ["--diag-layers"] if diag_layers else []
            if diag_layers:
                clean_env["CFNETWORK_DIAGNOSTICS"] = "3"
                clean_env["CFNETWORK_IO_LOG"] = "1"
                clean_env["CFNETWORK_IO_LOG_STDERR"] = "1"
            launch_cmd = [
                "docker",
                "exec",
                "--user",
                "root",
                "--env",
                f"DPREFIX={tree / 'prefix'}",
                container,
                "timeout",
                "--kill-after=5",
                str(probe_timeout_seconds),
                "darling",
                "shell",
                "env",
                "-i",
                "XSIM_BOOTSTRAP_SPAWN_DEFAULT_STDIO=1",
                "/Volumes/SystemRoot" + str((build / "helpers/bootstrap-numeric-exec").resolve()),
                "/Volumes/SystemRoot" + str((build / "helpers/bootstrap-runtime-launch").resolve()),
                clean_env["SIMULATOR_ROOT"] + "/usr/lib/system/host/liblaunch_sim.dylib",
                clean_env["XPC_SIMULATOR_LAUNCHD_NAME"],
                clean_env["HOME"],
                "/Volumes/SystemRoot" + str(probe_stdout.resolve()),
                "/Volumes/SystemRoot" + str(probe_stderr.resolve()),
                "/Volumes/SystemRoot" + str(staged_bin.resolve()),
                "--out",
                "/Volumes/SystemRoot" + str(probe_stdout.resolve()),
                "--err",
                "/Volumes/SystemRoot" + str(probe_stderr.resolve()),
                *probe_extra_args,
                "--",
                *[f"{k}={v}" for k, v in sorted(clean_env.items())],
            ]

            spawn_started = time.monotonic()
            proc = subprocess.run(launch_cmd, capture_output=True, text=True)
            spawn_elapsed = round(time.monotonic() - spawn_started, 3)

            stdout_text = _read_guest_log_file(container, probe_stdout)
            stderr_text = _read_guest_log_file(container, probe_stderr)
            parsed = parse_probe_output(stdout_text)

            evidence_dir.mkdir(parents=True, exist_ok=True)
            (evidence_dir / "launcher.stdout.log").write_text(proc.stdout, encoding="utf-8")
            (evidence_dir / "launcher.stderr.log").write_text(proc.stderr, encoding="utf-8")
            (evidence_dir / "stdout.log").write_text(stdout_text, encoding="utf-8")
            (evidence_dir / "stderr.log").write_text(stderr_text, encoding="utf-8")

            passed = proc.returncode == 0 and bool(parsed["all_required_passed"])
            state.update(
                {
                    "phase": "passed" if passed else "failed",
                    "passed": passed,
                    "launcher_returncode": proc.returncode,
                    "probe_elapsed_seconds": spawn_elapsed,
                    "command": launch_cmd,
                    "parsed": parsed,
                }
            )
        except BaseException as exc:
            state.update({"phase": "error", "passed": False, "error": repr(exc)})
        finally:
            worker_result.clear()
            worker_result.update(state)
            try:
                if on_before_finish is not None:
                    on_before_finish(state)
            finally:
                try:
                    (tree / "finish").touch()
                except OSError:
                    pass

    return _worker


def run_probe(
    *,
    tree: Path = DEFAULT_TREE,
    build: Path = DEFAULT_BUILD,
    step2_build: Path = DEFAULT_STEP2_BUILD,
    host_kit: Path | None = DEFAULT_HOST_KIT,
    dyld_shared_cache_dir: Path | None = DEFAULT_DYLD_SHARED_CACHE_DIR,
    vk_icd: str = DEFAULT_VK_ICD,
    networking_l2_snapshot: Path = DEFAULT_NETWORKING_L2_SNAPSHOT,
    evidence_dir: Path = DEFAULT_EVIDENCE,
    container: str = DEFAULT_CONTAINER,
    clean: bool = False,
    reuse_tree: bool = False,
    seed_lsd_store: Path | None = None,
    seed_poster_store: Path | None = None,
    seed_icons_cache: Path | None = None,
    seed_sample_content: Path | None = None,
    diag_stderr_progs: str = "configd_sim,trustd",
    diag_layers: bool = False,
    probe_timeout_seconds: int = 90,
    max_seconds: float = 360.0,
) -> dict:
    """Build L2 probe, boot iOS 26.5 Simulator with networking L2 enabled, execute probe, and record evidence."""
    tree = Path(tree)
    build = Path(build)
    step2_build = Path(step2_build)
    networking_l2_snapshot = Path(networking_l2_snapshot)
    evidence_dir = Path(evidence_dir)
    evidence_dir.mkdir(parents=True, exist_ok=True)

    subprocess.run([sys.executable, str(ROOT / "tools/disk_floor.py")], check=True)
    snap_info = verify_networking_l2_snapshot(networking_l2_snapshot)
    build_info = build_probe(evidence_dir / "build")

    resolved_host_kit = (
        Path(host_kit)
        if host_kit is not None and (Path(host_kit) / "snapshot.json").is_file()
        else None
    )

    worker_result: dict = {}
    worker = make_l2_probe_worker(
        probe_executable=Path(build_info["executable"]),
        build=build,
        evidence_dir=evidence_dir,
        container=container,
        probe_timeout_seconds=probe_timeout_seconds,
        diag_layers=diag_layers,
        worker_result=worker_result,
    )

    started = time.monotonic()
    boot_summary = trace.run_boot_trace(
        tree=tree,
        build=build,
        step2_build=step2_build,
        evidence_dir=evidence_dir,
        container=container,
        target_prog="",
        max_seconds=max_seconds,
        clean=clean,
        reuse_tree=reuse_tree,
        enable_backboardd_metal=True,
        enable_vulkan_host=True,
        vk_icd=vk_icd,
        enable_dumps=False,
        tap_settings=False,
        stage_widgets=True,
        stage_wallpaper=True,
        enable_networking_l2=True,
        networking_l2_snapshot=networking_l2_snapshot,
        metal_fast=True,
        quiet_os_log=True,
        host_kit=resolved_host_kit,
        dyld_shared_cache_dir=dyld_shared_cache_dir,
        seed_lsd_store=seed_lsd_store,
        seed_poster_store=seed_poster_store,
        seed_icons_cache=seed_icons_cache,
        seed_sample_content=seed_sample_content,
        diag_stderr_progs=diag_stderr_progs,
        custom_interactive_worker=worker,
    )
    elapsed = round(time.monotonic() - started, 3)

    parsed = worker_result.get("parsed") or parse_probe_output(
        (evidence_dir / "stdout.log").read_text(encoding="utf-8", errors="replace")
        if (evidence_dir / "stdout.log").is_file()
        else ""
    )
    passed = bool(worker_result.get("passed")) and bool(parsed.get("all_required_passed"))

    result = {
        "passed": passed,
        "elapsed_seconds": elapsed,
        "probe_elapsed_seconds": worker_result.get("probe_elapsed_seconds"),
        "launcher_returncode": worker_result.get("launcher_returncode"),
        "worker_phase": worker_result.get("phase"),
        "worker_error": worker_result.get("error"),
        "container": container,
        "tree": str(tree),
        "build": str(build),
        "step2_build": str(step2_build),
        "networking_l2_snapshot": snap_info,
        "probe_build": build_info,
        "parsed": parsed,
        "boot_summary_dserver_fatals": (
            (boot_summary or {}).get("dserver_fatals") if isinstance(boot_summary, dict) else None
        ),
    }
    (evidence_dir / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tree", type=Path, default=DEFAULT_TREE)
    parser.add_argument("--build", type=Path, default=DEFAULT_BUILD)
    parser.add_argument("--step2-build", type=Path, default=DEFAULT_STEP2_BUILD)
    parser.add_argument("--host-kit", type=Path, default=DEFAULT_HOST_KIT)
    parser.add_argument("--dyld-shared-cache-dir", type=Path, default=DEFAULT_DYLD_SHARED_CACHE_DIR)
    parser.add_argument("--vk-icd", default=DEFAULT_VK_ICD)
    parser.add_argument("--networking-l2-snapshot", type=Path, default=DEFAULT_NETWORKING_L2_SNAPSHOT)
    parser.add_argument("--evidence", type=Path, default=DEFAULT_EVIDENCE)
    parser.add_argument("--container", default=DEFAULT_CONTAINER)
    parser.add_argument("--clean", action="store_true")
    parser.add_argument("--reuse-tree", action="store_true")
    parser.add_argument("--seed-lsd-store", type=Path, default=None)
    parser.add_argument("--seed-poster-store", type=Path, default=None)
    parser.add_argument("--seed-icons-cache", type=Path, default=None)
    parser.add_argument("--seed-sample-content", type=Path, default=None)
    parser.add_argument("--diag-stderr-progs", default="configd_sim,trustd")
    parser.add_argument("--diag-layers", action="store_true")
    parser.add_argument("--probe-timeout", type=int, default=90)
    parser.add_argument("--max-seconds", type=float, default=360.0)
    args = parser.parse_args()

    result = run_probe(
        tree=args.tree,
        build=args.build,
        step2_build=args.step2_build,
        host_kit=args.host_kit,
        dyld_shared_cache_dir=args.dyld_shared_cache_dir,
        vk_icd=args.vk_icd,
        networking_l2_snapshot=args.networking_l2_snapshot,
        evidence_dir=args.evidence,
        container=args.container,
        clean=args.clean,
        reuse_tree=args.reuse_tree,
        seed_lsd_store=args.seed_lsd_store,
        seed_poster_store=args.seed_poster_store,
        seed_icons_cache=args.seed_icons_cache,
        seed_sample_content=args.seed_sample_content,
        diag_stderr_progs=args.diag_stderr_progs,
        diag_layers=args.diag_layers,
        probe_timeout_seconds=args.probe_timeout,
        max_seconds=args.max_seconds,
    )
    print(
        json.dumps(
            {
                "passed": result["passed"],
                "elapsed_seconds": result["elapsed_seconds"],
                "probe_elapsed_seconds": result["probe_elapsed_seconds"],
                "launcher_returncode": result["launcher_returncode"],
                "parsed": result["parsed"],
            },
            indent=2,
        )
    )
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
