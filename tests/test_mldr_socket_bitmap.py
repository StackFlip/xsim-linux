"""Offline unit and ASan/UBSan tests for Darling mldr socket_bitmap allocator fix."""
from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
PATCH_PATH = REPO_ROOT / "native/patches/mldr-socket-bitmap-fix.patch"
MLDR_SOURCE = Path("/mnt/DATA/xsim-linux-cache/rb1/darling/src/startup/mldr/mldr.c")

HARNESS_HEADER = r"""
#include <assert.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
"""

HARNESS_MAIN = r"""
static void reset_bitmap(socket_bitmap_t *bm, int highest) {
    free(bm->bits);
    bm->bits = NULL;
    bm->bit_length = 0;
    bm->next_index = 0;
    bm->highest = highest;
}

static void test_sixteen_thread_regression(void) {
    socket_bitmap_t bm = { .mutex = PTHREAD_MUTEX_INITIALIZER };
    reset_bitmap(&bm, 1023);

    int fds[16];
    for (int i = 0; i < 16; ++i) {
        fds[i] = socket_bitmap_get(&bm);
        assert(fds[i] == 1023 - i);
    }
    assert(bm.bit_length == 16);

    for (int i = 8; i < 16; ++i) {
        socket_bitmap_put(&bm, fds[i]);
    }
    assert(bm.bit_length == 8);
    assert(bm.next_index == 8);

    for (int i = 0; i < 8; ++i) {
        int next = socket_bitmap_get(&bm);
        for (int live = 0; live < 8; ++live) {
            assert(next != fds[live]);
        }
        assert(next == 1023 - (8 + i));
    }
    reset_bitmap(&bm, 1023);
}

static void test_shrink_to_zero_and_regrow(void) {
    socket_bitmap_t bm = { .mutex = PTHREAD_MUTEX_INITIALIZER };
    for (int n = 1; n <= 16; ++n) {
        reset_bitmap(&bm, 1023);
        int fds[16];
        for (int i = 0; i < n; ++i) {
            fds[i] = socket_bitmap_get(&bm);
            assert(fds[i] >= 0);
        }
        for (int i = n - 1; i >= 0; --i) {
            socket_bitmap_put(&bm, fds[i]);
        }
        assert(bm.bit_length == 0);
        assert(bm.bits == NULL);
        assert(bm.next_index == 0);

        for (int i = 0; i < n; ++i) {
            int fd = socket_bitmap_get(&bm);
            assert(fd == 1023 - i);
        }
    }
    reset_bitmap(&bm, 1023);
}

static void test_partial_byte_shrink_and_next_index_clamp(void) {
    socket_bitmap_t bm = { .mutex = PTHREAD_MUTEX_INITIALIZER };
    reset_bitmap(&bm, 1023);

    int fds[20];
    for (int i = 0; i < 20; ++i) {
        fds[i] = socket_bitmap_get(&bm);
        assert(fds[i] == 1023 - i);
    }
    assert(bm.bit_length == 20);

    for (int i = 19; i >= 17; --i) {
        socket_bitmap_put(&bm, fds[i]);
    }
    assert(bm.bit_length == 17);
    assert(bm.next_index == 17);

    int realloced[3];
    for (int i = 0; i < 3; ++i) {
        realloced[i] = socket_bitmap_get(&bm);
        for (int live = 0; live < 17; ++live) {
            assert(realloced[i] != fds[live]);
        }
        assert(realloced[i] == 1023 - (17 + i));
    }

    /* Also exercise freeing lower gap first so next_index < tail before shrink. */
    reset_bitmap(&bm, 1023);
    int g[5];
    for (int i = 0; i < 5; ++i) {
        g[i] = socket_bitmap_get(&bm);
    }
    socket_bitmap_put(&bm, g[2]);
    socket_bitmap_put(&bm, g[3]);
    assert(bm.next_index == 2);
    socket_bitmap_put(&bm, g[4]);
    assert(bm.bit_length == 2);
    assert(bm.next_index == 2);
    int again = socket_bitmap_get(&bm);
    assert(again == g[2]);

    reset_bitmap(&bm, 1023);
}

static void test_bounds_and_exhaustion(void) {
    socket_bitmap_t bm = { .mutex = PTHREAD_MUTEX_INITIALIZER };
    reset_bitmap(&bm, 15);

    int live[16];
    for (int i = 0; i < 16; ++i) {
        live[i] = socket_bitmap_get(&bm);
        assert(live[i] == 15 - i);
    }
    assert(socket_bitmap_get(&bm) == -1);
    assert(bm.bit_length == 16);

    /* Invalid puts must be safe no-ops. */
    socket_bitmap_put(&bm, -1);
    socket_bitmap_put(&bm, 16);
    assert(bm.bit_length == 16);

    socket_bitmap_put(&bm, live[5]);
    assert(socket_bitmap_get(&bm) == live[5]);
    assert(socket_bitmap_get(&bm) == -1);

    reset_bitmap(&bm, 15);
}

static void test_randomized_stress(void) {
    enum { MAX_LIVE = 64, HIGHEST = 1023 };
    socket_bitmap_t bm = { .mutex = PTHREAD_MUTEX_INITIALIZER };
    reset_bitmap(&bm, HIGHEST);

    int live[MAX_LIVE];
    int count = 0;
    bool in_use[HIGHEST + 1];
    memset(in_use, 0, sizeof(in_use));

    uint32_t rng = 0x13579bdfu;
    for (int step = 0; step < 50000; ++step) {
        rng = rng * 1664525u + 1013904223u;
        bool do_alloc = (count == 0) || (count < MAX_LIVE && ((rng >> 16) % 100u) < 55u);
        if (do_alloc) {
            int fd = socket_bitmap_get(&bm);
            assert(fd >= 0 && fd <= HIGHEST);
            assert(!in_use[fd]);
            in_use[fd] = true;
            live[count++] = fd;
        } else {
            int idx = (int)((rng >> 20) % (uint32_t)count);
            int fd = live[idx];
            assert(in_use[fd]);
            in_use[fd] = false;
            live[idx] = live[--count];
            socket_bitmap_put(&bm, fd);
        }
        assert(bm.next_index <= bm.bit_length);
    }

    while (count > 0) {
        int fd = live[--count];
        assert(in_use[fd]);
        in_use[fd] = false;
        socket_bitmap_put(&bm, fd);
    }
    assert(bm.bit_length == 0);
    assert(bm.bits == NULL);
    assert(bm.next_index == 0);
}

static void test_global_singleton_rlimit_init(void) {
    struct rlimit lim;
    assert(getrlimit(RLIMIT_NOFILE, &lim) == 0);
    int expected_first = (lim.rlim_cur == RLIM_INFINITY) ? 1023 : (int)(lim.rlim_cur - 1);
    int fd0 = socket_bitmap_get(&socket_bitmap);
    assert(fd0 == expected_first);
    socket_bitmap_put(&socket_bitmap, fd0);
    assert(socket_bitmap.bit_length == 0);
    assert(socket_bitmap.bits == NULL);
    assert(socket_bitmap.next_index == 0);
}

int main(void) {
    test_global_singleton_rlimit_init();
    test_sixteen_thread_regression();
    test_shrink_to_zero_and_regrow();
    test_partial_byte_shrink_and_next_index_clamp();
    test_bounds_and_exhaustion();
    test_randomized_stress();
    return 0;
}
"""


def _extract_socket_bitmap_c(source_text: str) -> str:
    start_marker = "typedef struct socket_bitmap {"
    end_marker = "int __mldr_create_rpc_socket(void)"
    start = source_text.index(start_marker)
    end = source_text.index(end_marker, start)
    return source_text[start:end]


class MldrSocketBitmapTests(unittest.TestCase):
    def test_patch_exists_and_contains_expected_fixes(self) -> None:
        self.assertTrue(PATCH_PATH.is_file(), f"Missing patch {PATCH_PATH}")
        patch_text = PATCH_PATH.read_text(encoding="utf-8")
        self.assertIn("src/startup/mldr/mldr.c", patch_text)
        self.assertIn("!= 0", patch_text)
        self.assertIn("bitmap->next_index > bitmap->bit_length", patch_text)
        self.assertIn("free(bitmap->bits);", patch_text)
        self.assertIn("bitmap->bits = NULL;", patch_text)

    def test_extracted_socket_bitmap_with_asan_ubsan(self) -> None:
        if not MLDR_SOURCE.is_file():
            self.skipTest(f"Darling mldr source absent: {MLDR_SOURCE}")

        clang = shutil.which("clang-18") or shutil.which("clang")
        self.assertIsNotNone(clang, "clang-18 or clang required")

        source_text = MLDR_SOURCE.read_text(encoding="utf-8")
        snippet = _extract_socket_bitmap_c(source_text)
        self.assertRegex(snippet, r"&\s*\(1u\s*<<\s*\(tail\s*%\s*8\)\)\)\s*!=\s*0")
        self.assertIn("free(bitmap->bits);", snippet)
        self.assertIn("bitmap->next_index = bitmap->bit_length;", snippet)

        c_program = HARNESS_HEADER + "\n" + snippet + "\n" + HARNESS_MAIN
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            c_path = tmp_dir / "socket_bitmap_harness.c"
            bin_path = tmp_dir / "socket_bitmap_harness"
            c_path.write_text(c_program, encoding="utf-8")

            comp = subprocess.run(
                [
                    clang,
                    "-std=gnu11",
                    "-O2",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-fsanitize=address,undefined",
                    "-pthread",
                    str(c_path),
                    "-o",
                    str(bin_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(comp.returncode, 0, f"Compile failed:\n{comp.stderr}")

            env = dict(os.environ)
            env.setdefault("ASAN_OPTIONS", "detect_leaks=1:abort_on_error=1")
            env.setdefault("UBSAN_OPTIONS", "halt_on_error=1:print_stacktrace=1")
            run = subprocess.run(
                [str(bin_path)],
                env=env,
                timeout=30,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(run.returncode, 0, f"Harness failed:\nstdout={run.stdout}\nstderr={run.stderr}")


if __name__ == "__main__":
    unittest.main()
