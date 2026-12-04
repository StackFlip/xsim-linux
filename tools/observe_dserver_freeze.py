#!/usr/bin/env python3
"""Observe darlingserver and sibling Simulator processes during log stalls.

Writes baseline and stall snapshots containing:
- dserver.log stat/tail metadata
- target darlingserver /proc/<pid>/task/*/{comm,stat,wchan,stack} and fdinfo
- passive /proc snapshots of Simulator sibling processes (never ptrace/gdb on Apple)
- filtered /proc/net/unix socket table
- optional gdb -batch thread backtrace + Server state on darlingserver only
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

SIBLING_PATTERNS = (
    "metal-sim-server",
    "metal-vulkan-host",
    "iconservicesagent",
    "MTLCompilerService",
    "SpringBoard",
    "backboardd",
    "launchd_sim",
    "runningboardd",
    "iosurface-remote-server",
    "sfb-listener",
)

IGNORED_COMMS = {"python", "python3", "sh", "bash", "dash", "gdb", "ps"}

APPLE_FORBIDDEN_GDB_COMMS = {
    "SpringBoard",
    "backboardd",
    "iconservicesagent",
    "iconservicesage",
    "MTLCompilerService",
    "MTLCompilerServ",
    "launchd_sim",
    "runningboardd",
    "mldr",
    "lsd",
}

SOCKET_INODE_RE = re.compile(r"^socket:\[(\d+)\]$")


def _read_text(path: Path, max_bytes: int = 65536) -> str | None:
    try:
        with path.open("rb") as fh:
            raw = fh.read(max_bytes)
        return raw.decode("utf-8", errors="replace")
    except OSError:
        return None


def _read_cmdline(proc_dir: Path) -> str:
    raw_txt = _read_text(proc_dir / "cmdline", max_bytes=4096)
    if not raw_txt:
        return ""
    return " ".join(part for part in raw_txt.split("\x00") if part)


def _list_pids() -> list[int]:
    pids: list[int] = []
    try:
        for entry in os.scandir("/proc"):
            if entry.name.isdigit():
                pids.append(int(entry.name))
    except OSError:
        return []
    pids.sort()
    return pids


def _is_ignored_wrapper(comm: str, cmdline: str) -> bool:
    base_comm = comm.split("/", 1)[0]
    if base_comm in IGNORED_COMMS:
        return True
    first_arg = os.path.basename(cmdline.split(" ", 1)[0]) if cmdline else ""
    if first_arg in IGNORED_COMMS or first_arg.startswith("python"):
        return True
    return False


def find_target_pid(target_comm: str) -> int | None:
    """Return newest matching non-wrapper PID whose comm equals target_comm."""
    short_comm = target_comm[:15]
    matches: list[int] = []
    own_pid = os.getpid()
    for pid in _list_pids():
        if pid == own_pid:
            continue
        pdir = Path(f"/proc/{pid}")
        comm = (_read_text(pdir / "comm", 256) or "").strip()
        if comm != target_comm and comm != short_comm:
            continue
        cmdline = _read_cmdline(pdir)
        if _is_ignored_wrapper(comm, cmdline):
            continue
        matches.append(pid)
    return matches[-1] if matches else None


def find_sibling_pids(target_pid: int | None) -> list[tuple[str, int, str, str]]:
    """Return [(matched_pattern, pid, comm, cmdline)] for key sibling processes."""
    found: list[tuple[str, int, str, str]] = []
    own_pid = os.getpid()
    for pid in _list_pids():
        if pid == own_pid or pid == target_pid:
            continue
        pdir = Path(f"/proc/{pid}")
        comm = (_read_text(pdir / "comm", 256) or "").strip()
        cmdline = _read_cmdline(pdir)
        if _is_ignored_wrapper(comm, cmdline):
            continue
        haystack = f"{comm}\n{cmdline}"
        for pattern in SIBLING_PATTERNS:
            if pattern in haystack or pattern[:15] == comm:
                found.append((pattern, pid, comm, cmdline))
                break
    return found


def read_proc_tasks(pid: int, max_stack_lines: int | None = None) -> tuple[list[str], list[int]]:
    lines: list[str] = []
    tids: list[int] = []
    task_dir = Path(f"/proc/{pid}/task")
    try:
        tid_names = sorted((int(e.name) for e in os.scandir(task_dir) if e.name.isdigit()))
    except OSError as exc:
        return [f"  <unable to scan {task_dir}: {exc}>"], []

    for tid in tid_names:
        tids.append(tid)
        tdir = task_dir / str(tid)
        comm = (_read_text(tdir / "comm", 256) or "<unreadable>").strip()
        stat = (_read_text(tdir / "stat", 1024) or "").strip()
        state_summary = "<unreadable>"
        if stat:
            rparen = stat.rfind(")")
            if rparen != -1:
                fields = stat[rparen + 2 :].split()
                if len(fields) >= 13:
                    state_summary = (
                        f"state={fields[0]} utime={fields[11]} stime={fields[12]}"
                    )
                elif fields:
                    state_summary = f"state={fields[0]}"
        wchan = (_read_text(tdir / "wchan", 256) or "<unreadable>").strip()
        lines.append(f"  TID {tid} comm={comm!r} {state_summary} wchan={wchan}")
        stack = _read_text(tdir / "stack", 8192)
        if stack is None:
            lines.append("    stack: <unreadable>")
        else:
            s_lines = [s.rstrip() for s in stack.splitlines() if s.strip()]
            if max_stack_lines is not None:
                s_lines = s_lines[:max_stack_lines]
            for sline in s_lines:
                lines.append(f"    {sline}")
    return lines, tids


def summarize_eventpoll_fdinfo(info: str) -> list[str]:
    """Return summary header and low-fd tfd lines (tfd <= 16) from eventpoll fdinfo."""
    total_tfds = 0
    low_tfd_lines: list[str] = []
    for raw_line in info.splitlines():
        match = re.match(r"^\s*tfd:\s*(\d+)\b", raw_line)
        if not match:
            continue
        total_tfds += 1
        if int(match.group(1)) <= 16:
            low_tfd_lines.append(raw_line.strip())
    return [f"eventpoll_summary: total_tfds={total_tfds}", *low_tfd_lines]


def read_proc_fds(pid: int) -> tuple[list[str], set[str]]:
    lines: list[str] = []
    socket_inodes: set[str] = set()
    fd_dir = Path(f"/proc/{pid}/fd")
    try:
        fds = sorted((int(e.name) for e in os.scandir(fd_dir) if e.name.isdigit()))
    except OSError as exc:
        return [f"  <unable to scan {fd_dir}: {exc}>"], socket_inodes

    for fd in fds:
        fd_path = fd_dir / str(fd)
        try:
            target = os.readlink(fd_path)
        except OSError as exc:
            lines.append(f"  fd {fd}: <readlink error: {exc}>")
            continue
        lines.append(f"  fd {fd} -> {target}")
        m = SOCKET_INODE_RE.match(target)
        if m:
            socket_inodes.add(m.group(1))
        if any(k in target for k in ("eventfd", "timerfd", "eventpoll", "socket:")):
            max_bytes = 524288 if "eventpoll" in target else 16384
            info = _read_text(Path(f"/proc/{pid}/fdinfo/{fd}"), max_bytes)
            if info is None:
                lines.append("    fdinfo: <unreadable>")
            else:
                if "eventpoll" in target:
                    for sline in summarize_eventpoll_fdinfo(info):
                        lines.append(f"    {sline}")
                for iline in info.splitlines():
                    lines.append(f"    {iline}")
    return lines, socket_inodes


def read_filtered_unix_sockets(socket_inodes: set[str]) -> list[str]:
    txt = _read_text(Path("/proc/net/unix"), 262144)
    if txt is None:
        return ["  <unable to read /proc/net/unix>"]
    out: list[str] = []
    all_lines = txt.splitlines()
    if all_lines:
        out.append(f"  {all_lines[0]}")
    for line in all_lines[1:]:
        parts = line.split()
        inode = parts[6] if len(parts) >= 7 else ""
        if (
            ".darlingserver.sock" in line
            or "mvh.sock" in line
            or "darling" in line
            or (inode and inode in socket_inodes)
        ):
            out.append(f"  {line}")
    return out


def tail_log_lines(log_path: Path, num_lines: int = 12) -> tuple[dict[str, Any], list[str]]:
    meta: dict[str, Any] = {
        "exists": False,
        "size": None,
        "mtime_ns": None,
    }
    try:
        st = log_path.stat()
    except OSError as exc:
        meta["error"] = str(exc)
        return meta, [f"  <stat failed: {exc}>"]

    meta["exists"] = True
    meta["size"] = st.st_size
    meta["mtime_ns"] = st.st_mtime_ns
    try:
        with log_path.open("rb") as fh:
            if st.st_size > 16384:
                fh.seek(st.st_size - 16384)
            data = fh.read().decode("utf-8", errors="replace")
        tail = data.splitlines()[-num_lines:]
        return meta, [f"  {l}" for l in tail]
    except OSError as exc:
        meta["read_error"] = str(exc)
        return meta, [f"  <read failed: {exc}>"]


def build_gdb_command(pid: int, target_comm: str) -> list[str]:
    """Build the gdb -batch command list, adding server state only for darlingserver."""
    if target_comm in APPLE_FORBIDDEN_GDB_COMMS:
        return []

    cmd = [
        "gdb",
        "-nx",
        "-batch",
        "-p",
        str(pid),
        "-ex",
        "set pagination off",
        "-ex",
        "set startup-with-shell off",
        "-ex",
        "thread apply all bt",
    ]
    if target_comm == "darlingserver":
        cmd.extend(
            [
                "-ex",
                "set $srv = *(unsigned long*)&sharedInstancePointer",
                "-ex",
                (
                    'printf "SRV ptr=0x%lx canRead=%u canWrite=%u wakeupFD=%d '
                    "timerFD=%d deadline=%llu inbox_cur=0x%lx inbox_fin=0x%lx "
                    'outbox_cur=0x%lx outbox_fin=0x%lx\\n", '
                    "$srv, "
                    "($srv != 0) ? *(unsigned char*)($srv+0x290) : 0U, "
                    "($srv != 0) ? *(unsigned char*)($srv+0x291) : 0U, "
                    "($srv != 0) ? *(int*)($srv+0x294) : -1, "
                    "($srv != 0) ? *(int*)($srv+0x298) : -1, "
                    "($srv != 0) ? *(unsigned long long*)($srv+0x2a0) : 0ULL, "
                    "($srv != 0) ? *(unsigned long*)($srv+0x60) : 0UL, "
                    "($srv != 0) ? *(unsigned long*)($srv+0x80) : 0UL, "
                    "($srv != 0) ? *(unsigned long*)($srv+0xf8) : 0UL, "
                    "($srv != 0) ? *(unsigned long*)($srv+0x118) : 0UL"
                ),
                "-ex",
                "set $tq = (unsigned long)&timer_queue",
                "-ex",
                "set $pq_root = *(unsigned long*)($tq+0x10)",
                "-ex",
                "set $head = ($pq_root != 0) ? ($pq_root - 0x28) : 0",
                "-ex",
                (
                    'printf "TQ ptr=0x%lx next=0x%lx pq_root=0x%lx count=%llu '
                    'head=0x%lx soft_dl=%llu dl=%llu func=0x%lx flags=0x%x\\n", '
                    "$tq, *(unsigned long*)$tq, $pq_root, "
                    "*(unsigned long long*)($tq+0x20), $head, "
                    "($head != 0) ? *(unsigned long long*)$head : 0ULL, "
                    "($head != 0) ? *(unsigned long long*)($head+0x40) : 0ULL, "
                    "($head != 0) ? *(unsigned long*)($head+0x60) : 0UL, "
                    "($head != 0) ? *(unsigned int*)($head+0x88) : 0U"
                ),
                "-ex",
                (
                    'printf "KA avail=%llu start=0x%lx fin=0x%lx sem=0x%lx perm_bytes=%ld\\n", '
                    "*(unsigned long long*)&kernelAsyncRunnersAvailable, "
                    "*(unsigned long*)((char*)&kernelAsyncRunnerQueue+0x10), "
                    "*(unsigned long*)((char*)&kernelAsyncRunnerQueue+0x30), "
                    "*(unsigned long*)&kernelAsyncRunnerQueueSempahore, "
                    "(*(unsigned long*)((char*)&permanentKernelAsyncRunners+8) - *(unsigned long*)&permanentKernelAsyncRunners)"
                ),
                "-ex",
                (
                    'printf "WQ start=0x%lx fin=0x%lx\\n", '
                    "($srv != 0) ? *(unsigned long*)($srv+0x1b8) : 0UL, "
                    "($srv != 0) ? *(unsigned long*)($srv+0x1d8) : 0UL"
                ),
                "-ex",
                "set $ka = (unsigned long)&kernelAsyncRunnerQueue",
                "-ex",
                "set $ka_s_cur = *(unsigned long*)($ka+0x10)",
                "-ex",
                "set $ka_s_last = *(unsigned long*)($ka+0x20)",
                "-ex",
                "set $ka_s_node = *(unsigned long*)($ka+0x28)",
                "-ex",
                "set $ka_f_cur = *(unsigned long*)($ka+0x30)",
                "-ex",
                "set $ka_f_first = *(unsigned long*)($ka+0x38)",
                "-ex",
                "set $ka_f_node = *(unsigned long*)($ka+0x48)",
                "-ex",
                "set $ka_cnt = ($ka_s_node != 0 && $ka_f_node != 0) ? (((long)($ka_f_node - $ka_s_node) / 8) - 1) * 16 + ((long)($ka_f_cur - $ka_f_first) / 32) + ((long)($ka_s_last - $ka_s_cur) / 32) : 0L",
                "-ex",
                (
                    'printf "KA_DETAIL cnt=%ld lock=%u s_node=0x%lx f_node=0x%lx wq_avail=%llu\\n", '
                    "$ka_cnt, *(unsigned int*)&kernelAsyncRunnerQueueLock, $ka_s_node, $ka_f_node, "
                    "($srv != 0) ? *(unsigned long long*)($srv+0x250) : 0ULL"
                ),
                "-ex",
                "set $ka_f0 = ($ka_s_cur != $ka_f_cur && $ka_s_cur != 0) ? *(unsigned long*)$ka_s_cur : 0UL",
                "-ex",
                "set $ka_inv = ($ka_s_cur != $ka_f_cur && $ka_s_cur != 0) ? *(unsigned long*)($ka_s_cur+0x18) : 0UL",
                "-ex",
                (
                    'printf "KA_FRONT f0=0x%lx inv=0x%lx mgr=0x%lx\\n", '
                    "$ka_f0, $ka_inv, "
                    "($ka_s_cur != $ka_f_cur && $ka_s_cur != 0) ? *(unsigned long*)($ka_s_cur+0x10) : 0UL"
                ),
                "-ex",
                "info symbol $ka_f0",
                "-ex",
                "info symbol $ka_inv",
                "-ex",
                "set $ka_back = ($ka_cnt >= 1 && $ka_f_cur > $ka_f_first) ? ($ka_f_cur - 32) : 0UL",
                "-ex",
                "set $ka_b_f0 = ($ka_back != 0) ? *(unsigned long*)$ka_back : 0UL",
                "-ex",
                "set $ka_b_inv = ($ka_back != 0) ? *(unsigned long*)($ka_back+0x18) : 0UL",
                "-ex",
                'printf "KA_BACK f0=0x%lx inv=0x%lx\\n", $ka_b_f0, $ka_b_inv',
                "-ex",
                "info symbol $ka_b_f0",
                "-ex",
                "info symbol $ka_b_inv",
                "-ex",
                "set $dsem = *(unsigned long*)&kernelAsyncRunnerQueueSempahore",
                "-ex",
                "set $xsem = ($dsem != 0) ? *(unsigned long*)($dsem+8) : 0UL",
                "-ex",
                (
                    'printf "SEM xsem=0x%lx count=%d active=%d wq_flags=0x%x wq_owner=0x%lx '
                    'wq_qlock=%u wq_lwait=0x%lx wq_head=0x%lx wq_next=0x%lx wq_prev=0x%lx\\n", '
                    "$xsem, "
                    "($xsem != 0) ? *(int*)($xsem+0x6c) : 0, "
                    "($xsem != 0) ? *(int*)($xsem+0x70) : 0, "
                    "($xsem != 0) ? *(unsigned int*)($xsem+0x10) : 0U, "
                    "($xsem != 0) ? *(unsigned long*)($xsem+0x18) : 0UL, "
                    "($xsem != 0) ? *(unsigned int*)($xsem+0x20) : 0U, "
                    "($xsem != 0) ? *(unsigned long*)($xsem+0x28) : 0UL, "
                    "($xsem != 0) ? ($xsem+0x48) : 0UL, "
                    "($xsem != 0) ? *(unsigned long*)($xsem+0x48) : 0UL, "
                    "($xsem != 0) ? *(unsigned long*)($xsem+0x50) : 0UL"
                ),
                "-ex",
                (
                    'printf "TQ_LOCK owner=0x%lx qlock=%u wait=0x%lx\\n", '
                    "*(unsigned long*)($tq+0x28), *(unsigned int*)($tq+0x30), *(unsigned long*)($tq+0x38)"
                ),
                "-ex",
                "set $pvec = *(unsigned long*)&permanentKernelAsyncRunners",
                "-ex",
                "set $pcnt = ($pvec != 0) ? ((*(unsigned long*)((char*)&permanentKernelAsyncRunners+8) - $pvec) / 16) : 0UL",
            ]
        )
        for i in range(10):
            cmd.extend(
                [
                    "-ex",
                    f"set $rt = ($pvec != 0 && {i} < $pcnt) ? *(unsigned long*)($pvec + {i * 16}) : 0UL",
                    "-ex",
                    "set $dt = ($rt != 0) ? *(unsigned long*)($rt + 0x38e8) : 0UL",
                    "-ex",
                    (
                        f'printf "PERM[{i}] t=0x%lx nstid=%u susp=%u run=%u term=%u def=%u dead=%u '
                        'cont=0x%lx dt=0x%lx xstate=0x%x wres=%d wpub=%u wq18=0x%lx wq28=0x%lx\\n", '
                        "$rt, "
                        "($rt != 0) ? *(unsigned int*)($rt+0x3424) : 0U, "
                        "($rt != 0) ? *(unsigned char*)($rt+0x3518) : 0U, "
                        "($rt != 0) ? *(unsigned char*)($rt+0x3910) : 0U, "
                        "($rt != 0) ? *(unsigned char*)($rt+0x3911) : 0U, "
                        "($rt != 0) ? *(unsigned char*)($rt+0x3a98) : 0U, "
                        "($rt != 0) ? *(unsigned char*)($rt+0x4160) : 0U, "
                        "($rt != 0) ? *(unsigned long*)($rt+0x3900) : 0UL, "
                        "$dt, "
                        "($dt != 0) ? *(unsigned int*)($dt+0x8b0) : 0U, "
                        "($dt != 0) ? *(int*)($dt+0x518) : 0, "
                        "($dt != 0) ? *(unsigned int*)($dt+0xcf8) : 0U, "
                        "($dt != 0) ? *(unsigned long*)($dt+0x490) : 0UL, "
                        "($dt != 0) ? *(unsigned long*)($dt+0x4a0) : 0UL"
                    ),
                ]
            )
        cmd.extend(
            [
                "-ex",
                "info symbol ($head != 0 ? *(unsigned long*)($head+0x60) : 0)",
                "-ex",
                "x/16gx ($srv != 0 ? ($srv+0x280) : $rsp)",
            ]
        )

    return cmd


def run_gdb_snapshot(pid: int, target_comm: str) -> tuple[bool, list[str]]:
    if target_comm in APPLE_FORBIDDEN_GDB_COMMS:
        return False, [f"  <refused gdb on Apple binary {target_comm}>"]

    cmd = build_gdb_command(pid, target_comm)

    mono_before = time.monotonic_ns()
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=10.0,
            check=False,
        )
        mono_after = time.monotonic_ns()
        lines = [
            f"  exit_code={proc.returncode}",
            f"  mono_ns_before={mono_before} mono_ns_after={mono_after}",
        ]
        lines.extend(f"  {l}" for l in proc.stdout.splitlines())
        ok = (
            proc.returncode == 0
            and "ptrace:" not in proc.stdout
            and "Could not attach" not in proc.stdout
            and ("#0 " in proc.stdout or "Thread " in proc.stdout)
        )
        return ok, lines
    except subprocess.TimeoutExpired as exc:
        mono_after = time.monotonic_ns()
        out = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        lines = [
            "  <gdb timed out after 10s>",
            f"  mono_ns_before={mono_before} mono_ns_after={mono_after}",
        ]
        lines.extend(f"  {l}" for l in out.splitlines())
        return False, lines
    except Exception as exc:  # noqa: BLE001
        mono_after = time.monotonic_ns()
        return False, [
            f"  <gdb failed: {exc}>",
            f"  mono_ns_before={mono_before} mono_ns_after={mono_after}",
        ]


def capture_snapshot(
    *,
    dserver_log: Path,
    out_file: Path,
    kind: str,
    staleness_seconds: float,
    target_comm: str = "darlingserver",
    enable_gdb: bool = False,
    allow_gdb: bool = False,
) -> dict[str, Any]:
    """Write one baseline/freeze snapshot file and return structured metadata."""
    now_utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
    now_mono = time.monotonic()

    log_meta, tail_lines = tail_log_lines(dserver_log, num_lines=12)
    target_pid = find_target_pid(target_comm)

    sections: list[str] = [
        f"=== CAPTURE kind={kind} utc={now_utc} mono={now_mono:.6f} staleness={staleness_seconds:.3f}s ===",
        f"dserver_log={dserver_log} exists={log_meta['exists']} size={log_meta['size']} mtime_ns={log_meta['mtime_ns']}",
        "",
        "--- dserver.log tail (last 12 lines) ---",
        *tail_lines,
        "",
    ]

    socket_inodes: set[str] = set()
    target_tids: list[int] = []
    if target_pid is None:
        sections.extend(
            [
                f"--- target process comm={target_comm!r} ---",
                "  <not found>",
                "",
            ]
        )
    else:
        pdir = Path(f"/proc/{target_pid}")
        actual_comm = (_read_text(pdir / "comm", 256) or "").strip()
        cmdline = _read_cmdline(pdir)
        task_lines, target_tids = read_proc_tasks(target_pid, max_stack_lines=None)
        fd_lines, socket_inodes = read_proc_fds(target_pid)
        sections.extend(
            [
                f"--- target process pid={target_pid} comm={actual_comm!r} cmdline={cmdline!r} ---",
                "tasks:",
                *task_lines,
                "",
                "fds & fdinfo:",
                *fd_lines,
                "",
            ]
        )

    siblings = find_sibling_pids(target_pid)
    sections.append(f"--- sibling processes (passive /proc only, count={len(siblings)}) ---")
    for pattern, spid, scomm, scmdline in siblings:
        stask_lines, _ = read_proc_tasks(spid, max_stack_lines=6)
        sections.append(f"sibling pattern={pattern} pid={spid} comm={scomm!r} cmdline={scmdline!r}")
        sections.extend(stask_lines)
    sections.append("")

    unix_lines = read_filtered_unix_sockets(socket_inodes)
    sections.extend(["--- /proc/net/unix (filtered) ---", *unix_lines, ""])

    gdb_ran = False
    gdb_ok = False
    if target_pid is not None and enable_gdb:
        if target_comm == "darlingserver" or allow_gdb:
            gdb_ran = True
            gdb_ok, gdb_lines = run_gdb_snapshot(target_pid, target_comm)
            sections.extend([f"--- gdb -batch pid={target_pid} comm={target_comm!r} ---", *gdb_lines, ""])
        else:
            sections.extend(
                [
                    f"--- gdb -batch pid={target_pid} ---",
                    f"  <skipped: gdb disabled for non-darlingserver target {target_comm!r} without allow_gdb>",
                    "",
                ]
            )
    else:
        sections.extend(["--- gdb -batch ---", "  <disabled or skipped>", ""])

    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text("\n".join(sections), encoding="utf-8")

    return {
        "file": str(out_file),
        "kind": kind,
        "utc": now_utc,
        "monotonic": now_mono,
        "staleness_seconds": staleness_seconds,
        "log_size": log_meta["size"],
        "log_mtime_ns": log_meta["mtime_ns"],
        "target_pid": target_pid,
        "target_tids": target_tids,
        "sibling_count": len(siblings),
        "gdb_ran": gdb_ran,
        "gdb_ok": gdb_ok,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dserver-log", required=True, help="Path to darlingserver log file")
    parser.add_argument("--out-dir", required=True, help="Directory for snapshot outputs and summary")
    parser.add_argument("--stall-seconds", type=float, default=2.5)
    parser.add_argument("--min-log-bytes", type=int, default=50000)
    parser.add_argument("--baseline-delay", type=float, default=90.0)
    parser.add_argument("--cooldown-seconds", type=float, default=20.0)
    parser.add_argument("--max-freeze-samples", type=int, default=3)
    parser.add_argument("--max-gdb-samples", type=int, default=2)
    parser.add_argument("--max-runtime-seconds", type=float, default=420.0)
    parser.add_argument("--poll-interval", type=float, default=0.25)
    parser.add_argument("--stop-file", default=None)
    parser.add_argument("--target-comm", default="darlingserver")
    parser.add_argument("--no-gdb", action="store_true")
    parser.add_argument("--gdb-freeze-only", action="store_true")
    parser.add_argument("--allow-gdb-target", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    dserver_log = Path(args.dserver_log)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stop_file = Path(args.stop_file) if args.stop_file else None

    start_mono = time.monotonic()
    armed_mono: float | None = None
    last_size: int | None = None
    last_mtime_ns: int | None = None
    last_change_mono: float | None = None

    baseline_taken = False
    freeze_samples = 0
    gdb_samples_taken = 0
    last_freeze_mono: float | None = None
    samples: list[dict[str, Any]] = []
    errors: list[str] = []
    stop_reason = "max_runtime"

    try:
        while True:
            now = time.monotonic()
            if stop_file and stop_file.exists():
                stop_reason = "stop_file"
                break
            if now - start_mono >= args.max_runtime_seconds:
                stop_reason = "max_runtime"
                break

            try:
                st = dserver_log.stat()
            except FileNotFoundError:
                st = None
            except OSError as exc:
                errors.append(f"stat error: {exc}")
                st = None

            if st is not None:
                if last_size is None or st.st_size != last_size or st.st_mtime_ns != last_mtime_ns:
                    last_size = st.st_size
                    last_mtime_ns = st.st_mtime_ns
                    last_change_mono = now

                if armed_mono is None and st.st_size >= args.min_log_bytes:
                    armed_mono = now
                    if last_change_mono is None:
                        last_change_mono = now

                if armed_mono is not None and last_change_mono is not None:
                    staleness = now - last_change_mono

                    # Capture one baseline sample once baseline_delay elapsed while log is actively advancing
                    if (
                        not baseline_taken
                        and args.baseline_delay >= 0
                        and (now - armed_mono) >= args.baseline_delay
                        and staleness < min(1.0, args.stall_seconds)
                    ):
                        use_gdb = (
                            (not args.no_gdb)
                            and (not args.gdb_freeze_only)
                            and (gdb_samples_taken < args.max_gdb_samples)
                        )
                        rec = capture_snapshot(
                            dserver_log=dserver_log,
                            out_file=out_dir / "sample-00-baseline.txt",
                            kind="baseline",
                            staleness_seconds=staleness,
                            target_comm=args.target_comm,
                            enable_gdb=use_gdb,
                            allow_gdb=args.allow_gdb_target,
                        )
                        if rec["gdb_ran"]:
                            gdb_samples_taken += 1
                        samples.append(rec)
                        baseline_taken = True

                    # Capture freeze snapshot when stalled >= stall_seconds
                    if (
                        freeze_samples < args.max_freeze_samples
                        and staleness >= args.stall_seconds
                        and (last_freeze_mono is None or (now - last_freeze_mono) >= args.cooldown_seconds)
                    ):
                        freeze_samples += 1
                        use_gdb = (not args.no_gdb) and (gdb_samples_taken < args.max_gdb_samples)
                        rec = capture_snapshot(
                            dserver_log=dserver_log,
                            out_file=out_dir / f"sample-{freeze_samples:02d}-freeze.txt",
                            kind="freeze",
                            staleness_seconds=staleness,
                            target_comm=args.target_comm,
                            enable_gdb=use_gdb,
                            allow_gdb=args.allow_gdb_target,
                        )
                        if rec["gdb_ran"]:
                            gdb_samples_taken += 1
                        samples.append(rec)
                        last_freeze_mono = now
                        if freeze_samples >= args.max_freeze_samples and (baseline_taken or args.baseline_delay < 0):
                            stop_reason = "max_freeze_samples"
                            break

            time.sleep(args.poll_interval)
    except KeyboardInterrupt:
        stop_reason = "interrupted"

    summary = {
        "dserver_log": str(dserver_log),
        "target_comm": args.target_comm,
        "stop_reason": stop_reason,
        "elapsed_seconds": time.monotonic() - start_mono,
        "armed": armed_mono is not None,
        "baseline_taken": baseline_taken,
        "freeze_samples": freeze_samples,
        "gdb_samples_taken": gdb_samples_taken,
        "samples": samples,
        "errors": errors,
    }
    (out_dir / "observer-summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
