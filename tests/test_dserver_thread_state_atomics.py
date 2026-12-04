"""Tests for darlingserver thread-state atomics and dtape_mutex_try_lock fixes."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools import build_dserver_state_race_fix as builder

REPO_ROOT = Path(__file__).resolve().parent.parent
PATCH_PATH = REPO_ROOT / "native/patches/darlingserver-thread-state-atomics.patch"

STRESS_HARNESS_C = r"""
#include <assert.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

#define TH_WAIT        0x01
#define TH_SUSP        0x02
#define TH_RUN         0x04
#define TH_UNINT       0x08
#define TH_TERMINATE   0x10
#define TH_WAIT_REPORT 0x40

typedef struct {
    volatile int state;
    atomic_int pub_lock;
} mock_thread_t;

static void spin_lock(atomic_int *l) {
    while (atomic_exchange_explicit(l, 1, memory_order_acquire) != 0) {
        __builtin_ia32_pause();
    }
}

static bool spin_try_lock(atomic_int *l) {
    return atomic_exchange_explicit(l, 1, memory_order_acquire) == 0;
}

static void spin_unlock(atomic_int *l) {
    atomic_store_explicit(l, 0, memory_order_release);
}

static void atomic_entering(mock_thread_t *t) {
    __atomic_fetch_or(&t->state, TH_RUN, __ATOMIC_ACQ_REL);
}

static void atomic_exiting(mock_thread_t *t) {
    __atomic_fetch_and(&t->state, ~TH_RUN, __ATOMIC_ACQ_REL);
}

static void atomic_mark_wait(mock_thread_t *t) {
    __atomic_store_n(&t->state, TH_WAIT, __ATOMIC_RELEASE);
}

static void atomic_unblock(mock_thread_t *t) {
    int old_state = __atomic_load_n(&t->state, __ATOMIC_RELAXED);
    int new_state;
    do {
        new_state = (old_state | TH_RUN) & ~(TH_WAIT | TH_UNINT | TH_WAIT_REPORT);
    } while (!__atomic_compare_exchange_n(&t->state, &old_state, new_state,
        false, __ATOMIC_ACQ_REL, __ATOMIC_RELAXED));
}

typedef struct {
    mock_thread_t thread;
    atomic_int phase;
    atomic_int stop;
    int iterations;
    long lost_clears;
} state_race_ctx_t;

static void *waker_fn(void *arg) {
    state_race_ctx_t *ctx = (state_race_ctx_t *)arg;
    for (int i = 1; i <= ctx->iterations; ++i) {
        while (atomic_load_explicit(&ctx->phase, memory_order_acquire) != i * 2 - 1) {
            if (atomic_load_explicit(&ctx->stop, memory_order_relaxed)) {
                return NULL;
            }
        }
        atomic_unblock(&ctx->thread);
        spin_lock(&ctx->thread.pub_lock);
        spin_unlock(&ctx->thread.pub_lock);
        if (__atomic_load_n(&ctx->thread.state, __ATOMIC_ACQUIRE) & TH_WAIT) {
            ctx->lost_clears++;
        }
        atomic_store_explicit(&ctx->phase, i * 2, memory_order_release);
    }
    return NULL;
}

static int run_state_race_stress(int iterations) {
    state_race_ctx_t ctx = {
        .thread = {.state = TH_RUN, .pub_lock = 0},
        .phase = 0,
        .stop = 0,
        .iterations = iterations,
        .lost_clears = 0,
    };
    pthread_t th;
    assert(pthread_create(&th, NULL, waker_fn, &ctx) == 0);
    for (int i = 1; i <= iterations; ++i) {
        atomic_entering(&ctx.thread);
        atomic_mark_wait(&ctx.thread);
        if (__atomic_load_n(&ctx.thread.state, __ATOMIC_ACQUIRE) & TH_WAIT) {
            spin_lock(&ctx.thread.pub_lock);
            /* Simulate dropping thread_lock and racing dtape_thread_exiting while unblock runs. */
            atomic_store_explicit(&ctx.phase, i * 2 - 1, memory_order_release);
            atomic_exiting(&ctx.thread);
            spin_unlock(&ctx.thread.pub_lock);
        } else {
            atomic_exiting(&ctx.thread);
            atomic_store_explicit(&ctx.phase, i * 2 - 1, memory_order_release);
        }
        while (atomic_load_explicit(&ctx.phase, memory_order_acquire) != i * 2) {
        }
        assert((__atomic_load_n(&ctx.thread.state, __ATOMIC_ACQUIRE) & TH_WAIT) == 0);
    }
    atomic_store_explicit(&ctx.stop, 1, memory_order_release);
    assert(pthread_join(th, NULL) == 0);
    if (ctx.lost_clears != 0) {
        fprintf(stderr, "FAIL: lost_clears=%ld\n", ctx.lost_clears);
        return 1;
    }
    return 0;
}

typedef struct {
    uintptr_t dtape_owner;
    atomic_int dtape_queue_lock;
    atomic_int in_critical;
    long violations;
    atomic_int done;
} mock_mutex_t;

static bool patched_try_lock(mock_mutex_t *m, uintptr_t xthread) {
    if (!spin_try_lock(&m->dtape_queue_lock)) {
        return false;
    }
    if (m->dtape_owner == 0 || m->dtape_owner == xthread) {
        m->dtape_owner = xthread;
        spin_unlock(&m->dtape_queue_lock);
        return true;
    }
    spin_unlock(&m->dtape_queue_lock);
    return false;
}

static void ownerless_unlock(mock_mutex_t *m) {
    spin_unlock(&m->dtape_queue_lock);
}

static bool ownerless_lock(mock_mutex_t *m) {
    while (true) {
        spin_lock(&m->dtape_queue_lock);
        if (m->dtape_owner == 0) {
            return true;
        }
        spin_unlock(&m->dtape_queue_lock);
    }
}

static void owner_unlock(mock_mutex_t *m) {
    spin_lock(&m->dtape_queue_lock);
    m->dtape_owner = 0;
    spin_unlock(&m->dtape_queue_lock);
}

static void *ownerless_worker(void *arg) {
    mock_mutex_t *m = (mock_mutex_t *)arg;
    for (int i = 0; i < 200000; ++i) {
        ownerless_lock(m);
        if (atomic_fetch_add_explicit(&m->in_critical, 1, memory_order_acq_rel) != 0) {
            m->violations++;
        }
        atomic_fetch_sub_explicit(&m->in_critical, 1, memory_order_acq_rel);
        ownerless_unlock(m);
    }
    atomic_store_explicit(&m->done, 1, memory_order_release);
    return NULL;
}

static int run_try_lock_stress(void) {
    mock_mutex_t m = {0};
    pthread_t th;
    assert(pthread_create(&th, NULL, ownerless_worker, &m) == 0);
    while (!atomic_load_explicit(&m.done, memory_order_acquire)) {
        if (patched_try_lock(&m, 0x1234)) {
            if (atomic_fetch_add_explicit(&m.in_critical, 1, memory_order_acq_rel) != 0) {
                m.violations++;
            }
            atomic_fetch_sub_explicit(&m.in_critical, 1, memory_order_acq_rel);
            owner_unlock(&m);
        }
    }
    assert(pthread_join(th, NULL) == 0);
    if (m.violations != 0) {
        fprintf(stderr, "FAIL: mutex violations=%ld\n", m.violations);
        return 1;
    }
    return 0;
}

int main(void) {
    if (run_state_race_stress(500000) != 0) {
        return 1;
    }
    if (run_try_lock_stress() != 0) {
        return 2;
    }
    printf("PASS 500000 state-race + try_lock iterations\n");
    return 0;
}
"""


class DarlingServerThreadStateAtomicsTests(unittest.TestCase):
    def test_c_stress_harness_passes_zero_lost_clears_and_zero_mutex_violations(self) -> None:
        cc = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
        self.assertIsNotNone(cc, "C compiler required for stress test")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = tmp_path / "stress.c"
            exe = tmp_path / "stress"
            src.write_text(STRESS_HARNESS_C, encoding="utf-8")
            subprocess.run(
                [cc, "-O2", "-pthread", str(src), "-o", str(exe)],
                check=True,
                capture_output=True,
                text=True,
            )
            res = subprocess.run([str(exe)], check=True, capture_output=True, text=True)
            self.assertIn("PASS 500000", res.stdout)

    def test_patch_covers_locks_and_thread_state(self) -> None:
        self.assertTrue(PATCH_PATH.is_file(), f"Missing patch {PATCH_PATH}")
        text = PATCH_PATH.read_text(encoding="utf-8")
        self.assertIn("duct-tape/src/locks.c", text)
        self.assertIn("duct-tape/src/thread.c", text)
        self.assertIn("libsimple_lock_try_lock(&mutex->dtape_queue_lock)", text)
        self.assertIn("__atomic_fetch_or(&thread->xnu_thread.state, TH_RUN, __ATOMIC_ACQ_REL)", text)
        self.assertIn("__atomic_fetch_and(&thread->xnu_thread.state, ~TH_RUN, __ATOMIC_ACQ_REL)", text)
        self.assertIn("__atomic_compare_exchange_n(&xthread->state", text)

    def test_builder_collect_compile_rows_and_link_args(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cc_rows = [
                {
                    "directory": "/build/src/external/darlingserver",
                    "command": f"clang++ -c s{i}.cpp -o s{i}.o",
                    "file": f"s{i}.cpp",
                    "output": f"src/external/darlingserver/CMakeFiles/darlingserver.dir/src/s{i}.cpp.o",
                }
                for i in range(17)
            ]
            for name in ("locks.c", "memory.c", "thread.c", "timer.c"):
                cc_rows.append(
                    {
                        "directory": "/build/src/external/darlingserver/duct-tape",
                        "command": f"clang -c {name} -o {name}.o",
                        "file": f"/src/darling/src/external/darlingserver/duct-tape/src/{name}",
                        "output": f"src/external/darlingserver/duct-tape/CMakeFiles/darlingserver_duct_tape.dir/src/{name}.o",
                    }
                )
            cc_path = root / "compile_commands.json"
            cc_path.write_text(json.dumps(cc_rows), encoding="utf-8")
            selected = builder.collect_compile_rows(cc_path)
            self.assertEqual(len(selected), 20)
            self.assertEqual(
                [r["file"].rsplit("/", 1)[-1] for r in selected[17:]],
                ["locks.c", "memory.c", "thread.c"],
            )
            link_path = root / "link.txt"
            link_path.write_text(
                "/usr/bin/clang++ main.o -o darlingserver duct-tape/libdarlingserver_duct_tape.a ../../libsimple-linux/liblibsimple_darlingserver.a",
                encoding="utf-8",
            )
            link_args = builder.build_link_args(
                link_path,
                ["/out/locks.c.o", "/out/memory.c.o", "/out/thread.c.o"],
            )
            dt_idx = link_args.index("/build/src/external/darlingserver/duct-tape/libdarlingserver_duct_tape.a")
            self.assertEqual(
                link_args[dt_idx - 3 : dt_idx],
                ["/out/locks.c.o", "/out/memory.c.o", "/out/thread.c.o"],
            )

    def test_rewrite_args_for_host_maps_compiler_and_paths(self) -> None:
        raw_cpp = [
            "/usr/bin/clang++",
            '-DXSIM_MAIN_VERDICT_HEADER="/src/darling/src/startup/mldr/xsim-main-verdict.hpp"',
            "-I/src/darling/src/external/darlingserver/include",
            "-I/src/darling/src/include",
            "-I/build/src/include",
            "-include",
            "/build/xsim-loader-hash.h",
            "-o",
            "/out/CMakeFiles/darlingserver.dir/src/darlingserver.cpp.o",
            "-c",
            "/src/darling/src/external/darlingserver/src/darlingserver.cpp",
        ]
        rewritten_cpp = builder.rewrite_args_for_host(
            raw_cpp,
            source=Path("/cache/rb1/fix-src"),
            darling_src=Path("/cache/rb1/darling"),
            build_dir=Path("/cache/v1/b1/darling/build"),
            out_dir=Path("/cache/fix/objects-fix"),
        )
        self.assertEqual(
            rewritten_cpp,
            [
                "/usr/bin/clang++-18",
                '-DXSIM_MAIN_VERDICT_HEADER="/cache/rb1/darling/src/startup/mldr/xsim-main-verdict.hpp"',
                "-I/cache/rb1/fix-src/include",
                "-I/cache/rb1/darling/src/include",
                "-I/cache/v1/b1/darling/build/src/include",
                "-include",
                "/cache/v1/b1/darling/build/xsim-loader-hash.h",
                "-o",
                "/cache/fix/objects-fix/CMakeFiles/darlingserver.dir/src/darlingserver.cpp.o",
                "-c",
                "/cache/rb1/fix-src/src/darlingserver.cpp",
            ],
        )
        rewritten_c = builder.rewrite_args_for_host(
            ["/usr/bin/clang", "-c", "/src/darling/src/external/darlingserver/duct-tape/src/locks.c"],
            source=Path("/cache/rb1/fix-src"),
            darling_src=Path("/cache/rb1/darling"),
            build_dir=Path("/cache/v1/b1/darling/build"),
            out_dir=Path("/cache/fix/objects-fix"),
        )
        self.assertEqual(
            rewritten_c,
            ["/usr/bin/clang-18", "-c", "/cache/rb1/fix-src/duct-tape/src/locks.c"],
        )


if __name__ == "__main__":
    unittest.main()
