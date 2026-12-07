#!/usr/bin/env python3
"""Capture /proc thread wait channels and gdb backtraces for host or container processes."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

FATAL_SIGNALS = (4, 6, 7, 8, 11)  # SIGILL, SIGABRT, SIGBUS, SIGFPE, SIGSEGV

SNAPSHOT_GDB_TEMPLATE = r"""
import json
import struct
import gdb

OUT_PATH = {out_path!r}

gdb.execute("set pagination off", to_string=True)
gdb.execute("set print thread-events off", to_string=True)
gdb.execute("set confirm off", to_string=True)

info_threads = ""
backtrace_all = ""
fp_chains = []
t1_stack_qwords = []

try:
    info_threads = gdb.execute("info threads", to_string=True)
except Exception as exc:
    info_threads = f"<info threads error: {{exc}}>\n"

try:
    backtrace_all = gdb.execute("thread apply all bt 30", to_string=True)
except Exception as exc:
    backtrace_all = f"<thread apply all bt error: {{exc}}>\n"

inf = gdb.selected_inferior()
if inf and inf.pid:
    for thr in inf.threads():
        try:
            thr.switch()
            rip = int(gdb.parse_and_eval("(unsigned long long)$rip")) & 0xFFFFFFFFFFFFFFFF
            rsp = int(gdb.parse_and_eval("(unsigned long long)$rsp")) & 0xFFFFFFFFFFFFFFFF
            rbp = int(gdb.parse_and_eval("(unsigned long long)$rbp")) & 0xFFFFFFFFFFFFFFFF
        except Exception as exc:
            fp_chains.append({{
                "num": int(getattr(thr, "num", 0)),
                "lwp": int(thr.ptid[1]) if getattr(thr, "ptid", None) else 0,
                "error": str(exc),
                "fp_frames": [],
            }})
            continue

        frames = []
        cur_rbp = rbp
        for _ in range(24):
            if cur_rbp < 0x1000 or (cur_rbp & 0x7) != 0:
                break
            try:
                raw = bytes(inf.read_memory(cur_rbp, 16))
            except Exception:
                break
            next_rbp, ret_addr = struct.unpack("<QQ", raw)
            frames.append(hex(ret_addr))
            if next_rbp <= cur_rbp or (next_rbp - cur_rbp) > 0x200000:
                break
            cur_rbp = next_rbp

        if thr.num == 1 and rsp >= 0x1000:
            try:
                raw_stk = bytes(inf.read_memory(rsp, 256))
                t1_stack_qwords = [hex(v) for v in struct.unpack("<32Q", raw_stk)]
            except Exception:
                t1_stack_qwords = []

        fp_chains.append({{
            "num": int(thr.num),
            "lwp": int(thr.ptid[1]) if getattr(thr, "ptid", None) else 0,
            "rip": hex(rip),
            "rsp": hex(rsp),
            "rbp": hex(rbp),
            "fp_frames": frames,
        }})

payload = {{
    "info_threads": info_threads,
    "backtrace_all": backtrace_all,
    "fp_chains": fp_chains,
    "t1_stack_qwords": t1_stack_qwords,
}}
with open(OUT_PATH, "w", encoding="utf-8") as fh:
    json.dump(payload, fh, indent=2)
"""

UNTIL_FAULT_GDB_TEMPLATE = r"""
import json
import time
import gdb

OUT_PATH = {out_path!r}
DEADLINE = time.monotonic() + {timeout_s!r}
FATAL_SIGNALS = set({fatal_signals!r})

events = []
gdb.execute("set pagination off", to_string=True)
gdb.execute("set print thread-events off", to_string=True)
gdb.execute("set confirm off", to_string=True)

faulted = False
fault_signal = None
si_code_final = None
info_threads = ""
backtrace_all = ""
registers = ""
timed_out = False

action = "continue"
while gdb.selected_inferior().pid:
    if time.monotonic() >= DEADLINE:
        timed_out = True
        break
    try:
        gdb.execute(action, to_string=True)
    except gdb.error as exc:
        events.append({{"kind": "gdb_error", "message": str(exc), "monotonic": time.monotonic()}})
        break
    if not gdb.selected_inferior().pid:
        events.append({{"kind": "exited", "monotonic": time.monotonic()}})
        break
    try:
        signo = int(gdb.parse_and_eval("$_siginfo.si_signo"))
        code = int(gdb.parse_and_eval("$_siginfo.si_code"))
    except Exception as exc:
        events.append({{"kind": "stop_no_siginfo", "error": str(exc), "monotonic": time.monotonic()}})
        break
    events.append({{"kind": "signal", "signo": signo, "si_code": code, "monotonic": time.monotonic()}})
    if signo in FATAL_SIGNALS:
        faulted = True
        fault_signal = signo
        si_code_final = code
        info_threads = gdb.execute("info threads", to_string=True)
        backtrace_all = gdb.execute("thread apply all bt 30", to_string=True)
        registers = gdb.execute("info registers", to_string=True)
        break
    if signo == 19:  # SIGSTOP
        info_threads = gdb.execute("info threads", to_string=True)
        backtrace_all = gdb.execute("thread apply all bt 30", to_string=True)
        break
    sig_names = {{
        1: "SIGHUP", 2: "SIGINT", 3: "SIGQUIT", 5: "SIGTRAP", 10: "SIGUSR1",
        12: "SIGUSR2", 13: "SIGPIPE", 14: "SIGALRM", 15: "SIGTERM",
        17: "SIGCHLD", 18: "SIGCONT", 20: "SIGTSTP", 23: "SIGURG", 28: "SIGWINCH",
    }}
    if signo in sig_names:
        action = f"signal {{sig_names[signo]}}"
    elif 32 <= signo <= 64:
        action = f"signal SIG{{signo}}"
    else:
        action = f"signal {{signo}}"

if not faulted and gdb.selected_inferior().pid and not info_threads:
    try:
        info_threads = gdb.execute("info threads", to_string=True)
        backtrace_all = gdb.execute("thread apply all bt 30", to_string=True)
    except gdb.error:
        pass

payload = {{
    "mode": "until-fault",
    "pid": int(gdb.selected_inferior().pid or 0),
    "faulted": faulted,
    "fault_signal": fault_signal,
    "si_code": si_code_final,
    "timed_out": timed_out,
    "events": events,
    "info_threads": info_threads,
    "backtrace_all": backtrace_all,
    "registers": registers,
}}
with open(OUT_PATH, "w", encoding="utf-8") as fh:
    json.dump(payload, fh, indent=2)
"""


def _read_text_quiet(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _read_cmdline(proc_dir: Path) -> str:
    try:
        raw = (proc_dir / "cmdline").read_bytes()
    except OSError:
        return ""
    return raw.replace(b"\x00", b" ").decode("utf-8", errors="replace").strip()


def find_pids_by_name(prog: str, proc_root: Path = Path("/proc")) -> list[dict]:
    """Find matching processes locally in proc_root by substring match against comm/cmdline."""
    needle = prog.lower()
    self_pid = os.getpid()
    matches: list[dict] = []
    for entry in sorted(proc_root.iterdir(), key=lambda p: int(p.name) if p.name.isdigit() else 10**9):
        if not entry.name.isdigit() or int(entry.name) == self_pid:
            continue
        comm = _read_text_quiet(entry / "comm").strip()
        cmdline = _read_cmdline(entry)
        if needle in comm.lower() or needle in cmdline.lower():
            matches.append({"pid": int(entry.name), "comm": comm, "cmdline": cmdline})
    return matches


def read_proc_threads(pid: int, proc_root: Path = Path("/proc")) -> dict:
    """Collect /proc/<pid>/status and per-thread wchan + status lines."""
    pdir = proc_root / str(pid)
    status_text = _read_text_quiet(pdir / "status")
    cmdline = _read_cmdline(pdir)
    threads: list[dict] = []
    task_dir = pdir / "task"
    if task_dir.is_dir():
        for tid_dir in sorted(task_dir.iterdir(), key=lambda p: int(p.name) if p.name.isdigit() else 10**9):
            if not tid_dir.name.isdigit():
                continue
            tid = int(tid_dir.name)
            tstatus = _read_text_quiet(tid_dir / "status")
            state_line = next((l for l in tstatus.splitlines() if l.startswith("State:")), "")
            name_line = next((l for l in tstatus.splitlines() if l.startswith("Name:")), "")
            threads.append(
                {
                    "tid": tid,
                    "name": name_line.split(":", 1)[1].strip() if ":" in name_line else "",
                    "state": state_line.split(":", 1)[1].strip() if ":" in state_line else "",
                    "wchan": _read_text_quiet(tid_dir / "wchan").strip(),
                }
            )
    return {
        "pid": pid,
        "cmdline": cmdline,
        "status_summary": [
            l for l in status_text.splitlines() if l.startswith(("Name:", "State:", "Pid:", "PPid:", "Threads:", "VmRSS:"))
        ],
        "threads": threads,
        "maps": _read_text_quiet(pdir / "maps"),
    }


def capture_snapshot_local(pid: int, timeout: float = 20.0, gdb_bin: str = "gdb") -> dict:
    """Capture /proc threads, gdb backtraces, and x86_64 rbp frame-pointer chains for local pid."""
    proc_info = read_proc_threads(pid)
    with tempfile.TemporaryDirectory(prefix="xsim-snap-") as tmp:
        tmp_dir = Path(tmp)
        out_json = tmp_dir / "snapshot_result.json"
        script_path = tmp_dir / "snapshot.py"
        script_path.write_text(
            SNAPSHOT_GDB_TEMPLATE.format(out_path=str(out_json)),
            encoding="utf-8",
        )
        cmd = [
            gdb_bin,
            "-batch",
            "-p",
            str(pid),
            "-x",
            str(script_path),
        ]
        started = time.monotonic()
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 10.0)
        elapsed = round(time.monotonic() - started, 3)
        payload: dict = {}
        if out_json.is_file():
            payload = json.loads(out_json.read_text(encoding="utf-8"))
        info_threads = payload.get("info_threads", "")
        backtrace_all = payload.get("backtrace_all", "")
        combined_stdout = "\n".join(part for part in (info_threads.rstrip(), backtrace_all.rstrip()) if part)
        if combined_stdout:
            combined_stdout += "\n"
        else:
            combined_stdout = res.stdout
        return {
            "mode": "snapshot",
            "pid": pid,
            "elapsed_seconds": elapsed,
            "gdb_returncode": res.returncode,
            "gdb_stdout": combined_stdout,
            "gdb_stderr": res.stderr,
            "proc": proc_info,
            "fp_chains": payload.get("fp_chains", []),
            "t1_stack_qwords": payload.get("t1_stack_qwords", []),
        }


def capture_until_fault_local(pid: int, timeout: float = 20.0, gdb_bin: str = "gdb") -> dict:
    """Attach gdb to pid, forward ordinary signals (SIGRTMIN+1, SIGTRAP), and capture fault backtrace."""
    proc_before = read_proc_threads(pid)
    with tempfile.TemporaryDirectory(prefix="xsim-bt-") as tmp:
        tmp_dir = Path(tmp)
        out_json = tmp_dir / "gdb_result.json"
        script_path = tmp_dir / "until_fault.py"
        script_path.write_text(
            UNTIL_FAULT_GDB_TEMPLATE.format(
                out_path=str(out_json),
                timeout_s=float(timeout),
                fatal_signals=list(FATAL_SIGNALS),
            ),
            encoding="utf-8",
        )
        cmd = [
            gdb_bin,
            "-batch",
            "-p",
            str(pid),
            "-x",
            str(script_path),
        ]
        started = time.monotonic()
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 10.0)
        elapsed = round(time.monotonic() - started, 3)
        if out_json.is_file():
            payload = json.loads(out_json.read_text(encoding="utf-8"))
        else:
            payload = {"mode": "until-fault", "pid": pid, "faulted": False, "events": []}
        payload["elapsed_seconds"] = elapsed
        payload["gdb_returncode"] = res.returncode
        payload["gdb_stdout"] = res.stdout
        payload["gdb_stderr"] = res.stderr
        payload["proc_before"] = proc_before
        return payload


def run_container_capture(args: argparse.Namespace) -> dict:
    """Execute capture_proc_bt.py inside a running docker container."""
    script_text = Path(__file__).read_text(encoding="utf-8")
    inner_cmd = ["python3", "-"]
    if args.pid is not None:
        inner_cmd.extend(["--pid", str(args.pid)])
    if args.prog is not None:
        inner_cmd.extend(["--prog", args.prog])
    if args.until_fault:
        inner_cmd.append("--until-fault")
    if args.all_matches:
        inner_cmd.append("--all-matches")
    inner_cmd.extend(["--timeout", str(args.timeout)])
    cmd = ["docker", "exec", "-i", "--user", "root", args.container, *inner_cmd]
    res = subprocess.run(cmd, input=script_text, capture_output=True, text=True, timeout=args.timeout + 15.0)
    if res.returncode != 0:
        raise RuntimeError(f"Container capture failed ({res.returncode}): {res.stderr.strip()}")
    return json.loads(res.stdout)


def format_text_report(data: dict) -> str:
    """Format single or multi-process capture result into readable text."""
    lines: list[str] = []
    targets = data.get("targets") if "targets" in data else [data]
    for idx, t in enumerate(targets):
        if idx:
            lines.append("=" * 72)
        lines.append(f"PID: {t.get('pid')} mode={t.get('mode')} rc={t.get('gdb_returncode')}")
        proc = t.get("proc") or t.get("proc_before") or {}
        if proc.get("cmdline"):
            lines.append(f"CMD: {proc['cmdline']}")
        for th in proc.get("threads", []):
            lines.append(f"  TID {th['tid']} ({th['name']}) state={th['state']} wchan={th['wchan']}")
        if t.get("info_threads"):
            lines.append("--- gdb info threads ---")
            lines.append(t["info_threads"].rstrip())
        if t.get("backtrace_all"):
            lines.append("--- gdb thread apply all bt 30 ---")
            lines.append(t["backtrace_all"].rstrip())
        elif t.get("gdb_stdout"):
            lines.append("--- gdb output ---")
            lines.append(t["gdb_stdout"].rstrip())
        if t.get("gdb_stderr"):
            lines.append("--- gdb stderr ---")
            lines.append(t["gdb_stderr"].rstrip())
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--pid", type=int, help="Target PID to inspect")
    group.add_argument("--prog", type=str, help="Substring match on comm/cmdline")
    parser.add_argument("--container", type=str, default=None, help="Optional Docker container name")
    parser.add_argument("--until-fault", action="store_true", help="Attach and forward non-fatal signals until fault")
    parser.add_argument("--all-matches", action="store_true", help="When using --prog, inspect all matching PIDs")
    parser.add_argument("--timeout", type=float, default=20.0, help="Per-target gdb timeout in seconds")
    parser.add_argument("--output", type=Path, default=None, help="Write JSON output to file (plus .txt sidecar)")
    args = parser.parse_args(argv)

    if args.container:
        result = run_container_capture(args)
    else:
        if args.pid is not None:
            pids = [args.pid]
        else:
            found = find_pids_by_name(args.prog)
            if not found:
                raise SystemExit(f"No process matching {args.prog!r}")
            pids = [m["pid"] for m in (found if args.all_matches else [found[-1]])]
        results = [
            capture_until_fault_local(p, timeout=args.timeout)
            if args.until_fault
            else capture_snapshot_local(p, timeout=args.timeout)
            for p in pids
        ]
        result = results[0] if len(results) == 1 else {"targets": results}

    rendered_json = json.dumps(result, indent=2) + "\n"
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered_json, encoding="utf-8")
        args.output.with_suffix(".txt").write_text(format_text_report(result), encoding="utf-8")
    sys.stdout.write(rendered_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
