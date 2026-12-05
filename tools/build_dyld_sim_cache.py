#!/usr/bin/env python3
"""Build an uncompressed iOS 26.5 dyld_sim shared cache and run discriminating A/B probes."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import time

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import disk_floor

DEFAULT_CONTAINER = os.environ.get("XSIM_DISPLAY_CONTAINER", "xsim-clean-metal-step2")
DEFAULT_CACHE_TOOLS_DIR = Path("/mnt/DATA/xsim-linux-cache/dyld-cache-tools")
DEFAULT_CACHE_DIR = Path("/mnt/DATA/xsim-linux-cache/dyld-sim-cache-ios26_5-nocmp")
DEFAULT_WORK_DIR = Path("/mnt/DATA/xsim-linux-cache/wave6_9-dyld-cache-work")
DEFAULT_OVERLAY_DIR = Path("/mnt/DATA/xsim-linux-cache/wave6_8-k3-tree/overlay")
DEFAULT_SIM_RES_DIR = (
    "/ios-mount-root/root/Library/Developer/CoreSimulator/Profiles/Runtimes/"
    "iOS 26.5.simruntime/Contents/Resources"
)
DEFAULT_ACCEPTED_SNAPSHOT = Path("/mnt/DATA/xsim-linux-cache/display-ofd-r7-provider/snapshot.json")
DYLD_CACHE_START = 0x7FF800000000
DYLD_CACHE_END = 0x7FFD8CA88000
EXPECTED_CACHE_FILES = (
    "dyld_sim_shared_cache_x86_64",
    "dyld_sim_shared_cache_x86_64.01",
    "dyld_sim_shared_cache_x86_64.02",
    "dyld_sim_shared_cache_x86_64.03",
    "dyld_sim_shared_cache_x86_64.04",
    "dyld_sim_shared_cache_x86_64.05",
    "dyld_sim_shared_cache_x86_64.map",
)
EXPECTED_TOOL_FILES = (
    "libsqlite3.0.dylib",
    "redirect_host_libs.dylib",
    "stub-host-libs/libsystem_kernel.dylib",
    "stub-host-libs/libsystem_platform.dylib",
    "stub-host-libs/libsystem_pthread.dylib",
)
HOST_PROVIDER_INSTALL_PATHS: dict[str, str] = {
    "darlingserver": "/usr/bin/darlingserver",
    "dyld": "/usr/libexec/darling/usr/lib/dyld",
    "host-launchd": "/usr/libexec/darling/sbin/launchd",
    "mldr": "/usr/libexec/darling/usr/libexec/darling/mldr",
    "libsystem_c.dylib": "/usr/libexec/darling/usr/lib/system/libsystem_c.dylib",
    "libsystem_kernel.dylib": "/usr/libexec/darling/usr/lib/system/libsystem_kernel.dylib",
    "libsystem_platform.dylib": "/usr/libexec/darling/usr/lib/system/libsystem_platform.dylib",
    "libsystem_pthread.dylib": "/usr/libexec/darling/usr/lib/system/libsystem_pthread.dylib",
    "libxsim_kernel.dylib": "/usr/libexec/darling/usr/lib/system/libxsim_kernel.dylib",
    "libxsim_kernel_base.dylib": "/usr/libexec/darling/usr/lib/system/libxsim_kernel_base.dylib",
    "libxsim_mk_timer.dylib": "/usr/libexec/darling/usr/lib/system/libxsim_mk_timer.dylib",
    "libxsim_process.dylib": "/usr/libexec/darling/usr/lib/system/libxsim_process.dylib",
    "libxsim_remap.dylib": "/usr/libexec/darling/usr/lib/system/libxsim_remap.dylib",
}
HOST_PROVIDER_EXECS = frozenset({"darlingserver", "mldr", "host-launchd", "dyld"})


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def guest_path(host_or_guest: Path | str) -> str:
    raw = str(host_or_guest)
    if raw.startswith("/Volumes/SystemRoot/"):
        return raw
    if raw.startswith("/mnt/") or raw.startswith("/ios-mount-root/") or raw.startswith("/workspace/"):
        return f"/Volumes/SystemRoot{raw}"
    return raw


def verify_cache_tools_dir(tools_dir: Path = DEFAULT_CACHE_TOOLS_DIR) -> dict[str, dict]:
    tools_dir = Path(tools_dir)
    if not tools_dir.is_dir():
        raise FileNotFoundError(f"Missing dyld cache tools directory: {tools_dir}")
    out: dict[str, dict] = {}
    for rel in EXPECTED_TOOL_FILES:
        p = tools_dir / rel
        if not p.is_file():
            raise FileNotFoundError(f"Missing dyld cache tool asset: {p}")
        out[rel] = {"path": str(p), "size": p.stat().st_size, "sha256": sha256_file(p)}
    return out


def ensure_uncompressed_cache_dir(cache_dir: Path, *, force: bool = False) -> str:
    """Create (or verify empty/--force) cache_dir with btrfs compression=none."""
    cache_dir = Path(cache_dir)
    if cache_dir.exists() and force and any(cache_dir.iterdir()):
        shutil.rmtree(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    if not any(cache_dir.iterdir()):
        subprocess.run(["btrfs", "property", "set", str(cache_dir), "compression", "none"], check=True)
    prop = subprocess.run(
        ["btrfs", "property", "get", str(cache_dir), "compression"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    if "compression=none" not in prop:
        raise RuntimeError(f"Expected compression=none on {cache_dir}, got {prop!r}")
    return prop


def build_update_cache_argv(
    cache_dir: Path,
    *,
    tools_dir: Path = DEFAULT_CACHE_TOOLS_DIR,
    sim_res_dir: str = DEFAULT_SIM_RES_DIR,
    force: bool = False,
) -> list[str]:
    res = guest_path(sim_res_dir.rstrip("/"))
    tools_g = guest_path(tools_dir)
    cmd = [
        "darling",
        "shell",
        "/usr/bin/env",
        f"DYLD_LIBRARY_PATH={tools_g}",
        f"DYLD_FALLBACK_LIBRARY_PATH={tools_g}",
        f"DYLD_INSERT_LIBRARIES={tools_g}/redirect_host_libs.dylib",
        f"{res}/update_dyld_sim_shared_cache",
        "-root",
        f"{res}/RuntimeRoot",
        "-cache_dir",
        guest_path(cache_dir),
        "-arch",
        "x86_64",
        "-dylib_order_file",
        f"{res}/dylib-order.txt",
        "-dirty_data_order_file",
        f"{res}/dirty-data-segments-order.txt",
        "-verbose",
        "-stats",
    ]
    if force:
        cmd.append("-force")
    return cmd


def parse_fincore_output(text: str) -> list[dict]:
    """Parse `fincore -b --raw -o RES,SIZE,PAGES,FILE` output."""
    rows: list[dict] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("RES "):
            continue
        parts = line.split(None, 3)
        if len(parts) < 4:
            continue
        try:
            res_bytes = int(parts[0])
            size_bytes = int(parts[1])
            pages = int(parts[2])
        except ValueError:
            continue
        ratio = (res_bytes / size_bytes) if size_bytes > 0 else 0.0
        rows.append(
            {
                "file": parts[3],
                "res_bytes": res_bytes,
                "size_bytes": size_bytes,
                "pages": pages,
                "residency_ratio": round(ratio, 4),
            }
        )
    return rows


def parse_proc_stat_sample(text: str) -> dict | None:
    """Parse `/proc/<pid>/stat` fields after comm `)` for utime/stime/minflt/majflt."""
    if ")" not in text:
        return None
    fields = text.rsplit(")", 1)[1].split()
    if len(fields) < 13:
        return None
    return {
        "state": fields[0],
        "minflt": int(fields[7]),
        "majflt": int(fields[9]),
        "utime_ticks": int(fields[11]),
        "stime_ticks": int(fields[12]),
    }


def parse_proc_io(text: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        try:
            out[key.strip()] = int(val.strip())
        except ValueError:
            pass
    return out


def check_maps_shared_cache_overlap(
    maps_text: str,
    *,
    cache_start: int = DYLD_CACHE_START,
    cache_end: int = DYLD_CACHE_END,
) -> dict:
    """Check whether special kernel/host mappings ([stack]/[vdso]/[vvar]) overlap dyld cache VA range."""
    special: list[dict] = []
    overlaps: list[dict] = []
    for raw_line in maps_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split(None, 5)
        if len(parts) < 5 or "-" not in parts[0]:
            continue
        lo_s, hi_s = parts[0].split("-", 1)
        try:
            lo = int(lo_s, 16)
            hi = int(hi_s, 16)
        except ValueError:
            continue
        path = parts[5] if len(parts) > 5 else ""
        is_special = path in ("[stack]", "[vdso]", "[vvar]", "[vsyscall]")
        hits_cache = lo < cache_end and hi > cache_start
        entry = {"range": parts[0], "perms": parts[1], "path": path, "overlaps_cache_va": hits_cache}
        if is_special:
            special.append(entry)
        if is_special and hits_cache:
            overlaps.append(entry)
    return {
        "cache_va_range": f"0x{cache_start:x}-0x{cache_end:x}",
        "special_mappings": special,
        "overlaps": overlaps,
        "has_overlap": bool(overlaps),
    }


def measure_fincore(cache_dir: Path) -> list[dict]:
    files = sorted(str(p) for p in Path(cache_dir).glob("dyld_sim_shared_cache_x86_64*"))
    if not files:
        return []
    proc = subprocess.run(
        ["fincore", "-b", "--raw", "-o", "RES,SIZE,PAGES,FILE", *files],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return []
    return parse_fincore_output(proc.stdout)


def prewarm_cache_files(cache_dir: Path) -> dict:
    files = sorted(Path(cache_dir).glob("dyld_sim_shared_cache_x86_64*"))
    t0 = time.monotonic()
    total_bytes = 0
    for p in files:
        with p.open("rb") as fh:
            while True:
                buf = fh.read(4 * 1024 * 1024)
                if not buf:
                    break
                total_bytes += len(buf)
    return {
        "files": [p.name for p in files],
        "bytes_read": total_bytes,
        "elapsed_seconds": round(time.monotonic() - t0, 3),
        "fincore_after": measure_fincore(cache_dir),
    }


def _rmtree_host_or_container(container: str, path: Path) -> None:
    if not path.exists() and not path.is_symlink():
        return
    try:
        shutil.rmtree(path)
    except PermissionError:
        subprocess.run(
            ["docker", "exec", "--user", "root", container, "rm", "-rf", str(path)],
            check=True,
        )


def _run_owned_in_container(
    container: str,
    prefix: Path,
    owned_dir: Path,
    cmd_name: str,
    argv: list[str],
    *,
    timeout: float,
    env: dict[str, str] | None = None,
    sample_dir: Path | None = None,
    sample_target: str | None = None,
) -> dict:
    _rmtree_host_or_container(container, owned_dir)
    if sample_dir is not None:
        sample_dir.mkdir(parents=True, exist_ok=True)
    inner = """
import json, os, shutil, subprocess, sys, threading, time
from pathlib import Path
sys.path.insert(0, "/workspace/tools")
from run_display_owned_server import Command, OwnedTree

payload = json.loads(sys.argv[1])
os.environ["DPREFIX"] = payload["prefix"]
for k, v in payload.get("env", {}).items():
    os.environ[k] = v

sample_dir = Path(payload["sample_dir"]) if payload.get("sample_dir") else None
sample_target = payload.get("sample_target") or ""
stop_sample = threading.Event()
sampler_thread = None

if sample_dir is not None and sample_target:
    sample_dir.mkdir(parents=True, exist_ok=True)
    samples_out = sample_dir / "linux_samples.jsonl"
    maps_out = sample_dir / "proc_maps.txt"

    def _sample_loop():
        seen_self = {str(os.getpid())}
        with samples_out.open("w", encoding="utf-8") as fh:
            while not stop_sample.is_set():
                t_now = time.time()
                for p in Path("/proc").iterdir():
                    name = p.name
                    if not name.isdigit() or name in seen_self:
                        continue
                    try:
                        raw_cmd = (p / "cmdline").read_bytes()
                    except OSError:
                        continue
                    if not raw_cmd:
                        continue
                    cmd_str = raw_cmd.replace(b"\\x00", b" ").decode("utf-8", errors="replace")
                    if sample_target not in cmd_str:
                        continue
                    head_bin = cmd_str.split(None, 1)[0].rsplit("/", 1)[-1]
                    if head_bin in (
                        "bash",
                        "sh",
                        "python3",
                        "env",
                        "darling",
                        "darlingserver",
                        "launchd",
                        "iokitd",
                        "shellspawn",
                    ):
                        continue
                    try:
                        st_txt = (p / "stat").read_text(encoding="utf-8", errors="replace").strip()
                    except OSError:
                        st_txt = ""
                    try:
                        io_txt = (p / "io").read_text(encoding="utf-8", errors="replace").strip()
                    except OSError:
                        io_txt = ""
                    try:
                        m_txt = (p / "maps").read_text(encoding="utf-8", errors="replace")
                        if "dyld_sim_shared_cache" in m_txt or "[stack]" in m_txt:
                            maps_out.write_text(m_txt, encoding="utf-8")
                    except OSError:
                        pass
                    if st_txt or io_txt:
                        fh.write(json.dumps({"t": t_now, "pid": int(name), "stat": st_txt, "io": io_txt}) + "\\n")
                        fh.flush()
                stop_sample.wait(0.05)

    sampler_thread = threading.Thread(target=_sample_loop, daemon=True)
    sampler_thread.start()

tree = OwnedTree(payload["owned_dir"], term_grace=1.0, kill_grace=3.0)
shut = None
try:
    res = tree.run(Command(payload["cmd_name"], tuple(payload["argv"]), timeout=float(payload["timeout"])))
    stop_sample.set()
    if sampler_thread is not None:
        sampler_thread.join(timeout=3.0)
    shut = tree.run(Command("shutdown", ("darling", "shutdown"), timeout=30.0), cleanup_phase=True)
finally:
    stop_sample.set()
    if sampler_thread is not None:
        sampler_thread.join(timeout=3.0)
    final = tree.finish()
print(json.dumps({"result": res, "shutdown": shut, "echild": final["echild"]}))
""".strip()
    payload = {
        "prefix": str(prefix),
        "owned_dir": str(owned_dir),
        "cmd_name": cmd_name,
        "argv": argv,
        "timeout": timeout,
        "env": env or {},
        "sample_dir": str(sample_dir) if sample_dir is not None else None,
        "sample_target": sample_target,
    }
    proc = subprocess.run(
        ["docker", "exec", "--user", "root", container, "python3", "-B", "-c", inner, json.dumps(payload)],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError(
            f"OwnedTree runner failed rc={proc.returncode}: stdout={proc.stdout[-1000:]} stderr={proc.stderr[-1000:]}"
        )
    return json.loads(proc.stdout.strip().splitlines()[-1])


def _validate_prefix_path_length(prefix: Path) -> None:
    """Reject Darling prefixes whose shellspawn AF_UNIX path hits the 104-byte limit."""
    sock_path = f"{prefix}/private/var/run/shellspawn.sock"
    if len(sock_path) >= 104:
        raise ValueError(
            f"Prefix path too long ({len(str(prefix))} chars; {sock_path!r} is {len(sock_path)} bytes >= 104). "
            "Pass a shorter --work-dir."
        )


def _ensure_disk_floor(path: Path) -> None:
    target = Path(path)
    while not target.exists() and target.parent != target:
        target = target.parent
    ok, msg = disk_floor.summary(target)
    if not ok:
        raise RuntimeError(msg)


def build_cache(
    *,
    cache_dir: Path = DEFAULT_CACHE_DIR,
    tools_dir: Path = DEFAULT_CACHE_TOOLS_DIR,
    work_dir: Path = DEFAULT_WORK_DIR,
    container: str = DEFAULT_CONTAINER,
    sim_res_dir: str = DEFAULT_SIM_RES_DIR,
    force: bool = False,
    evidence_path: Path | None = None,
    timeout: float = 600.0,
) -> dict:
    cache_dir = Path(cache_dir)
    tools_dir = Path(tools_dir)
    work_dir = Path(work_dir)
    _ensure_disk_floor(cache_dir.parent)
    prefix = work_dir / "build-prefix"
    _validate_prefix_path_length(prefix)
    tools_info = verify_cache_tools_dir(tools_dir)
    if force and cache_dir.exists():
        _rmtree_host_or_container(container, cache_dir)
    comp_prop = ensure_uncompressed_cache_dir(cache_dir, force=force)
    if force:
        _rmtree_host_or_container(container, prefix)
    prefix.mkdir(parents=True, exist_ok=True)
    owned_dir = work_dir / "owned-build"

    argv = build_update_cache_argv(
        cache_dir,
        tools_dir=tools_dir,
        sim_res_dir=sim_res_dir,
        force=force,
    )
    t0 = time.monotonic()
    run_info = _run_owned_in_container(
        container,
        prefix,
        owned_dir,
        "generate",
        argv,
        timeout=timeout,
    )
    gen_res = run_info["result"]
    gen_exit = gen_res.get("primary_exit", gen_res.get("exit_code"))
    stderr_path = owned_dir / "generate.stderr"
    stderr_text = stderr_path.read_text(encoding="utf-8", errors="replace") if stderr_path.is_file() else ""
    cache_files: dict[str, dict] = {}
    for fname in EXPECTED_CACHE_FILES:
        fp = cache_dir / fname
        if not fp.is_file() or fp.stat().st_size == 0:
            raise RuntimeError(f"Expected non-empty shared cache file {fp} after build (rc={gen_exit})")
        cache_files[fname] = {"size_bytes": fp.stat().st_size}
    receipt = {
        "cache_dir": str(cache_dir),
        "compression_property": comp_prop,
        "tools": tools_info,
        "argv": argv,
        "exit_code": gen_exit,
        "elapsed_seconds": round(time.monotonic() - t0, 3),
        "echild": run_info["echild"],
        "cache_files": cache_files,
        "stderr_head": "\n".join(stderr_text.splitlines()[:40]),
        "stderr_tail": "\n".join(stderr_text.splitlines()[-40:]),
    }
    if evidence_path is not None:
        evidence_path = Path(evidence_path)
        evidence_path.parent.mkdir(parents=True, exist_ok=True)
        evidence_path.write_text(json.dumps(receipt, indent=2) + "\n")
    return receipt


def _build_probe_inner_bash(
    *,
    mode: str,
    binary_g: str,
    binary_args: list[str],
    overlay_g: str,
    cache_dir_g: str,
    dyld_insert: str | None,
    timeout_s: int,
    sample_dir: str,
    print_libraries: bool = False,
) -> str:
    env_pairs = [
        f"DYLD_ROOT_PATH={overlay_g}",
        f"IPHONE_SIMULATOR_ROOT={overlay_g}",
        f"SIMULATOR_ROOT={overlay_g}",
        "SIMULATOR_SHARED_RESOURCES_DIRECTORY=/tmp",
        "IPHONE_SHARED_RESOURCES_DIRECTORY=/tmp",
        "SIMULATOR_RUNTIME_VERSION=26.5",
        "CFFIXED_USER_HOME=/tmp",
        "DYLD_PRINT_STATISTICS=1",
        "DYLD_PRINT_WARNINGS=1",
    ]
    if print_libraries:
        env_pairs.append("DYLD_PRINT_LIBRARIES=1")
    if mode in ("cache_cold", "cache_warm"):
        env_pairs.extend(
            [
                f"DYLD_SHARED_CACHE_DIR={cache_dir_g}",
                "DYLD_SHARED_REGION=use",
            ]
        )
    if dyld_insert:
        env_pairs.append(f"DYLD_INSERT_LIBRARIES={dyld_insert}")
    arg_str = " ".join(shlex.quote(a) for a in binary_args)
    env_str = " ".join(shlex.quote(e) for e in env_pairs)
    target_basename = Path(binary_g).name
    sample_dir_g = guest_path(sample_dir)
    return f"""
set +e
TIMEFORMAT='wall=%3R user=%3U sys=%3S'
time {{
  env {env_str} {shlex.quote(binary_g)} {arg_str} >{shlex.quote(sample_dir_g)}/guest.stdout 2>{shlex.quote(sample_dir_g)}/guest.stderr &
  gp=$!
  ticks=0
  max_ticks=$(({timeout_s} * 10))
  while kill -0 "$gp" 2>/dev/null; do
    if [ "$ticks" -ge "$max_ticks" ]; then
      kill -KILL "$gp" 2>/dev/null
      break
    fi
    sleep 0.1
    ticks=$((ticks + 1))
  done
  wait "$gp"
  rc=$?
  echo "PROBE_RC=$rc TARGET={target_basename} MODE={mode}"
}}
""".strip()


def resolve_host_provider_install_plan(snapshot_json: Path) -> list[dict]:
    """Resolve host provider install items from either bundle or accepted snapshot.json."""
    snapshot_json = Path(snapshot_json)
    snap = json.loads(snapshot_json.read_text(encoding="utf-8"))
    files = snap.get("files", {})
    if not isinstance(files, dict):
        raise ValueError(f"Expected dict under 'files' in {snapshot_json}")
    plan: list[dict] = []
    for name, row in files.items():
        if name.endswith(".json") or name not in HOST_PROVIDER_INSTALL_PATHS:
            continue
        if isinstance(row, str):
            src = snapshot_json.parent / name
            dst = HOST_PROVIDER_INSTALL_PATHS[name]
            want_sha = row
        elif isinstance(row, dict):
            raw_src = row.get("snapshot")
            if not raw_src:
                continue
            src = Path(raw_src)
            dst = row.get("installed_path") or HOST_PROVIDER_INSTALL_PATHS[name]
            want_sha = row.get("sha256")
        else:
            raise ValueError(f"Unsupported snapshot entry for {name!r} in {snapshot_json}: {type(row).__name__}")
        if not src.is_file():
            raise FileNotFoundError(f"Missing provider artifact {src} referenced by {snapshot_json}")
        actual_sha = sha256_file(src)
        if want_sha and actual_sha != want_sha:
            raise ValueError(
                f"SHA-256 mismatch for {name} ({src}): expected {want_sha}, got {actual_sha}"
            )
        plan.append(
            {
                "name": name,
                "src": str(src),
                "dst": str(dst),
                "sha256": want_sha or actual_sha,
                "mode": "555" if name in HOST_PROVIDER_EXECS else "444",
            }
        )
    if not plan:
        raise ValueError(f"No host provider files resolved from {snapshot_json}")
    return plan


def _install_snapshot_providers(container: str, snapshot_json: Path) -> list[dict]:
    plan = resolve_host_provider_install_plan(snapshot_json)
    script = """
import hashlib, json, shutil, sys
from pathlib import Path

def sha(p):
    h = hashlib.sha256()
    with p.open("rb") as fh:
        while True:
            b = fh.read(65536)
            if not b:
                break
            h.update(b)
    return h.hexdigest()

plan = json.loads(sys.argv[1])
copied = []
skipped = []
for row in plan:
    src = Path(row["src"])
    dst = Path(row["dst"])
    want_sha = row["sha256"]
    want_mode = int(row["mode"], 8)
    assert sha(src) == want_sha, f"snapshot sha mismatch inside container: {src}"
    if dst.exists() and not dst.is_symlink() and dst.is_file() and sha(dst) == want_sha:
        if (dst.stat().st_mode & 0o777) != want_mode:
            dst.chmod(want_mode)
        skipped.append(row["name"])
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.unlink(missing_ok=True)
        shutil.copyfile(src, dst)
        dst.chmod(want_mode)
        assert sha(dst) == want_sha, f"installed sha mismatch: {dst}"
        copied.append(row["name"])
print(json.dumps({"copied": copied, "skipped": skipped, "total": len(copied) + len(skipped)}))
""".strip()
    subprocess.run(
        ["docker", "exec", "--user", "root", container, "python3", "-B", "-c", script, json.dumps(plan)],
        check=True,
        capture_output=True,
        text=True,
    )
    return plan


def run_probe(
    *,
    cache_dir: Path = DEFAULT_CACHE_DIR,
    binary: str,
    binary_args: list[str] | None = None,
    overlay: Path = DEFAULT_OVERLAY_DIR,
    work_dir: Path = DEFAULT_WORK_DIR,
    container: str = DEFAULT_CONTAINER,
    build: Path | None = None,
    accepted_snapshot: Path = DEFAULT_ACCEPTED_SNAPSHOT,
    evidence_path: Path | None = None,
    dyld_insert: str | None = None,
    print_libraries: bool = False,
    timeout: float = 180.0,
) -> dict:
    """Run discriminating nocache vs cache_cold vs cache_warm probe under OwnedTree."""
    cache_dir = Path(cache_dir)
    overlay = Path(overlay)
    work_dir = Path(work_dir)
    binary_g = guest_path(binary)
    overlay_g = guest_path(overlay)
    cache_dir_g = guest_path(cache_dir)
    _ensure_disk_floor(work_dir)
    prefix = work_dir / "probe-prefix"
    _validate_prefix_path_length(prefix)

    installed_candidate = False
    if build is not None:
        cand_snap = Path(build) / "provider/snapshot.json"
        if not cand_snap.is_file():
            raise FileNotFoundError(f"Missing candidate snapshot: {cand_snap}")
        _install_snapshot_providers(container, cand_snap)
        installed_candidate = True

    prefix.mkdir(parents=True, exist_ok=True)
    modes: dict[str, dict] = {}
    target_basename = Path(binary_g).name
    try:
        for mode in ("nocache", "cache_cold", "cache_warm"):
            fincore_before = measure_fincore(cache_dir) if mode != "nocache" else []
            prewarm = prewarm_cache_files(cache_dir) if mode == "cache_warm" else None
            sample_dir = work_dir / "samples" / mode
            _rmtree_host_or_container(container, sample_dir)
            sample_dir.mkdir(parents=True, exist_ok=True)
            script = _build_probe_inner_bash(
                mode=mode,
                binary_g=binary_g,
                binary_args=binary_args or [],
                overlay_g=overlay_g,
                cache_dir_g=cache_dir_g,
                dyld_insert=dyld_insert,
                timeout_s=int(timeout),
                sample_dir=str(sample_dir),
                print_libraries=print_libraries,
            )
            owned_dir = work_dir / f"owned-{mode}"
            t0 = time.monotonic()
            run_info = _run_owned_in_container(
                container,
                prefix,
                owned_dir,
                mode,
                ["darling", "shell", "/bin/bash", "-c", script],
                timeout=timeout + 45.0,
                sample_dir=sample_dir,
                sample_target=target_basename,
            )
            dt = round(time.monotonic() - t0, 3)
            fincore_after = measure_fincore(cache_dir) if mode != "nocache" else []
            stdout_p = sample_dir / "guest.stdout"
            stderr_p = sample_dir / "guest.stderr"
            maps_p = sample_dir / "proc_maps.txt"
            samples_p = sample_dir / "linux_samples.jsonl"
            parsed_samples: list[dict] = []
            if samples_p.is_file():
                for line in samples_p.read_text(encoding="utf-8", errors="replace").splitlines():
                    if not line.strip():
                        continue
                    try:
                        row = json.loads(line)
                        st_raw = row.get("stat", "")
                        st_parsed = parse_proc_stat_sample(st_raw) if st_raw else None
                        io_raw = row.get("io", "")
                        io_parsed = parse_proc_io(io_raw) if io_raw else {}
                        parsed_samples.append(
                            {"t": row.get("t"), "pid": row.get("pid"), "stat": st_parsed, "io": io_parsed}
                        )
                    except json.JSONDecodeError:
                        pass
            guest_out = stdout_p.read_text(encoding="utf-8", errors="replace") if stdout_p.is_file() else ""
            guest_err = stderr_p.read_text(encoding="utf-8", errors="replace") if stderr_p.is_file() else ""
            maps_text = maps_p.read_text(encoding="utf-8", errors="replace") if maps_p.is_file() else ""
            shell_out = (owned_dir / f"{mode}.stdout").read_text(encoding="utf-8", errors="replace") if (owned_dir / f"{mode}.stdout").is_file() else ""
            shell_err = (owned_dir / f"{mode}.stderr").read_text(encoding="utf-8", errors="replace") if (owned_dir / f"{mode}.stderr").is_file() else ""
            modes[mode] = {
                "owned_wall_seconds": dt,
                "owned_exit": run_info["result"].get("primary_exit", run_info["result"].get("exit_code")),
                "echild": run_info["echild"],
                "shell_stdout": shell_out[-1000:],
                "shell_stderr": shell_err[-1000:],
                "guest_stdout": guest_out[-4000:],
                "guest_stderr_tail": guest_err[-4000:],
                "fincore_before": fincore_before,
                "fincore_after": fincore_after,
                "prewarm": prewarm,
                "sample_count": len(parsed_samples),
                "first_sample": parsed_samples[0] if parsed_samples else None,
                "last_sample": parsed_samples[-1] if parsed_samples else None,
                "maps_overlap": check_maps_shared_cache_overlap(maps_text) if maps_text else None,
                "dyld_insert_mapped": (Path(dyld_insert).name in maps_text) if dyld_insert and maps_text else None,
            }
    finally:
        if installed_candidate and accepted_snapshot.is_file():
            _install_snapshot_providers(container, accepted_snapshot)

    report = {
        "cache_dir": str(cache_dir),
        "build": str(build) if build is not None else None,
        "binary": binary_g,
        "binary_args": binary_args or [],
        "overlay": str(overlay),
        "dyld_insert": dyld_insert,
        "modes": modes,
    }
    if evidence_path is not None:
        evidence_path = Path(evidence_path)
        evidence_path.parent.mkdir(parents=True, exist_ok=True)
        evidence_path.write_text(json.dumps(report, indent=2) + "\n")
    return report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="subcmd", required=True)

    pb = sub.add_parser("build", help="Build uncompressed dyld_sim shared cache")
    pb.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    pb.add_argument("--tools-dir", type=Path, default=DEFAULT_CACHE_TOOLS_DIR)
    pb.add_argument("--work-dir", type=Path, default=DEFAULT_WORK_DIR)
    pb.add_argument("--container", default=DEFAULT_CONTAINER)
    pb.add_argument("--sim-res-dir", default=DEFAULT_SIM_RES_DIR)
    pb.add_argument("--force", action="store_true")
    pb.add_argument("--timeout", type=float, default=600.0)
    pb.add_argument("--evidence", type=Path, default=None)

    pp = sub.add_parser("probe", help="Run nocache vs cache_cold vs cache_warm A/B probe")
    pp.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    pp.add_argument("--binary", required=True)
    pp.add_argument("--binary-arg", action="append", default=[])
    pp.add_argument("--overlay", type=Path, default=DEFAULT_OVERLAY_DIR)
    pp.add_argument("--work-dir", type=Path, default=DEFAULT_WORK_DIR)
    pp.add_argument("--container", default=DEFAULT_CONTAINER)
    pp.add_argument("--build", type=Path, default=None)
    pp.add_argument("--dyld-insert", default=None)
    pp.add_argument("--print-libraries", action="store_true")
    pp.add_argument("--timeout", type=float, default=180.0)
    pp.add_argument("--evidence", type=Path, default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.subcmd == "build":
        res = build_cache(
            cache_dir=args.cache_dir,
            tools_dir=args.tools_dir,
            work_dir=args.work_dir,
            container=args.container,
            sim_res_dir=args.sim_res_dir,
            force=args.force,
            evidence_path=args.evidence,
            timeout=args.timeout,
        )
    else:
        res = run_probe(
            cache_dir=args.cache_dir,
            binary=args.binary,
            binary_args=args.binary_arg,
            overlay=args.overlay,
            work_dir=args.work_dir,
            container=args.container,
            build=args.build,
            evidence_path=args.evidence,
            dyld_insert=args.dyld_insert,
            print_libraries=args.print_libraries,
            timeout=args.timeout,
        )
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
