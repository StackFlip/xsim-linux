"""Offline tests for tools/capture_proc_bt.py including ordinary-signal forwarding and fault capture."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import capture_proc_bt

SYNTHETIC_FAULT_C = r"""
#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <unistd.h>

static volatile sig_atomic_t rt_count = 0;
static volatile sig_atomic_t trap_count = 0;

static void handler(int signo) {
    if (signo == SIGTRAP) {
        trap_count++;
    } else if (signo == SIGRTMIN + 1) {
        rt_count++;
    }
}

__attribute__((noinline)) static void trigger_fault(volatile int *ptr) {
    *ptr = 42;
}

int main(int argc, char **argv) {
    if (argc < 4) return 2;
    struct rlimit r = {0, 0};
    setrlimit(RLIMIT_CORE, &r);
    alarm(20);
    prctl(PR_SET_PTRACER, PR_SET_PTRACER_ANY, 0, 0, 0);
    signal(SIGRTMIN + 1, handler);
    signal(SIGTRAP, handler);

    FILE *pidf = fopen(argv[1], "w");
    if (!pidf) return 3;
    fprintf(pidf, "%d\n", getpid());
    fclose(pidf);

    while (access(argv[2], F_OK) != 0) {
        usleep(1000);
    }

    raise(SIGRTMIN + 1);
    __asm__ volatile("int3");

    FILE *cntf = fopen(argv[3], "w");
    if (cntf) {
        fprintf(cntf, "rt=%d trap=%d\n", (int)rt_count, (int)trap_count);
        fclose(cntf);
    }
    trigger_fault((volatile int *)0);
    return 0;
}
"""

SYNTHETIC_SLEEP_C = r"""
#define _GNU_SOURCE
#include <pthread.h>
#include <stdio.h>
#include <sys/prctl.h>
#include <unistd.h>

__attribute__((noinline)) static void *worker_sleep(void *arg) {
    (void)arg;
    sleep(20);
    return NULL;
}

int main(int argc, char **argv) {
    if (argc < 2) return 2;
    alarm(20);
    prctl(PR_SET_PTRACER, PR_SET_PTRACER_ANY, 0, 0, 0);
    pthread_t th;
    pthread_create(&th, NULL, worker_sleep, NULL);
    FILE *pidf = fopen(argv[1], "w");
    if (!pidf) return 3;
    fprintf(pidf, "%d\n", getpid());
    fclose(pidf);
    sleep(20);
    return 0;
}
"""


class CaptureProcBtTests(unittest.TestCase):
    def _compile(self, code: str, tmp: Path, name: str) -> Path:
        src = tmp / f"{name}.c"
        exe = tmp / name
        src.write_text(code, encoding="utf-8")
        subprocess.run(
            ["gcc", "-O0", "-g", str(src), "-pthread", "-o", str(exe)],
            check=True,
            capture_output=True,
            text=True,
        )
        return exe

    def test_until_fault_forwards_sigrtmin1_and_sigtrap_before_capturing_segv(self):
        if not (shutil.which("gcc") and shutil.which("gdb")):
            self.skipTest("gcc and gdb are required")
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            exe = self._compile(SYNTHETIC_FAULT_C, tmp, "synth_fault")
            pid_file = tmp / "pid"
            go_file = tmp / "go"
            cnt_file = tmp / "counts"
            out_json = tmp / "capture.json"

            proc = subprocess.Popen([str(exe), str(pid_file), str(go_file), str(cnt_file)])
            try:
                deadline = time.monotonic() + 5.0
                while not pid_file.is_file() or not pid_file.read_text().strip():
                    if time.monotonic() > deadline:
                        self.fail("synthetic fault helper did not publish PID")
                    time.sleep(0.01)

                # Attach gdb via CLI --until-fault, release go_file shortly after attach starts.
                def release_go():
                    time.sleep(0.6)
                    go_file.write_text("go\n", encoding="utf-8")

                import threading
                t = threading.Thread(target=release_go, daemon=True)
                t.start()

                res = subprocess.run(
                    [
                        sys.executable,
                        str(ROOT / "tools/capture_proc_bt.py"),
                        "--pid",
                        str(proc.pid),
                        "--until-fault",
                        "--timeout",
                        "10",
                        "--output",
                        str(out_json),
                    ],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                payload = json.loads(res.stdout)
                self.assertTrue(payload["faulted"], payload)
                self.assertEqual(payload["fault_signal"], signal.SIGSEGV)
                sigs = [e["signo"] for e in payload["events"] if e["kind"] == "signal"]
                self.assertEqual(sigs, [signal.SIGRTMIN + 1, signal.SIGTRAP, signal.SIGSEGV], payload)
                self.assertIn("trigger_fault", payload["backtrace_all"])
                self.assertTrue(out_json.is_file())
                self.assertTrue(out_json.with_suffix(".txt").is_file())
                self.assertEqual(cnt_file.read_text(encoding="utf-8").strip(), "rt=1 trap=1")
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait(timeout=5)

    def test_snapshot_captures_wchan_and_all_thread_backtraces(self):
        if not (shutil.which("gcc") and shutil.which("gdb")):
            self.skipTest("gcc and gdb are required")
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            exe = self._compile(SYNTHETIC_SLEEP_C, tmp, "synth_sleep")
            pid_file = tmp / "pid"
            proc = subprocess.Popen([str(exe), str(pid_file)])
            try:
                deadline = time.monotonic() + 5.0
                while not pid_file.is_file() or not pid_file.read_text().strip():
                    if time.monotonic() > deadline:
                        self.fail("synthetic sleep helper did not publish PID")
                    time.sleep(0.01)
                time.sleep(0.2)
                snap = capture_proc_bt.capture_snapshot_local(proc.pid, timeout=10.0)
                self.assertEqual(snap["mode"], "snapshot")
                self.assertEqual(snap["gdb_returncode"], 0, snap["gdb_stderr"])
                self.assertGreaterEqual(len(snap["proc"]["threads"]), 2)
                self.assertTrue(snap["proc"]["maps"].strip())
                self.assertIn("worker_sleep", snap["gdb_stdout"])
                self.assertIsInstance(snap.get("fp_chains"), list)
                self.assertGreaterEqual(len(snap["fp_chains"]), 2)
                for chain in snap["fp_chains"]:
                    self.assertIn("rip", chain)
                    self.assertIn("rbp", chain)
                    self.assertIsInstance(chain["fp_frames"], list)
                self.assertIsInstance(snap.get("t1_stack_qwords"), list)
                self.assertGreater(len(snap["t1_stack_qwords"]), 0)
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait(timeout=5)

    def test_container_cli_forwards_arguments_and_parses_json(self):
        fake = mock.Mock(returncode=0, stdout=json.dumps({"mode": "snapshot", "pid": 77}), stderr="")
        with mock.patch("tools.capture_proc_bt.subprocess.run", return_value=fake) as run_mock:
            buf = json.loads(
                json.dumps(
                    capture_proc_bt.run_container_capture(
                        type("Args", (), {
                            "container": "xsim-clean-metal-step2",
                            "pid": None,
                            "prog": "MobileSafari",
                            "until_fault": False,
                            "all_matches": True,
                            "timeout": 12.0,
                        })()
                    )
                )
            )
            self.assertEqual(buf["pid"], 77)
            cmd = run_mock.call_args.args[0]
            self.assertEqual(cmd[:6], ["docker", "exec", "-i", "--user", "root", "xsim-clean-metal-step2"])
            self.assertIn("input", run_mock.call_args.kwargs)
            self.assertIn("--prog", cmd)
            self.assertIn("MobileSafari", cmd)
            self.assertIn("--all-matches", cmd)


if __name__ == "__main__":
    unittest.main()
