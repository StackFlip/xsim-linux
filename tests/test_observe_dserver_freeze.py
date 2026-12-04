#!/usr/bin/env python3
"""Offline tests for tools/observe_dserver_freeze.py."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

import observe_dserver_freeze as observer


SYNTHETIC_TARGET_C = r"""
#define _GNU_SOURCE
#include <errno.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/epoll.h>
#include <sys/eventfd.h>
#include <sys/prctl.h>
#include <unistd.h>

static volatile sig_atomic_t got_sig = 0;

static void sig_handler(int sig) {
    (void)sig;
    got_sig = 1;
}

static void *worker_fn(void *arg) {
    (void)arg;
    pthread_setname_np(pthread_self(), "synth-worker");
    while (1) {
        usleep(100000);
    }
    return NULL;
}

int main(void) {
    prctl(PR_SET_NAME, "synth-dserver", 0, 0, 0);
#ifdef PR_SET_PTRACER
    prctl(PR_SET_PTRACER, PR_SET_PTRACER_ANY, 0, 0, 0);
#endif

    struct sigaction sa = {0};
    sa.sa_handler = sig_handler;
    sigemptyset(&sa.sa_mask);
    sigaction(SIGRTMIN + 1, &sa, NULL);

    int efd = eventfd(3, EFD_NONBLOCK | EFD_CLOEXEC);
    int epfd = epoll_create1(EPOLL_CLOEXEC);
    if (efd >= 0 && epfd >= 0) {
        struct epoll_event ev = {0};
        ev.events = EPOLLIN;
        ev.data.fd = efd;
        epoll_ctl(epfd, EPOLL_CTL_ADD, efd, &ev);
    }

    pthread_t th;
    if (pthread_create(&th, NULL, worker_fn, NULL) != 0) {
        return 2;
    }

    raise(SIGRTMIN + 1);
    while (!got_sig) {
        usleep(1000);
    }

    printf("READY pid=%d\n", getpid());
    fflush(stdout);

    while (1) {
        usleep(100000);
    }
    return 0;
}
"""


class ObserveDserverFreezeTests(unittest.TestCase):
    def test_log_stall_trigger_and_summary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            log_path = tdir / "dserver.log"
            out_dir = tdir / "out"
            stop_file = tdir / "stop"

            log_path.write_text("line 1\n", encoding="utf-8")

            proc = subprocess.Popen(
                [
                    sys.executable,
                    str(REPO_ROOT / "tools" / "observe_dserver_freeze.py"),
                    "--dserver-log",
                    str(log_path),
                    "--out-dir",
                    str(out_dir),
                    "--min-log-bytes",
                    "128",
                    "--stall-seconds",
                    "0.30",
                    "--baseline-delay",
                    "999.0",
                    "--cooldown-seconds",
                    "5.0",
                    "--max-freeze-samples",
                    "2",
                    "--poll-interval",
                    "0.05",
                    "--max-runtime-seconds",
                    "10.0",
                    "--stop-file",
                    str(stop_file),
                    "--no-gdb",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            try:
                # Grow past min-log-bytes, then pause for >0.3s to trigger sample-01-freeze.txt
                time.sleep(0.1)
                with log_path.open("a", encoding="utf-8") as fh:
                    fh.write("x" * 200 + "\nlast sentinel log line\n")
                    fh.flush()

                freeze1 = out_dir / "sample-01-freeze.txt"
                deadline = time.monotonic() + 3.0
                while time.monotonic() < deadline and not freeze1.exists():
                    time.sleep(0.05)

                self.assertTrue(freeze1.exists(), "sample-01-freeze.txt was not written")
                stop_file.write_text("stop\n", encoding="utf-8")
                rc = proc.wait(timeout=5.0)
                self.assertEqual(rc, 0)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5.0)
                if proc.stdout:
                    proc.stdout.close()
                if proc.stderr:
                    proc.stderr.close()

            content = freeze1.read_text(encoding="utf-8")
            self.assertIn("CAPTURE kind=freeze", content)
            self.assertIn("last sentinel log line", content)
            self.assertIn("--- /proc/net/unix (filtered) ---", content)

            summary = json.loads((out_dir / "observer-summary.json").read_text(encoding="utf-8"))
            self.assertTrue(summary["armed"])
            self.assertGreaterEqual(summary["freeze_samples"], 1)
            self.assertEqual(summary["stop_reason"], "stop_file")

    def test_synthetic_multithreaded_target_proc_and_gdb_capture(self) -> None:
        cc = shutil.which("cc") or shutil.which("gcc")
        gdb = shutil.which("gdb")
        if not cc or not gdb:
            self.skipTest("cc or gdb not available on host")

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            src = tdir / "synth.c"
            bin_path = tdir / "synth"
            log_path = tdir / "dserver.log"
            out_file = tdir / "sample-synth.txt"
            src.write_text(SYNTHETIC_TARGET_C, encoding="utf-8")
            log_path.write_text("synthetic log line\n", encoding="utf-8")

            subprocess.run(
                [cc, "-O0", "-g", "-pthread", str(src), "-o", str(bin_path)],
                check=True,
                timeout=15.0,
            )

            target = subprocess.Popen(
                [str(bin_path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            try:
                assert target.stdout is not None
                ready_line = target.stdout.readline().strip()
                self.assertIn("READY pid=", ready_line)

                rec = observer.capture_snapshot(
                    dserver_log=log_path,
                    out_file=out_file,
                    kind="freeze",
                    staleness_seconds=2.5,
                    target_comm="synth-dserver",
                    enable_gdb=True,
                    allow_gdb=True,
                )
                self.assertEqual(rec["target_pid"], target.pid)
                self.assertGreaterEqual(len(rec["target_tids"]), 2)
                self.assertTrue(rec["gdb_ok"], f"gdb attach failed:\n{out_file.read_text(encoding='utf-8')}")
                self.assertIsNone(target.poll(), "capture_snapshot killed target process")
            finally:
                target.terminate()
                target.wait(timeout=5.0)
                if target.stdout:
                    target.stdout.close()
                if target.stderr:
                    target.stderr.close()

            txt = out_file.read_text(encoding="utf-8")
            self.assertIn("synth-dserver", txt)
            self.assertIn("synth-worker", txt)
            self.assertIn("wchan=", txt)
            self.assertIn("anon_inode:[eventfd]", txt)
            self.assertIn("eventfd-count:", txt)
            self.assertIn("anon_inode:[eventpoll]", txt)
            self.assertIn("eventpoll_summary: total_tfds=", txt)
            self.assertIn("tfd:", txt)
            self.assertIn("mono_ns_before=", txt)
            self.assertIn("mono_ns_after=", txt)
            self.assertIn("worker_fn", txt)
            self.assertIn("Thread ", txt)

    def test_summarize_eventpoll_fdinfo_handles_large_list(self) -> None:
        header = ["pos:\t0", "flags:\t02000002", "mnt_id:\t19", "ino:\t63"]
        tfds = [
            f"tfd: {100 + i:8d} events: 8000001d data: 7805b400{i:04x}  pos:0 ino:e50000 sdev:a"
            for i in range(347)
        ]
        tfds.extend(
            [
                "tfd:        8 events: 8000001d data:     5a3e00852570  pos:0 ino:e542cf sdev:a",
                "tfd:        9 events:       19 data:     5a3e00852804  pos:0 ino:a00001 sdev:6",
                "tfd:       11 events:       19 data:     5a3e00852808  pos:0 ino:a00002 sdev:6",
            ]
        )
        raw = "\n".join([*header, *tfds]) + "\n"
        self.assertGreater(len(raw.encode("utf-8")), 24 * 1024)

        summary = observer.summarize_eventpoll_fdinfo(raw)
        self.assertEqual(summary[0], "eventpoll_summary: total_tfds=350")
        joined = "\n".join(summary)
        self.assertIn("tfd:        8", joined)
        self.assertIn("tfd:        9", joined)
        self.assertIn("tfd:       11", joined)

    def test_gdb_freeze_only_skips_baseline_gdb(self) -> None:
        from unittest import mock

        parsed = observer.parse_args(
            [
                "--dserver-log",
                "/tmp/dserver.log",
                "--out-dir",
                "/tmp/out",
                "--gdb-freeze-only",
            ]
        )
        self.assertTrue(parsed.gdb_freeze_only)

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            log_path = tdir / "dserver.log"
            out_dir = tdir / "out"
            log_path.write_text("x" * 200 + "\n", encoding="utf-8")

            calls: list[tuple[str, bool]] = []

            def fake_capture(**kwargs: object) -> dict[str, object]:
                calls.append((str(kwargs["kind"]), bool(kwargs["enable_gdb"])))
                return {
                    "file": str(kwargs["out_file"]),
                    "kind": kwargs["kind"],
                    "gdb_ran": False,
                    "gdb_ok": False,
                }

            with mock.patch.object(observer, "capture_snapshot", side_effect=fake_capture):
                rc = observer.main(
                    [
                        "--dserver-log",
                        str(log_path),
                        "--out-dir",
                        str(out_dir),
                        "--min-log-bytes",
                        "64",
                        "--baseline-delay",
                        "0.0",
                        "--stall-seconds",
                        "0.15",
                        "--cooldown-seconds",
                        "0.5",
                        "--max-freeze-samples",
                        "1",
                        "--max-gdb-samples",
                        "1",
                        "--gdb-freeze-only",
                        "--poll-interval",
                        "0.02",
                        "--max-runtime-seconds",
                        "5.0",
                    ]
                )

            self.assertEqual(rc, 0)
            self.assertEqual(calls, [("baseline", False), ("freeze", True)])

    def test_build_gdb_command_includes_server_details_and_refuses_apple(self) -> None:
        cmd = observer.build_gdb_command(4242, "darlingserver")
        joined = "\n".join(cmd)
        self.assertIn("KA_DETAIL", joined)
        self.assertIn("SEM ", joined)
        self.assertIn("TQ_LOCK", joined)
        self.assertIn("PERM[0]", joined)
        self.assertIn("PERM[9]", joined)

        for apple_comm in ("SpringBoard", "backboardd", "iconservicesagent", "launchd_sim"):
            self.assertEqual(observer.build_gdb_command(4242, apple_comm), [])
            ok, lines = observer.run_gdb_snapshot(4242, apple_comm)
            self.assertFalse(ok)
            self.assertTrue(any("refused gdb on Apple binary" in line for line in lines))


if __name__ == "__main__":
    unittest.main()
