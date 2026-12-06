#!/usr/bin/env python3
"""Zero-Docker -O2 incremental rebuild of hot v1/b1 Darling clients and host-launchd."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import time

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import build_dserver_perf_phase1 as p1
from tools import build_step6_wave3_bundle as w3

DEFAULT_V1_BASE = Path("/mnt/DATA/xsim-linux-cache/v1/b1")
DEFAULT_DARLING_SRC = Path("/mnt/DATA/xsim-linux-cache/rb1/darling")
DEFAULT_OUT_ROOT = Path("/mnt/DATA/xsim-linux-cache/v1-o2-clients")
DEFAULT_KERNEL_PATCHES: tuple[Path, ...] = (
    REPO_ROOT / "native/patches/darling-libsystem-kernel-madvise-align.patch",
    REPO_ROOT / "native/patches/darling-libsystem-kernel-xattr-user.patch",
    REPO_ROOT / "native/patches/darling-libsystem-kernel-setattrlist-fndrinfo.patch",
    REPO_ROOT / "native/patches/darling-libsystem-kernel-pthread-canceled.patch",
    REPO_ROOT / "native/patches/darling-libsystem-kernel-persona-enosys.patch",
    REPO_ROOT / "native/patches/darling-libsystem-kernel-getattrlistbulk-xsim.patch",
    REPO_ROOT / "native/patches/darling-libsystem-kernel-dyld-addfilesigs-rpc.patch",
    REPO_ROOT / "native/patches/darling-libsystem-kernel-work-interval-ctl.patch",
    REPO_ROOT / "native/patches/darling-libsystem-kernel-proc-info-extended-id.patch",
    REPO_ROOT / "native/patches/darling-libsystem-kernel-guarded-fd.patch",
    REPO_ROOT / "native/patches/darling-libsystem-kernel-networking.patch",
)
DEFAULT_PATCHES = DEFAULT_KERNEL_PATCHES
DEFAULT_LIBPLATFORM_PATCHES: tuple[Path, ...] = (
    REPO_ROOT / "native/patches/darling-libplatform-fast-string.patch",
)
DEFAULT_MLDR_PATCHES: tuple[Path, ...] = (
    REPO_ROOT / "native/patches/mldr-commpage-ncpus-floor.patch",
    REPO_ROOT / "native/patches/mldr-copy-args-to-stack.patch",
)
DEFAULT_CODESIGN_SOURCE = REPO_ROOT / "native/codesign.c"

REBUILT_O2_FILES = (
    "libsystem_platform.dylib",
    "dyld",
    "libsystem_kernel.dylib",
    "libsystem_pthread.dylib",
    "host-launchd",
)

_OPT_TOKEN_RE = re.compile(r"^-O(?:[0-9sgz]|fast)?$|^--optimize(?:=.*)?$")
_FLAGS_LINE_RE = re.compile(r"^(C_FLAGS|CXX_FLAGS)\s*=\s*(.*)$")
_BUILD_OUT_LINE_RE = re.compile(r"^(src/\S+\.(?:o|a|dylib)|src/\S+/(?:dyld|mldr)):")


@dataclass(frozen=True)
class DarlingTargetSpec:
    """One CMake Makefile target and its CMakeFiles directory inside darling/build."""

    name: str
    cmake_dir: str
    output_rel: str | None = None


# Ordered in strict /fast build phases: object/leaf libs -> static archives -> final binaries.
DARLING_BUILD_PHASES: tuple[tuple[DarlingTargetSpec, ...], ...] = (
    (
        DarlingTargetSpec("platform_32bit", "src/external/libplatform/CMakeFiles/platform_32bit.dir"),
        DarlingTargetSpec("platform_64bit", "src/external/libplatform/CMakeFiles/platform_64bit.dir"),
        DarlingTargetSpec("platform_obj", "src/external/libplatform/CMakeFiles/platform_obj.dir"),
        DarlingTargetSpec("system_pthread_obj", "src/external/libpthread/src/CMakeFiles/system_pthread_obj.dir"),
        DarlingTargetSpec(
            "libsyscall_64",
            "src/external/xnu/darling/src/libsystem_kernel/libsyscall/CMakeFiles/libsyscall_64.dir",
        ),
        DarlingTargetSpec(
            "libsyscall",
            "src/external/xnu/darling/src/libsystem_kernel/libsyscall/CMakeFiles/libsyscall.dir",
        ),
        DarlingTargetSpec(
            "libsyscall_dynamic",
            "src/external/xnu/darling/src/libsystem_kernel/libsyscall/CMakeFiles/libsyscall_dynamic.dir",
        ),
        DarlingTargetSpec(
            "emulation",
            "src/external/xnu/darling/src/libsystem_kernel/emulation/CMakeFiles/emulation.dir",
        ),
        DarlingTargetSpec(
            "emulation_dyld",
            "src/external/xnu/darling/src/libsystem_kernel/emulation/CMakeFiles/emulation_dyld.dir",
        ),
        DarlingTargetSpec("libsimple_darling", "src/libsimple-darling/CMakeFiles/libsimple_darling.dir"),
        # Keep unwind_static as-is (-O0): clang -O2 emits l_reltable.* in libunwind.cpp,
        # which x86_64-apple-darwin20-ld rejects under -fixup_chains ("chained binds not implemented yet").
        DarlingTargetSpec("system_duct_static", "src/duct/src/CMakeFiles/system_duct_static.dir"),
    ),
    (
        DarlingTargetSpec("platform_static64", "src/external/libplatform/CMakeFiles/platform_static64.dir"),
        DarlingTargetSpec("pthread_static", "src/external/libpthread/src/CMakeFiles/pthread_static.dir"),
        DarlingTargetSpec(
            "system_kernel_static64",
            "src/external/xnu/darling/src/libsystem_kernel/CMakeFiles/system_kernel_static64.dir",
        ),
    ),
    (
        DarlingTargetSpec(
            "platform",
            "src/external/libplatform/CMakeFiles/platform.dir",
            "src/external/libplatform/libsystem_platform.dylib",
        ),
        DarlingTargetSpec(
            "system_pthread",
            "src/external/libpthread/src/CMakeFiles/system_pthread.dir",
            "src/external/libpthread/src/libsystem_pthread.dylib",
        ),
        DarlingTargetSpec(
            "system_kernel",
            "src/external/xnu/darling/src/libsystem_kernel/CMakeFiles/system_kernel.dir",
            "src/external/xnu/darling/src/libsystem_kernel/libsystem_kernel.dylib",
        ),
        DarlingTargetSpec(
            "system_loader",
            "src/external/dyld/CMakeFiles/system_loader.dir",
            "src/external/dyld/dyld",
        ),
    ),
)

ALL_DARLING_TARGETS: tuple[DarlingTargetSpec, ...] = tuple(
    spec for phase in DARLING_BUILD_PHASES for spec in phase
)
MLDR_TARGET = DarlingTargetSpec(
    "mldr",
    "src/startup/mldr/CMakeFiles/mldr.dir",
    "src/startup/mldr/mldr",
)


def _split_make_tokens(rhs: str) -> list[str]:
    """Split a Make variable value into tokens while preserving quote syntax verbatim."""
    tokens: list[str] = []
    cur: list[str] = []
    quote: str | None = None
    escaped = False
    for ch in rhs:
        if escaped:
            cur.append(ch)
            escaped = False
        elif ch == "\\" and quote != "'":
            cur.append(ch)
            escaped = True
        elif quote is not None:
            cur.append(ch)
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            cur.append(ch)
            quote = ch
        elif ch.isspace():
            if cur:
                tokens.append("".join(cur))
                cur.clear()
        else:
            cur.append(ch)
    if cur:
        tokens.append("".join(cur))
    return tokens


def _unquote_token(token: str) -> str:
    if len(token) >= 2 and token[0] == token[-1] and token[0] in ("'", '"'):
        return token[1:-1]
    return token


def rewrite_flags_make_for_o2(text: str) -> str:
    """Rewrite only C_FLAGS and CXX_FLAGS lines in CMake flags.make to enforce -O2."""
    out_lines: list[str] = []
    for raw_line in text.splitlines(keepends=True):
        eol = ""
        if raw_line.endswith("\r\n"):
            line, eol = raw_line[:-2], "\r\n"
        elif raw_line.endswith("\n"):
            line, eol = raw_line[:-1], "\n"
        else:
            line = raw_line

        match = _FLAGS_LINE_RE.match(line)
        if not match:
            out_lines.append(raw_line)
            continue

        var_name, rhs = match.group(1), match.group(2)
        kept = [
            tok for tok in _split_make_tokens(rhs)
            if not _OPT_TOKEN_RE.match(_unquote_token(tok))
        ]
        kept.append("-O2")
        out_lines.append(f"{var_name} = {' '.join(kept)}{eol}")
    return "".join(out_lines)


def collect_target_outputs(build_dir: Path, targets: tuple[DarlingTargetSpec, ...] = ALL_DARLING_TARGETS) -> list[Path]:
    """Return unique existing .o/.a/.dylib/dyld output paths declared by targeted build.make files."""
    seen: set[Path] = set()
    outputs: list[Path] = []
    for spec in targets:
        bm_path = build_dir / spec.cmake_dir / "build.make"
        if not bm_path.is_file():
            raise FileNotFoundError(f"Missing target build.make: {bm_path}")
        for line in bm_path.read_text(encoding="utf-8").splitlines():
            match = _BUILD_OUT_LINE_RE.match(line)
            if not match:
                continue
            out_path = build_dir / match.group(1)
            if out_path not in seen:
                seen.add(out_path)
                if out_path.exists():
                    outputs.append(out_path)
    return outputs


def verify_o2_build_log(log_text: str) -> dict[str, int]:
    """Verify every C/C++/ObjC compile in VERBOSE=1 make output uses -O2 and no other -O flag."""
    cc_compiles = 0
    asm_compiles = 0
    for line in log_text.splitlines():
        if "/usr/bin/clang" not in line or " -c " not in line:
            continue
        cmd_part = line.split("&&", 1)[1].strip() if "&&" in line else line.strip()
        tokens = shlex.split(cmd_part)
        if not tokens or Path(tokens[0]).name not in ("clang", "clang++"):
            continue
        if "-c" not in tokens:
            continue
        c_idx = tokens.index("-c")
        if c_idx + 1 >= len(tokens):
            continue
        src = tokens[c_idx + 1]
        if src.endswith((".S", ".s")):
            asm_compiles += 1
            continue
        opt_flags = [tok for tok in tokens if _OPT_TOKEN_RE.match(tok)]
        if "-O2" not in opt_flags or any(tok != "-O2" for tok in opt_flags):
            raise ValueError(f"Non-O2 optimization flags on {src}: opt_flags={opt_flags} cmd={cmd_part}")
        cc_compiles += 1
    if cc_compiles < 1:
        raise ValueError("No C/C++ compile commands observed in build log")
    return {"cc_compiles": cc_compiles, "asm_compiles": asm_compiles}


def _replace_flag_value(tokens: list[str], flag: str, value: str) -> list[str]:
    out = list(tokens)
    idx = out.index(flag)
    if idx + 1 >= len(out):
        raise ValueError(f"Missing value after {flag}")
    out[idx + 1] = value
    return out


def _rewrite_launchd_compile(recorded_cmd: list[str], work_dir: Path) -> list[str]:
    """Rewrite a recorded v1/b1 host-launchd compile command for -O2 into work_dir."""
    cmd = p1.ensure_opt_level(list(recorded_cmd), "-O2")
    old_obj = Path(cmd[cmd.index("-o") + 1])
    new_obj = work_dir / old_obj.name
    cmd = _replace_flag_value(cmd, "-o", str(new_obj))
    if "-MF" in cmd:
        cmd = _replace_flag_value(cmd, "-MF", str(work_dir / f"{old_obj.name}.d"))
    if "-MT" in cmd:
        cmd = _replace_flag_value(cmd, "-MT", str(new_obj))
    if "-O2" not in cmd or any(tok != "-O2" and _OPT_TOKEN_RE.match(tok) for tok in cmd):
        raise ValueError(f"Failed to enforce -O2 in host-launchd compile command: {cmd}")
    return cmd


def _rewrite_launchd_link(recorded_cmd: list[str], work_dir: Path, out_bin: Path) -> list[str]:
    """Rewrite recorded 030-launchd-link.json to consume rebuilt .o files in work_dir."""
    rewritten: list[str] = []
    replaced_objs: list[str] = []
    skip_next = False
    for idx, tok in enumerate(recorded_cmd):
        if skip_next:
            skip_next = False
            continue
        if tok == "-o":
            rewritten.extend(["-o", str(out_bin)])
            skip_next = True
            continue
        if tok.endswith(".o"):
            candidate = work_dir / Path(tok).name
            if not candidate.is_file():
                raise FileNotFoundError(f"Missing rebuilt host-launchd object: {candidate}")
            rewritten.append(str(candidate))
            replaced_objs.append(candidate.name)
            continue
        rewritten.append(tok)
    if len(replaced_objs) != 15:
        raise ValueError(f"Expected 15 host-launchd object inputs, got {len(replaced_objs)}: {replaced_objs}")
    return rewritten


def rebuild_host_launchd_o2(v1_base: Path, work_dir: Path, logs_dir: Path) -> tuple[Path, dict]:
    """Rebuild host-launchd at -O2 directly on the host from v1/b1 recorded commands."""
    cmd_dir = v1_base / "logs/host/commands"
    compile_logs = sorted(
        p for p in cmd_dir.glob("*-launchd-*.json")
        if p.name != "030-launchd-link.json" and not p.name.startswith(("001-", "002-", "003-", "004-", "005-",
            "006-", "007-", "008-", "009-", "010-", "011-", "012-", "013-", "014-"))
    )
    if len(compile_logs) != 15:
        raise RuntimeError(f"Expected 15 host-launchd compile logs in {cmd_dir}, found {len(compile_logs)}")

    work_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict] = []
    started = time.monotonic()
    for log_path in compile_logs:
        rec = json.loads(log_path.read_text(encoding="utf-8"))
        cmd = _rewrite_launchd_compile(rec["command"], work_dir)
        res = subprocess.run(cmd, cwd=work_dir, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"host-launchd compile failed ({log_path.name}):\n{res.stderr}")
        records.append({"source_log": log_path.name, "command": cmd, "exit_code": res.returncode})

    link_log = cmd_dir / "030-launchd-link.json"
    link_rec = json.loads(link_log.read_text(encoding="utf-8"))
    out_bin = work_dir / "host-launchd"
    link_cmd = _rewrite_launchd_link(link_rec["command"], work_dir, out_bin)
    link_res = subprocess.run(link_cmd, cwd=work_dir, capture_output=True, text=True)
    if link_res.returncode != 0:
        raise RuntimeError(f"host-launchd link failed:\n{link_res.stderr}")
    records.append({"source_log": link_log.name, "command": link_cmd, "exit_code": link_res.returncode})

    (logs_dir / "host-launchd-commands.json").write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
    return out_bin, {
        "compile_units": len(compile_logs),
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "output": str(out_bin),
    }


def _verify_xnu_source(xnu_dir: Path, patches: tuple[Path, ...] = ()) -> None:
    """Verify patched libsystem_kernel source invariants without modifying darling_src."""
    syscall_table = xnu_dir / "darling/src/libsystem_kernel/emulation/src/xnu_syscall/bsd/bsd_syscall_table.c"
    if not syscall_table.is_file():
        raise FileNotFoundError(f"Missing bsd_syscall_table.c: {syscall_table}")
    table_text = syscall_table.read_text(encoding="utf-8")
    if "[494] = sys_persona," not in table_text or "return -ENOSYS;" not in table_text:
        raise RuntimeError(f"bsd_syscall_table.c missing syscall 494 persona -ENOSYS stub: {syscall_table}")
    if (
        "extern void xsim_sys_getattrlistbulk(void);" not in table_text
        or "[461] = xsim_sys_getattrlistbulk," not in table_text
    ):
        raise RuntimeError(
            f"bsd_syscall_table.c missing syscall 461 xsim_sys_getattrlistbulk wiring: {syscall_table}"
        )
    if any(p.name == "darling-libsystem-kernel-work-interval-ctl.patch" for p in patches):
        if "[499] = sys_work_interval_ctl," not in table_text:
            raise RuntimeError(
                f"bsd_syscall_table.c missing syscall 499 sys_work_interval_ctl wiring: {syscall_table}"
            )
    if any(p.name == "darling-libsystem-kernel-proc-info-extended-id.patch" for p in patches):
        if "[545] = sys_proc_info_extended_id," not in table_text:
            raise RuntimeError(
                f"bsd_syscall_table.c missing syscall 545 sys_proc_info_extended_id wiring: {syscall_table}"
            )
        proc_info = xnu_dir / "darling/src/libsystem_kernel/emulation/src/xnu_syscall/bsd/impl/misc/proc_info.c"
        if not proc_info.is_file():
            raise FileNotFoundError(f"Missing proc_info.c: {proc_info}")
        proc_info_text = proc_info.read_text(encoding="utf-8")
        for token in ("XSIM_DSERVER_CALLNUM_PROC_VERIFY_ID", "__bsd_syscall_table[336]"):
            if token not in proc_info_text:
                raise RuntimeError(f"proc_info.c missing {token!r}: {proc_info}")
        vchroot_userspace = xnu_dir / "darling/src/libsystem_kernel/emulation/src/linux_premigration/vchroot_userspace.c"
        if not vchroot_userspace.is_file():
            raise FileNotFoundError(f"Missing vchroot_userspace.c: {vchroot_userspace}")
        vc_text = vchroot_userspace.read_text(encoding="utf-8")
        unexpand_idx = vc_text.find("vchroot_unexpand(")
        if unexpand_idx < 0 or "if (prefix_path_len == -1)" not in vc_text[unexpand_idx:]:
            raise RuntimeError(f"vchroot_userspace.c missing lazy init_vchroot_path() in vchroot_unexpand: {vchroot_userspace}")
        for rel_stat in ("statfs.c", "fstatfs.c"):
            stat_path = xnu_dir / "darling/src/libsystem_kernel/emulation/src/xnu_syscall/bsd/impl/stat" / rel_stat
            if not stat_path.is_file():
                raise FileNotFoundError(f"Missing {rel_stat}: {stat_path}")
            if "vchroot_unexpand(&uargs)" not in stat_path.read_text(encoding="utf-8"):
                raise RuntimeError(f"{rel_stat} missing vchroot_unexpand(&uargs): {stat_path}")
    if any(p.name == "darling-libsystem-kernel-guarded-fd.patch" for p in patches):
        for entry in (
            "[444] = sys_change_fdguard_np,",
            "[484] = sys_guarded_open_dprotected_np,",
            "[485] = sys_guarded_write_np,",
            "[486] = sys_guarded_pwrite_np,",
            "[487] = sys_guarded_writev_np,",
        ):
            if entry not in table_text:
                raise RuntimeError(
                    f"bsd_syscall_table.c missing guarded-FD entry {entry!r}: {syscall_table}"
                )
        for rel_guarded in (
            "guarded_open_np.c",
            "guarded_close_np.c",
            "guarded_kqueue_np.c",
        ):
            g_path = xnu_dir / "darling/src/libsystem_kernel/emulation/src/xnu_syscall/bsd/impl/guarded" / rel_guarded
            if not g_path.is_file():
                raise FileNotFoundError(f"Missing {rel_guarded}: {g_path}")
            if "*guardid = 0;" in g_path.read_text(encoding="utf-8"):
                raise RuntimeError(f"{rel_guarded} still mutates caller *guardid: {g_path}")
        pfchdir_path = (
            xnu_dir
            / "darling/src/libsystem_kernel/emulation/src/xnu_syscall/bsd/impl/bsdthread/pthread_fchdir.c"
        )
        if not pfchdir_path.is_file():
            raise FileNotFoundError(f"Missing pthread_fchdir.c: {pfchdir_path}")
        pfchdir_text = pfchdir_path.read_text(encoding="utf-8")
        if "LINUX_F_DUPFD_CLOEXEC" not in pfchdir_text or "sys_dup(newfd)" in pfchdir_text:
            raise RuntimeError(
                f"pthread_fchdir.c missing LINUX_F_DUPFD_CLOEXEC guarded-FD fix: {pfchdir_path}"
            )
    if any(p.name == "darling-libsystem-kernel-networking.patch" for p in patches):
        for entry in (
            "[447] = sys_connectx,",
            "[448] = sys_disconnectx,",
            "[501] = sys_necp_open,",
            "[502] = sys_necp_client_action,",
        ):
            if entry not in table_text:
                raise RuntimeError(
                    f"bsd_syscall_table.c missing networking entry {entry!r}: {syscall_table}"
                )
        for rel_net in (
            "include/xnu_syscall/bsd/helper/network/xsim_net_linux.h",
            "include/xnu_syscall/bsd/helper/network/xsim_necp_impl.h",
            "include/xnu_syscall/bsd/helper/network/xsim_pfroute_impl.h",
        ):
            net_path = xnu_dir / "darling/src/libsystem_kernel/emulation" / rel_net
            if not net_path.is_file():
                raise FileNotFoundError(f"Missing networking header: {net_path}")
        sock_c = xnu_dir / "darling/src/libsystem_kernel/emulation/src/xnu_syscall/bsd/impl/network/socket.c"
        if "case PF_ROUTE:" not in sock_c.read_text(encoding="utf-8"):
            raise RuntimeError(f"socket.c missing PF_ROUTE handler: {sock_c}")
        write_c = xnu_dir / "darling/src/libsystem_kernel/emulation/src/xnu_syscall/bsd/impl/unistd/write.c"
        if "xsim_pfroute_try_write" not in write_c.read_text(encoding="utf-8"):
            raise RuntimeError(f"write.c missing xsim_pfroute_try_write: {write_c}")
        ioctl_sock_c = xnu_dir / "darling/src/libsystem_kernel/emulation/src/xnu_syscall/bsd/helper/ioctl/socket.c"
        if "XSIM_SIOCGIFFUNCTIONALTYPE" not in ioctl_sock_c.read_text(encoding="utf-8"):
            raise RuntimeError(f"ioctl/socket.c missing XSIM_SIOCGIFFUNCTIONALTYPE: {ioctl_sock_c}")
        accept_c = xnu_dir / "darling/src/libsystem_kernel/emulation/src/xnu_syscall/bsd/impl/network/accept.c"
        if "if (from && socklen && *socklen >= 2)" not in accept_c.read_text(encoding="utf-8"):
            raise RuntimeError(f"accept.c missing NULL sockaddr guard: {accept_c}")

    pthread_canceled = xnu_dir / "darling/src/libsystem_kernel/emulation/src/xnu_syscall/bsd/impl/bsdthread/pthread_canceled.c"
    if not pthread_canceled.is_file():
        raise FileNotFoundError(f"Missing pthread_canceled.c: {pthread_canceled}")
    pc_text = pthread_canceled.read_text(encoding="utf-8")
    if "return -ENOSYS;" not in pc_text or "dserver_rpc_pthread_canceled" in pc_text:
        raise RuntimeError(f"pthread_canceled.c missing -ENOSYS short-circuit: {pthread_canceled}")

    darling_fcntl = xnu_dir / "darling/src/libsystem_kernel/emulation/xsim/darling_fcntl.c"
    if not darling_fcntl.is_file():
        raise FileNotFoundError(f"Missing darling_fcntl.c: {darling_fcntl}")
    fcntl_text = darling_fcntl.read_text(encoding="utf-8")
    for token in ("XSIM_DSERVER_CALLNUM_ADDFILESIGS", "try_dserver_addfilesigs"):
        if token not in fcntl_text:
            raise RuntimeError(f"darling_fcntl.c missing {token!r}: {darling_fcntl}")


def prepare_patched_xnu_source(
    darling_src: Path,
    stage_xnu_dir: Path,
    patches: tuple[Path, ...] = DEFAULT_KERNEL_PATCHES,
    *,
    codesign_source: Path | None = DEFAULT_CODESIGN_SOURCE,
) -> dict:
    """Clone src/external/xnu via reflink and apply missing kernel patches + codesign.c cleanly."""
    src_xnu = darling_src / "src/external/xnu"
    if not src_xnu.is_dir():
        raise FileNotFoundError(f"Missing Darling xnu checkout: {src_xnu}")
    for patch_path in patches:
        if not patch_path.is_file():
            raise FileNotFoundError(f"Kernel patch file not found: {patch_path}")
    if codesign_source is not None and not codesign_source.is_file():
        raise FileNotFoundError(f"Codesign source file not found: {codesign_source}")

    if stage_xnu_dir.exists():
        _unfreeze_tree(stage_xnu_dir)
        shutil.rmtree(stage_xnu_dir)
    stage_xnu_dir.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["cp", "-a", "--reflink=auto", str(src_xnu), str(stage_xnu_dir)], check=True)

    patch_records: list[dict] = []
    for patch_path in patches:
        rev = subprocess.run(
            ["git", "-C", str(stage_xnu_dir), "apply", "--reverse", "--check", str(patch_path)],
            capture_output=True,
            text=True,
        )
        if rev.returncode == 0:
            status = "already_applied"
        else:
            subprocess.run(
                ["git", "-C", str(stage_xnu_dir), "apply", "--check", str(patch_path)],
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["git", "-C", str(stage_xnu_dir), "apply", str(patch_path)],
                check=True,
                capture_output=True,
                text=True,
            )
            status = "applied"
        patch_records.append(
            {
                "patch": str(patch_path),
                "sha256": p1.sha256_file(patch_path),
                "status": status,
            }
        )

    _verify_xnu_source(stage_xnu_dir, patches)

    codesign_sha = None
    if codesign_source is not None:
        dst_codesign = stage_xnu_dir / "darling/src/libsystem_kernel/emulation/xsim/codesign.c"
        if not dst_codesign.is_file():
            raise FileNotFoundError(f"Missing xnu emulation/xsim/codesign.c: {dst_codesign}")
        shutil.copyfile(codesign_source, dst_codesign)
        codesign_sha = p1.sha256_file(dst_codesign)

    return {
        "stage_xnu_dir": str(stage_xnu_dir),
        "patches": patch_records,
        "codesign_sha256": codesign_sha,
    }


def _stage_and_apply_patches(
    src_dir: Path,
    stage_dir: Path,
    patches: tuple[Path, ...],
    *,
    label: str,
) -> list[dict]:
    """Clone src_dir via reflink into stage_dir and apply patches idempotently."""
    if not src_dir.is_dir():
        raise FileNotFoundError(f"Missing Darling {label} checkout: {src_dir}")
    for patch_path in patches:
        if not patch_path.is_file():
            raise FileNotFoundError(f"{label} patch file not found: {patch_path}")

    if stage_dir.exists():
        _unfreeze_tree(stage_dir)
        shutil.rmtree(stage_dir)
    stage_dir.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["cp", "-a", "--reflink=auto", str(src_dir), str(stage_dir)], check=True)

    patch_records: list[dict] = []
    for patch_path in patches:
        rev = subprocess.run(
            ["git", "-C", str(stage_dir), "apply", "--reverse", "--check", str(patch_path)],
            capture_output=True,
            text=True,
        )
        if rev.returncode == 0:
            status = "already_applied"
        else:
            subprocess.run(
                ["git", "-C", str(stage_dir), "apply", "--check", str(patch_path)],
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["git", "-C", str(stage_dir), "apply", str(patch_path)],
                check=True,
                capture_output=True,
                text=True,
            )
            status = "applied"
        patch_records.append(
            {
                "patch": str(patch_path),
                "sha256": p1.sha256_file(patch_path),
                "status": status,
            }
        )
    return patch_records


def _verify_libplatform_source(libplatform_dir: Path) -> None:
    """Verify patched libplatform x86_64 fast-string invariants without modifying darling_src."""
    checks = (
        ("src/string/generic/bzero.c", ("rep stosq", "rep stosb", "defined(__x86_64__)")),
        ("src/string/generic/memset_pattern.c", ("xsim_copy_lt16_safe", "rep stosq", "xsim_v16u")),
        ("src/string/generic/memmove.c", ("rep movsb", "xsim_v16u", "diff >= length")),
        ("src/string/generic/memcmp.c", ("__builtin_ctzll", "defined(__x86_64__)")),
    )
    for rel, needles in checks:
        path = libplatform_dir / rel
        if not path.is_file():
            raise FileNotFoundError(f"Missing libplatform source file: {path}")
        text = path.read_text(encoding="utf-8")
        for token in needles:
            if token not in text:
                raise RuntimeError(f"libplatform {rel} missing {token!r}: {path}")


def prepare_patched_libplatform_source(
    darling_src: Path,
    stage_libplatform_dir: Path,
    patches: tuple[Path, ...] = DEFAULT_LIBPLATFORM_PATCHES,
) -> dict:
    """Clone src/external/libplatform via reflink and apply fast-string patches cleanly."""
    patch_records = _stage_and_apply_patches(
        darling_src / "src/external/libplatform",
        stage_libplatform_dir,
        patches,
        label="libplatform",
    )
    _verify_libplatform_source(stage_libplatform_dir)
    return {
        "stage_libplatform_dir": str(stage_libplatform_dir),
        "patches": patch_records,
    }


def _verify_mldr_source(mldr_dir: Path) -> None:
    """Verify patched mldr commpage and Mach-O stack argv/envp copy invariants."""
    commpage = mldr_dir / "commpage.c"
    if not commpage.is_file():
        raise FileNotFoundError(f"Missing mldr commpage.c: {commpage}")
    text = commpage.read_text(encoding="utf-8")
    for token in (
        "conf_cpus < 1",
        "onln_cpus < 1",
        "kCache64",
        "kNumCPUsShift",
        "_COMM_PAGE_CACHE_LINESIZE",
        "_SC_LEVEL1_DCACHE_LINESIZE",
    ):
        if token not in text:
            raise RuntimeError(f"mldr commpage.c missing {token!r}: {commpage}")

    mldr_c = mldr_dir / "mldr.c"
    if not mldr_c.is_file():
        raise FileNotFoundError(f"Missing mldr mldr.c: {mldr_c}")
    mldr_text = mldr_c.read_text(encoding="utf-8")
    for token in ("arg_env_bytes", "stack_reserve"):
        if token not in mldr_text:
            raise RuntimeError(f"mldr mldr.c missing {token!r}: {mldr_c}")

    stack_c = mldr_dir / "stack.c"
    if not stack_c.is_file():
        raise FileNotFoundError(f"Missing mldr stack.c: {stack_c}")
    stack_text = stack_c.read_text(encoding="utf-8")
    for token in ("arg_env_str_bytes", "Insufficient stack space for argv/envp copy", "str_cursor"):
        if token not in stack_text:
            raise RuntimeError(f"mldr stack.c missing {token!r}: {stack_c}")


def prepare_patched_mldr_source(
    darling_src: Path,
    stage_mldr_dir: Path,
    patches: tuple[Path, ...] = DEFAULT_MLDR_PATCHES,
) -> dict:
    """Clone src/startup/mldr via reflink and apply missing mldr patches cleanly."""
    src_mldr = darling_src / "src/startup/mldr"
    if not src_mldr.is_dir():
        raise FileNotFoundError(f"Missing Darling mldr checkout: {src_mldr}")
    for patch_path in patches:
        if not patch_path.is_file():
            raise FileNotFoundError(f"mldr patch file not found: {patch_path}")

    if stage_mldr_dir.exists():
        _unfreeze_tree(stage_mldr_dir)
        shutil.rmtree(stage_mldr_dir)
    stage_mldr_dir.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["cp", "-a", "--reflink=auto", str(src_mldr), str(stage_mldr_dir)], check=True)

    patch_records: list[dict] = []
    for patch_path in patches:
        rev = subprocess.run(
            ["git", "-C", str(stage_mldr_dir), "apply", "--reverse", "--check", str(patch_path)],
            capture_output=True,
            text=True,
        )
        if rev.returncode == 0:
            status = "already_applied"
        else:
            subprocess.run(
                ["git", "-C", str(stage_mldr_dir), "apply", "--check", str(patch_path)],
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["git", "-C", str(stage_mldr_dir), "apply", str(patch_path)],
                check=True,
                capture_output=True,
                text=True,
            )
            status = "applied"
        patch_records.append(
            {
                "patch": str(patch_path),
                "sha256": p1.sha256_file(patch_path),
                "status": status,
            }
        )

    _verify_mldr_source(stage_mldr_dir)
    return {
        "stage_mldr_dir": str(stage_mldr_dir),
        "patches": patch_records,
    }


def _bwrap_cmd(
    darling_src: Path,
    build_dir: Path,
    inner_cmd: list[str],
    *,
    xnu_src: Path | None = None,
    libplatform_src: Path | None = None,
    mldr_src: Path | None = None,
) -> list[str]:
    cmd = [
        "bwrap",
        "--tmpfs", "/",
        "--ro-bind", "/usr", "/usr",
        "--symlink", "usr/bin", "/bin",
        "--symlink", "usr/lib", "/lib",
        "--symlink", "usr/lib64", "/lib64",
        "--symlink", "usr/sbin", "/sbin",
        "--ro-bind", "/etc", "/etc",
        "--dev", "/dev",
        "--proc", "/proc",
        "--tmpfs", "/tmp",
        "--ro-bind", str(darling_src), "/src/darling",
    ]
    if xnu_src is not None:
        cmd.extend(["--ro-bind", str(xnu_src), "/src/darling/src/external/xnu"])
    if libplatform_src is not None:
        cmd.extend(["--ro-bind", str(libplatform_src), "/src/darling/src/external/libplatform"])
    if mldr_src is not None:
        cmd.extend(["--ro-bind", str(mldr_src), "/src/darling/src/startup/mldr"])
    cmd.extend([
        "--bind", str(build_dir), "/build",
        "--setenv", "PATH", "/usr/bin:/bin",
        "--setenv", "TMPDIR", "/tmp",
        "--setenv", "HOME", "/tmp",
        "--chdir", "/build",
        *inner_cmd,
    ])
    return cmd


def rebuild_darling_clients_o2(
    *,
    v1_base: Path,
    darling_src: Path,
    build_dir: Path,
    logs_dir: Path,
    jobs: int = 12,
    rebuild_mldr: bool = True,
    xnu_src: Path | None = None,
    libplatform_src: Path | None = None,
    mldr_src: Path | None = None,
) -> tuple[dict[str, Path], dict]:
    """Reflink v1/b1 darling/build, rewrite target flags.make to -O2, and build via bwrap."""
    src_build = v1_base / "darling/build"
    if not src_build.is_dir():
        raise FileNotFoundError(f"Missing v1/b1 darling/build: {src_build}")

    t_clone = time.monotonic()
    subprocess.run(["cp", "-a", "--reflink=auto", str(src_build), str(build_dir)], check=True)
    clone_seconds = round(time.monotonic() - t_clone, 3)

    targeted_specs = ALL_DARLING_TARGETS + ((MLDR_TARGET,) if rebuild_mldr else ())
    targeted_phases = DARLING_BUILD_PHASES + (((MLDR_TARGET,),) if rebuild_mldr else ())

    rewritten_flags: list[str] = []
    for spec in targeted_specs:
        fm_path = build_dir / spec.cmake_dir / "flags.make"
        if not fm_path.is_file():
            raise FileNotFoundError(f"Missing flags.make: {fm_path}")
        updated = rewrite_flags_make_for_o2(fm_path.read_text(encoding="utf-8"))
        fm_path.write_text(updated, encoding="utf-8")
        rewritten_flags.append(spec.cmake_dir)

    removed = collect_target_outputs(build_dir, targeted_specs)
    for path in removed:
        path.unlink()

    t_build = time.monotonic()
    combined_logs: list[str] = []
    target_timings: list[dict] = []
    for phase in targeted_phases:
        for spec in phase:
            t_tgt = time.monotonic()
            cmd = _bwrap_cmd(
                darling_src,
                build_dir,
                ["/usr/bin/make", f"-j{jobs}", "--output-sync=line", "VERBOSE=1", f"{spec.name}/fast"],
                xnu_src=xnu_src,
                libplatform_src=libplatform_src,
                mldr_src=mldr_src,
            )
            res = subprocess.run(cmd, capture_output=True, text=True)
            header = f"=== TARGET {spec.name}/fast (rc={res.returncode}) ===\n"
            combined_logs.append(header + res.stdout + res.stderr)
            if res.returncode != 0:
                (logs_dir / "build-darling.log").write_text("".join(combined_logs), encoding="utf-8")
                raise RuntimeError(
                    f"bwrap make {spec.name}/fast failed (rc={res.returncode})\n"
                    f"tail:\n{(res.stdout + res.stderr)[-4000:]}"
                )
            target_timings.append(
                {"target": f"{spec.name}/fast", "elapsed_seconds": round(time.monotonic() - t_tgt, 3)}
            )

    log_text = "".join(combined_logs)
    (logs_dir / "build-darling.log").write_text(log_text, encoding="utf-8")
    compile_stats = verify_o2_build_log(log_text)

    outputs: dict[str, Path] = {}
    final_specs = list(DARLING_BUILD_PHASES[-1]) + ([MLDR_TARGET] if rebuild_mldr else [])
    for spec in final_specs:
        assert spec.output_rel is not None
        out_path = build_dir / spec.output_rel
        if not out_path.is_file():
            raise FileNotFoundError(f"Missing built target output: {out_path}")
        outputs[out_path.name] = out_path

    return outputs, {
        "clone_seconds": clone_seconds,
        "build_seconds": round(time.monotonic() - t_build, 3),
        "removed_outputs_count": len(removed),
        "rewritten_flags_make": rewritten_flags,
        "target_timings": target_timings,
        "compile_verification": compile_stats,
    }


def _unfreeze_tree(root: Path) -> None:
    if not root.exists():
        return
    for p in [root, *root.rglob("*")]:
        if p.is_symlink():
            continue
        mode = p.stat().st_mode
        p.chmod(mode | (0o700 if p.is_dir() else 0o200))


def _run_source_hooks(provider_dir: Path, logs_dir: Path) -> str:
    hooks_json = logs_dir / "hooks.json"
    cmd = [
        sys.executable,
        str(REPO_ROOT / "tools/check_source_hooks.py"),
        str(provider_dir / "libsystem_kernel.dylib"),
        str(REPO_ROOT / "tools/xsim_source_bindings.json"),
        str(hooks_json),
        "--libc",
        str(provider_dir / "libsystem_c.dylib"),
        "--pthread",
        str(provider_dir / "libsystem_pthread.dylib"),
    ]
    res = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True)
    (logs_dir / "hooks.stdout").write_text(res.stdout, encoding="utf-8")
    if res.stderr:
        (logs_dir / "hooks.stderr").write_text(res.stderr, encoding="utf-8")
    if res.returncode != 0:
        raise RuntimeError(f"check_source_hooks failed (rc={res.returncode}):\n{res.stderr}\n{res.stdout}")
    if "87/87 verified" not in res.stdout:
        raise ValueError(f"Unexpected check_source_hooks output: {res.stdout!r}")
    return res.stdout.strip()


def _inspect_macho_headers(provider_dir: Path) -> dict[str, dict]:
    info: dict[str, dict] = {}
    for name in REBUILT_O2_FILES:
        path = provider_dir / name
        otool = subprocess.check_output(
            ["llvm-objdump-19", "--macho", "--dylibs-used", "--dylib-id", str(path)],
            text=True,
        ).splitlines()
        info[name] = {
            "size_bytes": path.stat().st_size,
            "sha256": p1.sha256_file(path),
            "dylibs_and_id": [line.strip() for line in otool[1:] if line.strip()],
        }
    return info


def build_v1_o2_clients(
    *,
    v1_base: Path = DEFAULT_V1_BASE,
    darling_src: Path = DEFAULT_DARLING_SRC,
    out_root: Path = DEFAULT_OUT_ROOT,
    jobs: int = 12,
    force: bool = False,
    keep_build: bool = False,
    check_disk_floor: bool = True,
    rebuild_mldr: bool = True,
    kernel_patches: tuple[Path, ...] = DEFAULT_KERNEL_PATCHES,
    libplatform_patches: tuple[Path, ...] = DEFAULT_LIBPLATFORM_PATCHES,
    mldr_patches: tuple[Path, ...] = DEFAULT_MLDR_PATCHES,
    sync_codesign: bool = True,
) -> dict:
    """Rebuild the 5 hot v1/b1 client binaries (and optionally mldr) at -O2 and freeze into out_root/b-o2."""
    started = time.monotonic()
    if check_disk_floor:
        subprocess.run([sys.executable, str(REPO_ROOT / "tools/disk_floor.py")], check=True)
    if not darling_src.is_dir():
        raise FileNotFoundError(f"Darling source checkout not found: {darling_src}")

    parent_snap_sha, parent_manifest = p1.verify_bundle(v1_base)

    src_xnu_dir = out_root / "src-xnu"
    src_libplatform_dir = out_root / "src-libplatform"
    src_mldr_dir = out_root / "src-mldr"
    build_dir = out_root / "build"
    host_work_dir = out_root / "host-launchd-work"
    bundle_dir = out_root / "b-o2"
    logs_dir = out_root / "logs"

    for path in (src_xnu_dir, src_libplatform_dir, src_mldr_dir, build_dir, host_work_dir, bundle_dir):
        if path.exists():
            if not force:
                raise FileExistsError(f"Output path already exists: {path} (use --force to replace)")
            _unfreeze_tree(path)
            shutil.rmtree(path)

    out_root.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)

    xnu_stage_meta = prepare_patched_xnu_source(
        darling_src,
        src_xnu_dir,
        kernel_patches,
        codesign_source=DEFAULT_CODESIGN_SOURCE if sync_codesign else None,
    )
    libplatform_stage_meta = prepare_patched_libplatform_source(
        darling_src,
        src_libplatform_dir,
        libplatform_patches,
    )
    mldr_stage_meta = (
        prepare_patched_mldr_source(darling_src, src_mldr_dir, mldr_patches)
        if rebuild_mldr
        else None
    )

    darling_outputs, darling_meta = rebuild_darling_clients_o2(
        v1_base=v1_base,
        darling_src=darling_src,
        build_dir=build_dir,
        logs_dir=logs_dir,
        jobs=jobs,
        rebuild_mldr=rebuild_mldr,
        xnu_src=src_xnu_dir,
        libplatform_src=src_libplatform_dir,
        mldr_src=src_mldr_dir if rebuild_mldr else None,
    )
    host_launchd_path, launchd_meta = rebuild_host_launchd_o2(v1_base, host_work_dir, logs_dir)

    expected_rebuilt = [*REBUILT_O2_FILES, *(["mldr"] if rebuild_mldr else [])]
    expected_rebuilt_set = set(expected_rebuilt)
    rebuilt_sources = {
        **darling_outputs,
        "host-launchd": host_launchd_path,
    }
    if set(rebuilt_sources) != expected_rebuilt_set:
        raise RuntimeError(f"Rebuilt file set mismatch: {sorted(rebuilt_sources)} != {sorted(expected_rebuilt_set)}")

    bundle_dir.mkdir(parents=True)
    provider_dir = bundle_dir / "provider"
    provider_dir.mkdir()

    v1_provider = v1_base / "provider"
    for name in sorted(parent_manifest["files"]):
        src = rebuilt_sources[name] if name in rebuilt_sources else v1_provider / name
        dst = provider_dir / name
        shutil.copyfile(src, dst)
        dst.chmod(0o555 if name in w3.EXECUTABLE_PROVIDER_FILES else 0o444)

    new_files = {name: p1.sha256_file(provider_dir / name) for name in sorted(parent_manifest["files"])}
    changed = sorted(name for name in new_files if new_files[name] != parent_manifest["files"][name])
    if set(changed) != expected_rebuilt_set:
        raise RuntimeError(f"Expected changed files {sorted(expected_rebuilt_set)}, got {changed}")

    hooks_summary = _run_source_hooks(provider_dir, logs_dir)
    rpc_abi = w3.verify_rpc_abi_alignment(provider_dir)
    macho_info = _inspect_macho_headers(provider_dir)

    compiler_version = subprocess.check_output(["/usr/bin/clang", "--version"], text=True).splitlines()[0]
    launchd_compiler_version = subprocess.check_output(["clang-19", "--version"], text=True).splitlines()[0]

    rebuilt_targets = [spec.name for spec in ALL_DARLING_TARGETS] + ([MLDR_TARGET.name] if rebuild_mldr else [])
    snapshot_payload = {
        "files": new_files,
        "runtime_apple_files_modified": False,
        "rebuilt_o2_files": expected_rebuilt,
        "parent_v1_b1_snapshot_sha256": parent_snap_sha,
        "source_hooks_verified": True,
        "source_hooks_summary": hooks_summary,
        "rpc_abi_verified": True,
        "rpc_abi_callnums": rpc_abi,
        "opt_level": "-O2",
        "darling_targets_rebuilt": rebuilt_targets,
        "darling_compiler_version": compiler_version,
        "host_launchd_compiler_version": launchd_compiler_version,
        "kernel_patches": xnu_stage_meta["patches"],
        "libplatform_patches": libplatform_stage_meta["patches"],
        "codesign_sha256": xnu_stage_meta["codesign_sha256"],
        "qualification": "Wave 4 Track C -O2 client rebuild; source hooks (87/87) & RPC ABI verified",
    }
    if rebuild_mldr:
        snapshot_payload["mldr_rebuilt"] = True
        snapshot_payload["mldr_sha256"] = new_files["mldr"]
        snapshot_payload["mldr_patches"] = mldr_stage_meta["patches"] if mldr_stage_meta else []
    snap_path = provider_dir / "snapshot.json"
    snap_path.write_text(json.dumps(snapshot_payload, indent=2) + "\n", encoding="utf-8")
    snap_path.chmod(0o444)
    provider_dir.chmod(0o555)
    bundle_dir.chmod(0o555)

    snap_sha, _ = p1.verify_bundle(bundle_dir)

    if not keep_build:
        for temp_dir in (src_xnu_dir, src_libplatform_dir, src_mldr_dir, build_dir, host_work_dir):
            if temp_dir.exists():
                shutil.rmtree(temp_dir)

    disk_floor_stdout = None
    if check_disk_floor:
        disk_floor_stdout = subprocess.check_output(
            [sys.executable, str(REPO_ROOT / "tools/disk_floor.py")],
            text=True,
        ).strip()

    sha_comparison = {
        name: {
            "v1_b1": parent_manifest["files"][name],
            "b_o2": new_files[name],
            "changed": new_files[name] != parent_manifest["files"][name],
        }
        for name in expected_rebuilt
    }
    receipt = {
        "bundle": str(bundle_dir),
        "provider_snapshot_sha256": snap_sha,
        "parent_v1_b1_snapshot_sha256": parent_snap_sha,
        "rebuilt_o2_files": expected_rebuilt,
        "sha256_comparison": sha_comparison,
        "source_hooks_verified": True,
        "source_hooks_summary": hooks_summary,
        "rpc_abi_verified": True,
        "rpc_abi_callnums": rpc_abi,
        "macho_headers": macho_info,
        "kernel_patches": xnu_stage_meta["patches"],
        "libplatform_patches": libplatform_stage_meta["patches"],
        "codesign_sha256": xnu_stage_meta["codesign_sha256"],
        "darling_build": darling_meta,
        "host_launchd_build": launchd_meta,
        "intermediates_cleaned": not keep_build,
        "disk_floor": disk_floor_stdout,
        "elapsed_seconds": round(time.monotonic() - started, 3),
    }
    if rebuild_mldr:
        receipt["mldr_rebuilt"] = True
        receipt["mldr_sha256"] = new_files["mldr"]
        receipt["mldr_patches"] = mldr_stage_meta["patches"] if mldr_stage_meta else []
    (out_root / "build-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--v1-base", type=Path, default=DEFAULT_V1_BASE)
    parser.add_argument("--darling-src", type=Path, default=DEFAULT_DARLING_SRC)
    parser.add_argument("--out-root", type=Path, default=DEFAULT_OUT_ROOT)
    parser.add_argument("--jobs", type=int, default=12)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--keep-build", action="store_true")
    parser.add_argument("--skip-disk-floor", action="store_true")
    parser.add_argument("--rebuild-mldr", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--kernel-patch", type=Path, action="append", default=None)
    parser.add_argument("--libplatform-patch", type=Path, action="append", default=None)
    parser.add_argument("--mldr-patch", type=Path, action="append", default=None)
    parser.add_argument("--no-sync-codesign", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    patches = tuple(args.kernel_patch) if args.kernel_patch is not None else DEFAULT_KERNEL_PATCHES
    libplatform_patches = (
        tuple(args.libplatform_patch) if args.libplatform_patch is not None else DEFAULT_LIBPLATFORM_PATCHES
    )
    mldr_patches = tuple(args.mldr_patch) if args.mldr_patch is not None else DEFAULT_MLDR_PATCHES
    receipt = build_v1_o2_clients(
        v1_base=args.v1_base,
        darling_src=args.darling_src,
        out_root=args.out_root,
        jobs=args.jobs,
        force=args.force,
        keep_build=args.keep_build,
        check_disk_floor=not args.skip_disk_floor,
        rebuild_mldr=args.rebuild_mldr,
        kernel_patches=patches,
        libplatform_patches=libplatform_patches,
        mldr_patches=mldr_patches,
        sync_codesign=not args.no_sync_codesign,
    )
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
