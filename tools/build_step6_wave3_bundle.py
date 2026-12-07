#!/usr/bin/env python3
"""Assemble the frozen Wave 3 bundle from v1/b1 ABI-matched clients, Wave 3 darlingserver, and O2 event5 adapters."""
from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import time

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import build_dserver_perf_phase1 as p1
from tools.patch_darling_kernel import set_platform

DEFAULT_V1_BASE = Path("/mnt/DATA/xsim-linux-cache/v1/b1")
DEFAULT_CLIENT_BUNDLE = DEFAULT_V1_BASE
DEFAULT_STEP6D_PARENT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6d-p1/b-fix")
DEFAULT_DARLINGSERVER = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave3/darlingserver")
DEFAULT_RECEIPT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave3/dserver-build-receipt.json")
DEFAULT_OUT_ROOT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave3")

XSIM_RPC_CALLNUMS = tuple(range(0x58530001, 0x5853000A))
XSIM_MK_TIMER_CALLNUM = 0x58530009

EXECUTABLE_PROVIDER_FILES = ("darlingserver", "mldr", "dyld", "host-launchd")
ADAPTER_DYLIB_NAMES = (
    "libxsim_kernel_base.dylib",
    "libxsim_kernel_base_sim.dylib",
    "libxsim_kernel.dylib",
    "libxsim_kernel_sim.dylib",
)
REPLACED_BASE_OBJECTS = ("anonymous_vm.o", "common_map.o", "linux_fs.o", "linux_platform.o", "linux_vnode.o", "filesystem.o", "kernel_init.o", "pthread_compat.o", "spawnattr.o", "spawn_ports.o", "workqueue.o", "workloop.o")
REPLACED_KERNEL_OBJECTS = ("filesystem.o", "filesystem_identity.o", "filesystem_private_dispatch.o", "interpose-host.o", "interpose-sim.o")
FILESYSTEM_SOURCE_BINDINGS = (
    ("XSIM_ATFD_POINTER_DELTA", "xsim_raw_atfd"),
    ("XSIM_VCHROOT_POINTER_DELTA", "xsim_raw_vchroot_expand"),
    ("XSIM_ERRNO_POINTER_DELTA", "xsim_raw_errno_linux_to_bsd"),
    ("XSIM_UNEXPAND_POINTER_DELTA", "xsim_raw_vchroot_unexpand"),
    ("XSIM_GETATTRLISTAT_POINTER_DELTA", "xsim_raw_sys_getattrlistat"),
)
WORKQUEUE_EVENT_DEFINE = "-DXSIM_WORKQUEUE_EVENT_WAIT"
WORKLOOP_EVENT_DEFINE = "-DXSIM_WORKLOOP_EVENT_WAIT"
WORKLOOP_HANDOFF_DEFINE = "-DXSIM_WORKLOOP_LOCAL_HANDOFF"
FILESYSTEM_IDENTITY_CACHE_DEFINE = "-DXSIM_FILESYSTEM_IDENTITY_CACHE"


def convert_filesystem_for_source_bindings(src_text: str) -> str:
    """Rewrite filesystem.c pointer-delta macros for source-bound linking."""
    out = src_text
    used: list[str] = []
    for key, target in FILESYSTEM_SOURCE_BINDINGS:
        pat = (
            r"\(\((?:u?intptr_t)\)(?:\(void \*\))?\s*&?__linux_syscall\s*\+\s*"
            r"(?:\(intptr_t\))?" + key + r"\)"
        )
        replaced = re.sub(pat, f"((uintptr_t)&{target})", out)
        replaced = re.sub(r"\((?:u?intptr_t)\)__linux_syscall\+" + key, f"(uintptr_t)&{target}", replaced)
        if replaced != out:
            used.append(target)
        out = replaced
    for key, _ in FILESYSTEM_SOURCE_BINDINGS:
        out = out.replace(key, "XSIM_SOURCE_BINDINGS")
    if used:
        decls = "\n".join(f"extern void {name}(void);" for name in dict.fromkeys(used)) + "\n"
        out = decls + out
    return out


def convert_kernel_init_for_source_bindings(src_text: str) -> str:
    """Rewrite raw posix_spawn delta and naked original_init for source-bound linking."""
    out = "extern void xsim_raw_sys_posix_spawn(void);\n" + src_text.replace(
        "(intptr_t)__linux_syscall+XSIM_SYS_POSIX_SPAWN_POINTER_DELTA",
        "(uintptr_t)&xsim_raw_sys_posix_spawn",
    )
    start_marker = "__attribute__((naked)) static void original_init"
    end_marker = "\nvoid xsim_libkernel_init"
    a = out.index(start_marker)
    b = out.index(end_marker, a)
    decl = (
        "extern void xsim_original___libkernel_init("
        "const struct xsim_kernel_functions *, "
        "const char *const *, const char *const *, const void *);\n"
        "#define original_init xsim_original___libkernel_init\n"
    )
    return out[:a] + decl + out[b:]


def _replace_flag_value(args: list[str], flag: str, new_value: str) -> list[str]:
    out = list(args)
    idx = out.index(flag)
    if idx + 1 >= len(out):
        raise ValueError(f"Missing value after {flag} in command: {args}")
    out[idx + 1] = new_value
    return out


def rewrite_compile_command(
    recorded_cmd: list[str],
    *,
    src_path: Path,
    obj_path: Path,
    dep_path: Path,
    extra_defines: tuple[str, ...] = (),
    extra_includes: tuple[Path, ...] = (),
    quote_includes: tuple[Path, ...] = (),
    opt_level: str = "-O2",
) -> list[str]:
    """Rewrite a recorded adapter compile command for local O2 rebuilds."""
    cmd = p1.ensure_opt_level(list(recorded_cmd), opt_level)
    if "-MF" in cmd:
        cmd = _replace_flag_value(cmd, "-MF", str(dep_path))
    cmd = _replace_flag_value(cmd, "-c", str(src_path))
    cmd = _replace_flag_value(cmd, "-o", str(obj_path))

    c_idx = cmd.index("-c")
    additions: list[str] = []
    for qinc in quote_includes:
        additions.extend(["-iquote", str(qinc)])
    for inc in extra_includes:
        additions.extend(["-I", str(inc)])
    for define in extra_defines:
        if define not in cmd:
            additions.append(define)
    return cmd[:c_idx] + additions + cmd[c_idx:]


def rewrite_base_link_command(
    recorded_cmd: list[str],
    *,
    object_overrides: dict[str, Path],
    out_dylib: Path,
    work_dir: Path,
) -> list[str]:
    """Rewrite 053-base-link.json to substitute freshly compiled object files and -o."""
    cmd = list(recorded_cmd)
    replaced: set[str] = set()
    rewritten: list[str] = []
    for token in cmd:
        if token.startswith("-L") and token.endswith("/adapters"):
            rewritten.append(f"-L{work_dir}")
            continue
        name = Path(token).name
        if "/objects/" in token and name in object_overrides:
            rewritten.append(str(object_overrides[name]))
            replaced.add(name)
        else:
            rewritten.append(token)
    missing = sorted(set(object_overrides) - replaced)
    if missing:
        raise ValueError(f"Base link command did not reference expected objects: {missing}")
    return _replace_flag_value(rewritten, "-o", str(out_dylib))


def rewrite_kernel_link_command(
    recorded_cmd: list[str],
    *,
    orig_base_suffix: str,
    new_base: Path,
    out_dylib: Path,
    work_dir: Path,
    object_overrides: dict[str, Path] | None = None,
) -> list[str]:
    """Rewrite 070/071 kernel-link commands to reference our newly built base dylib and objects."""
    overrides = object_overrides or {}
    replaced_objects: set[str] = set()
    rewritten: list[str] = []
    replaced = 0
    for token in recorded_cmd:
        if token.startswith("-L") and token.endswith("/adapters"):
            rewritten.append(f"-L{work_dir}")
        elif token.endswith(orig_base_suffix):
            rewritten.append(str(new_base))
            replaced += 1
        else:
            name = Path(token).name
            if token.endswith(f"/work/kernel/{name}") and name in overrides:
                rewritten.append(str(overrides[name]))
                replaced_objects.add(name)
            else:
                rewritten.append(token)
    if replaced < 1:
        raise ValueError(f"Kernel link command missing {orig_base_suffix}: {recorded_cmd}")
    missing = sorted(set(overrides) - replaced_objects)
    if missing:
        raise ValueError(f"Kernel link command did not reference expected objects: {missing}")
    return _replace_flag_value(rewritten, "-o", str(out_dylib))


def verify_rpc_abi_alignment(provider_dir: Path) -> dict[str, list[str]]:
    """Verify server and client Mach-O/ELF binaries share the v1 0x58530001..9 XSIM RPC namespace."""
    expectations: tuple[tuple[str, tuple[int, ...]], ...] = (
        ("darlingserver", XSIM_RPC_CALLNUMS),
        ("libsystem_kernel.dylib", XSIM_RPC_CALLNUMS),
        ("libxsim_mk_timer.dylib", (XSIM_MK_TIMER_CALLNUM,)),
        ("libxsim_mk_timer_sim.dylib", (XSIM_MK_TIMER_CALLNUM,)),
    )
    verified: dict[str, list[str]] = {}
    for filename, expected_callnums in expectations:
        path = provider_dir / filename
        if not path.is_file():
            raise FileNotFoundError(f"Missing provider binary for RPC ABI check: {path}")
        payload = path.read_bytes()
        missing = [
            hex(callnum)
            for callnum in expected_callnums
            if struct.pack("<I", callnum) not in payload
        ]
        if missing:
            raise ValueError(
                f"RPC ABI mismatch in {path}: missing callnums {missing} "
                f"(expected v1 0x58530001..0x58530009 namespace, not pre-rebase 0x51..0x59)"
            )
        verified[filename] = [hex(callnum) for callnum in expected_callnums]
    return verified


def resolve_mldr_source(
    *,
    darlingserver: Path,
    v1_base: Path,
    client_bundle: Path | None = None,
    mode: str = "auto",
) -> tuple[str, Path, str]:
    """Select and verify the mldr binary matching darlingserver's embedded startup-loader SHA-256."""
    candidates: dict[str, tuple[Path, str]] = {
        "v1": (v1_base / "provider/mldr", "v1/b1"),
    }
    if client_bundle is not None and client_bundle.resolve() != v1_base.resolve():
        candidates["client"] = (client_bundle / "provider/mldr", client_bundle.name)

    shas = {key: p1.sha256_file(path) for key, (path, _) in candidates.items()}
    server_bytes = darlingserver.read_bytes()
    embedded = [key for key, digest in shas.items() if digest.encode("ascii") in server_bytes]

    if mode == "auto":
        if len(embedded) != 1:
            raise ValueError(
                f"Cannot uniquely auto-detect mldr SHA-256 in {darlingserver}; "
                f"candidates={shas}, embedded_matches={embedded}"
            )
        chosen = embedded[0]
    elif mode in candidates:
        chosen = mode
        if embedded and chosen not in embedded:
            raise ValueError(
                f"Requested --mldr-source {mode} ({shas[chosen]}) does not match "
                f"embedded LoaderPin SHA in {darlingserver}: {embedded}"
            )
    else:
        raise ValueError(f"Unsupported mldr mode: {mode}")

    path, origin_label = candidates[chosen]
    return origin_label, path, shas[chosen]


def _run_cmd(cmd: list[str], cwd: Path = REPO_ROOT) -> dict:
    started = time.time()
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(
            f"Command failed (exit {proc.returncode}): {' '.join(cmd)}\n"
            f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )
    return {
        "command": cmd,
        "cwd": str(cwd),
        "exit_code": proc.returncode,
        "elapsed_seconds": time.time() - started,
    }


def _load_recorded_command(cmd_dir: Path, glob_pattern: str) -> list[str]:
    matches = sorted(cmd_dir.glob(glob_pattern))
    if len(matches) != 1:
        raise FileNotFoundError(f"Expected 1 command log matching {glob_pattern} in {cmd_dir}, found {matches}")
    return json.loads(matches[0].read_text(encoding="utf-8"))["command"]


def build_kernel_adapters(
    *,
    v1_base: Path,
    work_dir: Path,
    repo_root: Path = REPO_ROOT,
    local_handoff: bool = True,
    extra_defines: Mapping[str, Sequence[str]] | Sequence[str] | None = None,
) -> tuple[dict[str, Path], dict[str, dict]]:
    """Compile anonymous_vm, filesystem, kernel_init, workqueue, workloop, kernel_filesystem and link all 4 adapters."""
    work_dir.mkdir(parents=True, exist_ok=True)
    cmd_dir = v1_base / "logs/adapters/commands"
    kqueue_cmd_dir = v1_base / "logs/adapters/kqueue/commands"
    native_dir = repo_root / "native"

    converted_kernel_init = work_dir / "kernel_init.c"
    converted_kernel_init.write_text(
        convert_kernel_init_for_source_bindings((native_dir / "kernel_init.c").read_text(encoding="utf-8")),
        encoding="utf-8",
    )
    converted_filesystem = work_dir / "filesystem.c"
    converted_filesystem.write_text(
        convert_filesystem_for_source_bindings((native_dir / "filesystem.c").read_text(encoding="utf-8")),
        encoding="utf-8",
    )
    converted_dispatch = work_dir / "filesystem_private_dispatch.c"
    converted_dispatch.write_text(
        convert_filesystem_for_source_bindings(
            (native_dir / "filesystem_private_dispatch.c").read_text(encoding="utf-8")
        ),
        encoding="utf-8",
    )

    workloop_defines = [WORKLOOP_EVENT_DEFINE]
    if local_handoff:
        workloop_defines.append(WORKLOOP_HANDOFF_DEFINE)

    compile_specs = (
        ("anonymous_vm", cmd_dir, "*base-anonymous_vm.json", native_dir / "anonymous_vm.c", (), (), "base", "anonymous_vm.o"),
        ("common_map", kqueue_cmd_dir, "*kqueue-common_map.json", native_dir / "kqueue_map_fast.c", (), (), "base", "common_map.o"),
        ("linux_fs", kqueue_cmd_dir, "*kqueue-linux_fs.json", native_dir / "kqueue_linux_fs.c", (), (), "base", "linux_fs.o"),
        ("linux_platform", kqueue_cmd_dir, "*kqueue-linux_platform.json", native_dir / "kqueue_linux_platform.c", (), (), "base", "linux_platform.o"),
        ("linux_vnode", kqueue_cmd_dir, "*kqueue-linux_vnode.json", native_dir / "kqueue_linux_vnode.c", (), (), "base", "linux_vnode.o"),
        ("linux_write", kqueue_cmd_dir, "*kqueue-linux_write.json", native_dir / "kqueue_linux_write.c", (), (), "base", "linux_write.o"),
        ("linux_read", kqueue_cmd_dir, "*kqueue-linux_read.json", native_dir / "kqueue_linux_read.c", (), (), "base", "linux_read.o"),
        ("common_filter", kqueue_cmd_dir, "*kqueue-common_filter.json", native_dir / "kqueue_common_filter.c", (), (), "base", "common_filter.o"),
        ("common_kqueue", kqueue_cmd_dir, "*kqueue-common_kqueue.json", native_dir / "kqueue_common_kqueue.c", (), (), "base", "common_kqueue.o"),
        ("filesystem", cmd_dir, "*base-filesystem.json", converted_filesystem, (), (native_dir,), "base", "filesystem.o"),
        ("kernel_init", cmd_dir, "*base-kernel_init.json", converted_kernel_init, (), (native_dir,), "base", "kernel_init.o"),
        ("spawnattr", cmd_dir, "*base-spawnattr.json", native_dir / "spawnattr.c", (), (native_dir,), "base", "spawnattr.o"),
        ("spawn_ports", cmd_dir, "*base-spawn_ports.json", native_dir / "spawn_ports.c", (), (native_dir,), "base", "spawn_ports.o"),
        ("pthread_compat", cmd_dir, "*base-pthread_compat.json", native_dir / "pthread_compat.c", (), (native_dir,), "base", "pthread_compat.o"),
        ("workqueue", cmd_dir, "*base-workqueue.json", native_dir / "workqueue.c", (WORKQUEUE_EVENT_DEFINE,), (native_dir,), "base", "workqueue.o"),
        ("workloop", cmd_dir, "*base-workloop.json", native_dir / "workloop.c", tuple(workloop_defines), (native_dir,), "base", "workloop.o"),
        ("kernel_filesystem", cmd_dir, "*kernel-filesystem.json", converted_filesystem, (), (native_dir,), "kernel", "filesystem.o"),
        ("kernel_filesystem_identity", cmd_dir, "*kernel-filesystem_identity.json", native_dir / "filesystem_identity.c", (FILESYSTEM_IDENTITY_CACHE_DEFINE,), (native_dir,), "kernel", "filesystem_identity.o"),
        ("kernel_dispatch", cmd_dir, "*kernel-filesystem_private_dispatch.json", converted_dispatch, (), (native_dir,), "kernel", "filesystem_private_dispatch.o"),
        ("kernel_interpose_host", cmd_dir, "*kernel-interpose-host.json", native_dir / "filesystem_api_interpose.c", (), (native_dir,), "kernel", "interpose-host.o"),
        ("kernel_interpose_sim", cmd_dir, "*kernel-interpose-sim.json", native_dir / "filesystem_api_interpose.c", (), (native_dir,), "kernel", "interpose-sim.o"),
    )

    valid_units = {spec[0] for spec in compile_specs} | {"*"}
    if isinstance(extra_defines, Mapping):
        unknown_units = sorted(set(extra_defines) - valid_units)
        if unknown_units:
            raise ValueError(f"Unknown unit(s) in extra_defines: {unknown_units}")

    def _unit_extra_defines(unit: str) -> tuple[str, ...]:
        if extra_defines is None:
            return ()
        if isinstance(extra_defines, Mapping):
            return tuple(extra_defines.get("*", ())) + tuple(extra_defines.get(unit, ()))
        if isinstance(extra_defines, str):
            return (extra_defines,)
        return tuple(extra_defines)

    records: dict[str, dict] = {}
    built_base_objects: dict[str, Path] = {}
    built_kernel_objects: dict[str, Path] = {}
    for unit, unit_cmd_dir, pattern, src_path, extra_defs, extra_incs, link_group, obj_key in compile_specs:
        recorded = _load_recorded_command(unit_cmd_dir, pattern)
        quote_incs: tuple[Path, ...] = ()
        if unit in (
            "common_map",
            "linux_fs",
            "linux_platform",
            "linux_vnode",
            "linux_write",
            "linux_read",
            "common_filter",
            "common_kqueue",
        ):
            incs: list[Path] = []
            for tok in recorded:
                if tok.startswith("-I") and tok.endswith("/src/common"):
                    common_dir = Path(tok[2:])
                    incs.extend([common_dir, common_dir.parent])
            quote_incs = tuple(dict.fromkeys(incs))
        obj_path = work_dir / f"{unit}.o"
        dep_path = work_dir / f"{unit}.o.d"
        combined_defs = tuple(dict.fromkeys((*extra_defs, *_unit_extra_defines(unit))))
        cmd = rewrite_compile_command(
            recorded,
            src_path=src_path,
            obj_path=obj_path,
            dep_path=dep_path,
            extra_defines=combined_defs,
            extra_includes=extra_incs,
            quote_includes=quote_incs,
            opt_level="-O2",
        )
        rec = _run_cmd(cmd)
        rec["object_sha256"] = p1.sha256_file(obj_path)
        records[f"compile_{unit}"] = rec
        if link_group == "base":
            built_base_objects[obj_key] = obj_path
        else:
            built_kernel_objects[obj_key] = obj_path

    linked = work_dir / "linked.dylib"
    base_link_cmd = rewrite_base_link_command(
        _load_recorded_command(cmd_dir, "*base-link.json"),
        object_overrides=built_base_objects,
        out_dylib=linked,
        work_dir=work_dir,
    )
    records["link_base"] = _run_cmd(base_link_cmd)

    out_base = work_dir / "libxsim_kernel_base.dylib"
    out_base_sim = work_dir / "libxsim_kernel_base_sim.dylib"
    shutil.copyfile(linked, out_base)
    shutil.copyfile(linked, out_base_sim)
    set_platform(out_base_sim, 7)

    platform1 = work_dir / "libxsim_kernel_base_sim-platform1.dylib"
    shutil.copyfile(out_base_sim, platform1)
    set_platform(platform1, 1)

    out_kernel = work_dir / "libxsim_kernel.dylib"
    out_kernel_sim = work_dir / "libxsim_kernel_sim.dylib"
    host_kernel_objects = {
        "filesystem.o": built_kernel_objects["filesystem.o"],
        "filesystem_identity.o": built_kernel_objects["filesystem_identity.o"],
        "filesystem_private_dispatch.o": built_kernel_objects["filesystem_private_dispatch.o"],
        "interpose-host.o": built_kernel_objects["interpose-host.o"],
    }
    sim_kernel_objects = {
        "filesystem.o": built_kernel_objects["filesystem.o"],
        "filesystem_identity.o": built_kernel_objects["filesystem_identity.o"],
        "filesystem_private_dispatch.o": built_kernel_objects["filesystem_private_dispatch.o"],
        "interpose-sim.o": built_kernel_objects["interpose-sim.o"],
    }
    records["link_kernel"] = _run_cmd(
        rewrite_kernel_link_command(
            _load_recorded_command(cmd_dir, "*kernel-link-libxsim_kernel.dylib.json"),
            orig_base_suffix="/adapters/libxsim_kernel_base.dylib",
            new_base=out_base,
            out_dylib=out_kernel,
            work_dir=work_dir,
            object_overrides=host_kernel_objects,
        )
    )
    records["link_kernel_sim"] = _run_cmd(
        rewrite_kernel_link_command(
            _load_recorded_command(cmd_dir, "*kernel-link-libxsim_kernel_sim.dylib.json"),
            orig_base_suffix="/libxsim_kernel_base_sim-platform1.dylib",
            new_base=platform1,
            out_dylib=out_kernel_sim,
            work_dir=work_dir,
            object_overrides=sim_kernel_objects,
        )
    )
    set_platform(out_kernel_sim, 7)

    outputs = {
        "libxsim_kernel_base.dylib": out_base,
        "libxsim_kernel_base_sim.dylib": out_base_sim,
        "libxsim_kernel.dylib": out_kernel,
        "libxsim_kernel_sim.dylib": out_kernel_sim,
    }
    (work_dir / "commands-used.json").write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
    return outputs, records


def _unfreeze_tree(root: Path) -> None:
    if not root.exists():
        return
    for p in [root, *root.rglob("*")]:
        if p.is_symlink():
            continue
        mode = p.stat().st_mode
        p.chmod(mode | (0o700 if p.is_dir() else 0o200))


def assemble_bundle(
    *,
    bundle_dir: Path,
    client_bundle: Path,
    v1_base: Path,
    step6d_parent: Path,
    darlingserver: Path,
    receipt_path: Path,
    adapter_outputs: dict[str, Path],
    adapter_records: dict[str, dict],
    mldr_mode: str = "auto",
    controller_from_repo: bool = False,
    force: bool = False,
) -> tuple[str, dict]:
    """Assemble and freeze the complete Wave 3 bundle directory."""
    if bundle_dir.exists():
        if not force:
            raise FileExistsError(f"Output bundle already exists: {bundle_dir}")
        _unfreeze_tree(bundle_dir)
        shutil.rmtree(bundle_dir)

    client_snap_sha, client_manifest = p1.verify_bundle(client_bundle)
    if client_bundle.resolve() == v1_base.resolve():
        v1_snap_sha = client_snap_sha
    else:
        v1_snap_sha, _ = p1.verify_bundle(v1_base)
    step6d_snap_sha, step6d_manifest = p1.verify_bundle(step6d_parent)

    dserver_sha = p1.sha256_file(darlingserver)
    receipt_sha = p1.sha256_file(receipt_path)
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    if receipt.get("darlingserver_sha256") != dserver_sha:
        raise ValueError(
            f"darlingserver SHA {dserver_sha} != receipt SHA {receipt.get('darlingserver_sha256')}"
        )

    mldr_origin_label, mldr_path, mldr_sha = resolve_mldr_source(
        darlingserver=darlingserver,
        v1_base=v1_base,
        client_bundle=client_bundle,
        mode=mldr_mode,
    )

    bundle_dir.mkdir(parents=True)
    copied_dirs = {"controller", "helpers"}
    for item in step6d_parent.iterdir():
        if item.name == "provider":
            continue
        if item.name in copied_dirs:
            shutil.copytree(item.resolve(), bundle_dir / item.name, symlinks=True)
        else:
            (bundle_dir / item.name).symlink_to(
                os.path.relpath(item.resolve(), bundle_dir),
                target_is_directory=item.is_dir(),
            )
    if controller_from_repo:
        ctrl_tools = bundle_dir / "controller/tools"
        _unfreeze_tree(ctrl_tools)
        shutil.copytree(
            REPO_ROOT / "tools",
            ctrl_tools,
            symlinks=True,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )

    dest_provider = bundle_dir / "provider"
    dest_provider.mkdir()
    origins: dict[str, str] = {}
    client_files: list[str] = []

    for name in sorted(client_manifest["files"]):
        if name == "darlingserver":
            src = darlingserver
        elif name == "mldr":
            src = mldr_path
        elif name in adapter_outputs:
            src = adapter_outputs[name]
        else:
            src = client_bundle / "provider" / name
            client_files.append(name)

        dst = dest_provider / name
        shutil.copyfile(src, dst)
        dst.chmod(0o555 if name in EXECUTABLE_PROVIDER_FILES else 0o444)
        origins[name] = str(src)

    rpc_abi = verify_rpc_abi_alignment(dest_provider)
    files = {name: p1.sha256_file(dest_provider / name) for name in sorted(client_manifest["files"])}
    if files["darlingserver"] != dserver_sha or files["mldr"] != mldr_sha:
        raise RuntimeError("Copied darlingserver/mldr hash verification failed")

    adapter_compiler_flags = {
        key: rec["command"] for key, rec in adapter_records.items()
    }
    snapshot_payload = {
        "files": files,
        "runtime_apple_files_modified": False,
        "qualification": (
            "Wave 3 candidate (v1/b1 ABI-matched clients + Wave 3 catalog darlingserver + "
            "perf-r11 event5 O2 adapters); offline verified, live boot pending"
        ),
        "parent_snapshot_sha256": step6d_snap_sha,
        "client_bundle_snapshot_sha256": client_snap_sha,
        "v1_b1_snapshot_sha256": v1_snap_sha,
        "rpc_abi_verified": True,
        "rpc_abi_callnums": rpc_abi,
        "catalog_snapshot_sha256": receipt.get("catalog_sha256"),
        "dserver_build_receipt_sha256": receipt_sha,
        "darlingserver_sha256": dserver_sha,
        "mldr_source": mldr_origin_label,
        "mldr_sha256": mldr_sha,
        "client_files": client_files,
        "adapter_rebuilt_files": list(ADAPTER_DYLIB_NAMES),
        "adapter_compiler_flags": adapter_compiler_flags,
        "controller_from_repo": bool(controller_from_repo),
        "composition": {
            "client_bundle": str(client_bundle),
            "v1_base": str(v1_base),
            "step6d_parent": str(step6d_parent),
            "controller_source": str((step6d_parent / "controller").resolve()),
            "controller_tools_override": str(REPO_ROOT / "tools") if controller_from_repo else None,
            "helpers_source": str((step6d_parent / "helpers").resolve()),
            "darlingserver": str(darlingserver),
            "dserver_receipt": str(receipt_path),
            "server_source": receipt.get("source"),
            "server_source_head": receipt.get("source_head"),
            "catalog": receipt.get("catalog"),
            "catalog_sha256": receipt.get("catalog_sha256"),
            "patch": receipt.get("patch"),
            "patch_sha256": receipt.get("patch_sha256"),
            "dserver_compile_flags": receipt.get("compile_flags"),
            "parent_composition": step6d_manifest.get("composition", {}),
            "origin": origins,
        },
    }
    snap_path = dest_provider / "snapshot.json"
    snap_path.write_text(json.dumps(snapshot_payload, indent=2) + "\n", encoding="utf-8")
    p1.freeze_tree(dest_provider)
    p1.freeze_tree(bundle_dir / "helpers")

    snap_sha, _ = p1.verify_bundle(bundle_dir)

    helpers_snap = bundle_dir / "helpers/snapshot.json"
    bundle_manifest = {
        "bundle": str(bundle_dir),
        "provider_snapshot_sha256": snap_sha,
        "helpers_snapshot_sha256": p1.sha256_file(helpers_snap) if helpers_snap.is_file() else None,
        "client_bundle_snapshot_sha256": client_snap_sha,
        "v1_b1_snapshot_sha256": v1_snap_sha,
        "parent_snapshot_sha256": step6d_snap_sha,
        "rpc_abi_verified": True,
        "dserver_build_receipt_sha256": receipt_sha,
        "darlingserver_sha256": dserver_sha,
        "mldr_source": mldr_origin_label,
        "mldr_sha256": mldr_sha,
        "client_files": client_files,
        "runtime_apple_files_modified": False,
        "adapter_rebuilt_files": list(ADAPTER_DYLIB_NAMES),
        "controller_from_repo": bool(controller_from_repo),
        "provider_files": files,
    }
    manifest_path = bundle_dir / "wave3-bundle-manifest.json"
    manifest_path.write_text(json.dumps(bundle_manifest, indent=2) + "\n", encoding="utf-8")
    manifest_path.chmod(0o444)
    return snap_sha, bundle_manifest


def build_wave3_bundle(
    *,
    client_bundle: Path = DEFAULT_CLIENT_BUNDLE,
    v1_base: Path = DEFAULT_V1_BASE,
    step6d_parent: Path = DEFAULT_STEP6D_PARENT,
    darlingserver: Path = DEFAULT_DARLINGSERVER,
    receipt_path: Path = DEFAULT_RECEIPT,
    out_root: Path = DEFAULT_OUT_ROOT,
    mldr_mode: str = "auto",
    local_handoff: bool = True,
    extra_defines: Mapping[str, Sequence[str]] | Sequence[str] | None = None,
    controller_from_repo: bool = False,
    force: bool = False,
    check_disk_floor: bool = True,
) -> dict:
    """Build O2 event5 adapters and assemble the frozen Wave 3 b-fix bundle."""
    started = time.time()
    if check_disk_floor:
        subprocess.run([sys.executable, str(REPO_ROOT / "tools/disk_floor.py")], check=True)

    work_dir = out_root / "adapters-build"
    if work_dir.exists():
        if not force:
            raise FileExistsError(f"Adapter work directory already exists: {work_dir}")
        shutil.rmtree(work_dir)

    adapter_outputs, adapter_records = build_kernel_adapters(
        v1_base=v1_base,
        work_dir=work_dir,
        repo_root=REPO_ROOT,
        local_handoff=local_handoff,
        extra_defines=extra_defines,
    )
    bundle_dir = out_root / "b-fix"
    snap_sha, bundle_manifest = assemble_bundle(
        bundle_dir=bundle_dir,
        client_bundle=client_bundle,
        v1_base=v1_base,
        step6d_parent=step6d_parent,
        darlingserver=darlingserver,
        receipt_path=receipt_path,
        adapter_outputs=adapter_outputs,
        adapter_records=adapter_records,
        mldr_mode=mldr_mode,
        controller_from_repo=controller_from_repo,
        force=force,
    )
    receipt = {
        **bundle_manifest,
        "adapters_work_dir": str(work_dir),
        "commands_used_json": str(work_dir / "commands-used.json"),
        "local_handoff": local_handoff,
        "controller_from_repo": bool(controller_from_repo),
        "elapsed_seconds": time.time() - started,
    }
    receipt_out = out_root / "bundle-build-receipt.json"
    receipt_out.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client-bundle", type=Path, default=DEFAULT_CLIENT_BUNDLE)
    parser.add_argument("--v1-base", type=Path, default=DEFAULT_V1_BASE)
    parser.add_argument("--step6d-parent", type=Path, default=DEFAULT_STEP6D_PARENT)
    parser.add_argument("--darlingserver", type=Path, default=DEFAULT_DARLINGSERVER)
    parser.add_argument("--receipt", type=Path, default=DEFAULT_RECEIPT)
    parser.add_argument("--out-root", type=Path, default=DEFAULT_OUT_ROOT)
    parser.add_argument("--mldr-source", choices=("auto", "v1", "client"), default="auto")
    parser.add_argument("--local-handoff", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--controller-from-repo", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--skip-disk-floor", action="store_true")
    args = parser.parse_args(argv)

    result = build_wave3_bundle(
        client_bundle=args.client_bundle,
        v1_base=args.v1_base,
        step6d_parent=args.step6d_parent,
        darlingserver=args.darlingserver,
        receipt_path=args.receipt,
        out_root=args.out_root,
        mldr_mode=args.mldr_source,
        local_handoff=args.local_handoff,
        controller_from_repo=args.controller_from_repo,
        force=args.force,
        check_disk_floor=not args.skip_disk_floor,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
