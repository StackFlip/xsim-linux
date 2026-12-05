"""Offline tests for Step 6d Phase 1 darlingserver fixes, builder, and metal_sim_server fast mode."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools import build_dserver_perf_phase1 as builder
from tools.run_metal_boot_trace import summarize_metal_server_log

REPO_ROOT = Path(__file__).resolve().parent.parent
PATCH_PATH = REPO_ROOT / "native/patches/darlingserver-step6d-perf-phase1.patch"
RUNNER_LEAK_FIX_SRC = Path("/mnt/DATA/xsim-linux-cache/rb1/server-runner-leak-fix")
CANDIDATE_BUNDLE = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6d-p1/b-fix")


WARNING_RATE_TEST_CPP = r"""
#include "warning-rate.hpp"
#include <atomic>
#include <cassert>
#include <memory>
#include <thread>
#include <vector>

int main() {
    XsimWarningRate rate;
    auto a = std::make_shared<int>(1);
    auto b = std::make_shared<int>(2);

    std::atomic<int> emitted{0};
    std::vector<std::thread> workers;
    for (int t = 0; t < 8; ++t) {
        workers.emplace_back([&]() {
            for (int i = 0; i < 2500; ++i) {
                if (XsimWarningRate::emit(rate.count(a, 0))) {
                    emitted.fetch_add(1, std::memory_order_relaxed);
                }
            }
        });
    }
    for (auto& th : workers) {
        th.join();
    }
    // 20000 total counts -> first 5 plus 10000 and 20000 = 7 emitted lines.
    assert(emitted.load() == 7);
    assert(rate.count(a, 0) == 20001);
    assert(rate.count(a, 1) == 1);
    assert(rate.count(b, 0) == 1);

    // Server context (empty shared_ptr) must persist across periodic sweeps.
    assert(rate.count({}, 2) == 1);

    // Grow past 64 distinct processes, drop them, and trigger periodic cleanup via >64 growth and 1024-tick sweep.
    std::vector<std::weak_ptr<int>> dropped_weak;
    for (int i = 0; i < 80; ++i) {
        auto transient = std::make_shared<int>(100 + i);
        dropped_weak.push_back(transient);
        assert(rate.count(transient, 0) == 1);
    }

    // Exercise 1024-tick periodic sweep while server context and b stay valid.
    for (int i = 0; i < 1100; ++i) {
        assert(rate.count({}, 2) == static_cast<uint64_t>(i + 2));
    }
    assert(rate.count(b, 0) == 2);

    // After periodic sweeps ran with transient shared_ptrs gone, weak_ptrs' control blocks were freed.
    for (const auto& w : dropped_weak) {
        assert(w.expired());
    }
    return 0;
}
"""


KERNEL_ASYNC_SIM_CPP = r"""
#include <atomic>
#include <cassert>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <queue>
#include <thread>
#include <vector>

struct SimThread : std::enable_shared_from_this<SimThread> {
    std::mutex mtx;
    std::condition_variable cv;
    bool suspended = false;
    bool terminated = false;
    bool permanent = false;
    std::function<void()> entry;
};

static std::mutex queueLock;
static std::queue<std::function<void()>> runnerQueue;
static std::queue<std::shared_ptr<SimThread>> waiters;
static uint64_t runnersAvailable = 0;
static std::vector<std::shared_ptr<SimThread>> permanentRunners;
static std::mutex workQueueLock;
static std::condition_variable workQueueCv;
static std::queue<std::shared_ptr<SimThread>> workQueue;
static bool stopScheduler = false;
static std::atomic<int> totalTasksExecuted{0};
static std::atomic<int> temporaryRunnersSpawned{0};

static constexpr size_t MAX_PERMANENT = 10;

static void scheduleThread(std::shared_ptr<SimThread> t) {
    {
        std::lock_guard<std::mutex> g(workQueueLock);
        workQueue.push(std::move(t));
    }
    workQueueCv.notify_one();
}

static void suspendThread(const std::shared_ptr<SimThread>& self, std::unique_lock<std::mutex>& qLock) {
    std::unique_lock<std::mutex> lk(self->mtx);
    self->suspended = true;
    qLock.unlock();
    self->cv.wait(lk, [&]() { return !self->suspended || self->terminated; });
}

static void resumeThread(const std::shared_ptr<SimThread>& t) {
    {
        std::lock_guard<std::mutex> lk(t->mtx);
        if (!t->suspended) {
            return;
        }
        t->suspended = false;
    }
    t->cv.notify_one();
}

static void runnerWorker(bool permanent, std::shared_ptr<SimThread> self) {
    bool counted = true;
    do {
        std::unique_lock<std::mutex> lk(queueLock);
        if (!counted) {
            ++runnersAvailable;
            counted = true;
        }

        while (runnerQueue.empty() && permanent && !stopScheduler) {
            waiters.push(self);
            suspendThread(self, lk);
            lk.lock();
        }

        if (runnerQueue.empty()) {
            --runnersAvailable;
            counted = false;
            lk.unlock();
            break;
        }

        --runnersAvailable;
        counted = false;

        auto fn = std::move(runnerQueue.front());
        runnerQueue.pop();
        lk.unlock();

        fn();
    } while (permanent && !stopScheduler);

    std::lock_guard<std::mutex> lk(self->mtx);
    self->terminated = true;
}

static void kernelAsync(std::function<void()> fn) {
    std::shared_ptr<SimThread> wake;
    bool newlySpawned = false;
    {
        std::lock_guard<std::mutex> lk(queueLock);
        runnerQueue.push(std::move(fn));
        if (!waiters.empty()) {
            wake = std::move(waiters.front());
            waiters.pop();
        } else if (runnerQueue.size() > runnersAvailable) {
            ++runnersAvailable;
            auto t = std::make_shared<SimThread>();
            bool permanent = permanentRunners.size() < MAX_PERMANENT;
            t->permanent = permanent;
            t->entry = [permanent, t]() { runnerWorker(permanent, t); };
            if (permanent) {
                permanentRunners.push_back(t);
            } else {
                temporaryRunnersSpawned.fetch_add(1, std::memory_order_relaxed);
            }
            wake = std::move(t);
            newlySpawned = true;
        }
    }
    if (wake) {
        if (newlySpawned) {
            scheduleThread(wake);
        } else {
            resumeThread(wake);
        }
    }
}

int main() {
    std::vector<std::thread> osThreads;
    // Use 4 OS dispatcher threads launching newly-scheduled SimThreads.
    for (int i = 0; i < 4; ++i) {
        osThreads.emplace_back([]() {
            while (true) {
                std::shared_ptr<SimThread> t;
                {
                    std::unique_lock<std::mutex> lk(workQueueLock);
                    workQueueCv.wait(lk, []() { return stopScheduler || !workQueue.empty(); });
                    if (stopScheduler && workQueue.empty()) {
                        return;
                    }
                    t = std::move(workQueue.front());
                    workQueue.pop();
                }
                std::thread([t]() { t->entry(); }).detach();
            }
        });
    }

    constexpr int kProducers = 4;
    constexpr int kPerProducer = 500;
    std::vector<std::thread> producers;
    for (int p = 0; p < kProducers; ++p) {
        producers.emplace_back([&]() {
            for (int i = 0; i < kPerProducer; ++i) {
                kernelAsync([]() {
                    totalTasksExecuted.fetch_add(1, std::memory_order_release);
                });
            }
        });
    }
    for (auto& p : producers) {
        p.join();
    }

    while (totalTasksExecuted.load(std::memory_order_acquire) < kProducers * kPerProducer) {
        std::this_thread::yield();
    }

    // Give parked runners a moment to settle into waiters and verify invariant.
    for (int spin = 0; spin < 200; ++spin) {
        {
            std::lock_guard<std::mutex> lk(queueLock);
            if (runnerQueue.empty() && runnersAvailable == waiters.size() &&
                waiters.size() == permanentRunners.size()) {
                break;
            }
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(2));
    }

    {
        std::lock_guard<std::mutex> lk(queueLock);
        assert(runnerQueue.empty());
        assert(permanentRunners.size() <= MAX_PERMANENT);
        assert(waiters.size() == permanentRunners.size());
        assert(runnersAvailable == waiters.size());
    }

    {
        std::lock_guard<std::mutex> lk(workQueueLock);
        stopScheduler = true;
    }
    workQueueCv.notify_all();
    {
        std::lock_guard<std::mutex> lk(queueLock);
        while (!waiters.empty()) {
            auto w = std::move(waiters.front());
            waiters.pop();
            std::lock_guard<std::mutex> tl(w->mtx);
            w->terminated = true;
            w->cv.notify_all();
        }
    }
    for (auto& th : osThreads) {
        th.join();
    }
    return 0;
}
"""


class DarlingServerPerfPhase1Tests(unittest.TestCase):
    def test_patch_applies_cleanly_to_copy_of_server_runner_leak_fix(self) -> None:
        self.assertTrue(PATCH_PATH.is_file(), f"Missing patch {PATCH_PATH}")
        text = PATCH_PATH.read_text(encoding="utf-8")
        self.assertIn("kernelAsyncWaiters", text)
        self.assertIn("self->suspend(nullptr, &kernelAsyncRunnerQueueLock);", text)
        self.assertIn("case 33:", text)
        self.assertIn("sweepExpiredLocked", text)
        self.assertIn("log.isEnabled(logType)", text)
        self.assertNotIn("+static dtape_semaphore_t* kernelAsyncRunnerQueueSempahore", text)

        if not RUNNER_LEAK_FIX_SRC.is_dir():
            self.skipTest(f"Source directory absent: {RUNNER_LEAK_FIX_SRC}")

        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "server-copy"
            # Copy only the files touched by the patch to avoid duplicating all 33MB.
            touched_rels = (
                "duct-tape/src/stubs.c",
                "internal-include/darlingserver/logging.hpp",
                "internal-include/darlingserver/warning-rate.hpp",
                "src/call.cpp",
                "src/logging.cpp",
                "src/server.cpp",
                "src/thread.cpp",
            )
            for rel in touched_rels:
                dst = copy_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(RUNNER_LEAK_FIX_SRC / rel, dst)

            subprocess.run(["git", "init", "-q"], cwd=copy_dir, check=True)
            subprocess.run(["git", "add", "-A"], cwd=copy_dir, check=True)
            subprocess.run(
                ["git", "apply", "--check", str(PATCH_PATH)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["git", "apply", str(PATCH_PATH)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )

    def test_ensure_opt_level_replaces_lower_opt_and_appends_when_missing(self) -> None:
        self.assertEqual(
            builder.ensure_opt_level(["/usr/bin/clang", "-fPIC", "-c", "a.c"]),
            ["/usr/bin/clang", "-fPIC", "-c", "a.c", "-O2"],
        )
        self.assertEqual(
            builder.ensure_opt_level(["/usr/bin/clang++", "-O0", "-std=c++17", "-Og", "-c", "a.cpp"]),
            ["/usr/bin/clang++", "-O2", "-std=c++17", "-c", "a.cpp"],
        )
        self.assertEqual(
            builder.ensure_opt_level(["/usr/bin/clang++", "-std=c++17", "-O2", "-c", "a.cpp"]),
            ["/usr/bin/clang++", "-std=c++17", "-O2", "-c", "a.cpp"],
        )
        self.assertEqual(builder.ensure_opt_level([]), [])

    def test_collect_compile_rows_and_link_args_include_all_duct_tape_src_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cc_rows = [
                {
                    "directory": "/build/src/external/darlingserver",
                    "command": f"/usr/bin/clang++ -O0 -c s{i}.cpp -o s{i}.o",
                    "file": f"s{i}.cpp",
                    "output": f"src/external/darlingserver/CMakeFiles/darlingserver.dir/src/s{i}.cpp.o",
                }
                for i in range(17)
            ]
            for name in ("locks.c", "memory.c", "stubs.c", "thread.c", "timer.c"):
                cc_rows.append(
                    {
                        "directory": "/build/src/external/darlingserver/duct-tape",
                        "command": f"/usr/bin/clang -c {name} -o {name}.o",
                        "file": f"/src/darling/src/external/darlingserver/duct-tape/src/{name}",
                        "output": f"src/external/darlingserver/duct-tape/CMakeFiles/darlingserver_duct_tape.dir/src/{name}.o",
                    }
                )
            cc_rows.append(
                {
                    "directory": "/build/src/external/darlingserver/duct-tape",
                    "command": "/usr/bin/clang -c waitq.c -o waitq.c.o",
                    "file": "/src/darling/src/external/darlingserver/duct-tape/xnu/osfmk/kern/waitq.c",
                    "output": "src/external/darlingserver/duct-tape/CMakeFiles/darlingserver_duct_tape.dir/xnu/osfmk/kern/waitq.c.o",
                }
            )
            cc_path = root / "compile_commands.json"
            cc_path.write_text(json.dumps(cc_rows), encoding="utf-8")
            selected = builder.collect_compile_rows(cc_path)
            self.assertEqual(len(selected), 22)
            self.assertEqual(
                [r["file"].rsplit("/", 1)[-1] for r in selected[17:]],
                ["locks.c", "memory.c", "stubs.c", "thread.c", "timer.c"],
            )

    def test_warning_rate_periodic_sweep_and_counts(self) -> None:
        cxx = shutil.which("clang++-18") or shutil.which("c++") or shutil.which("g++")
        self.assertIsNotNone(cxx, "C++ compiler required")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = tmp_path / "warning_rate_test.cpp"
            exe = tmp_path / "warning_rate_test"
            src.write_text(WARNING_RATE_TEST_CPP, encoding="utf-8")
            subprocess.run(
                [cxx, "-std=c++17", "-O2", "-pthread", "-I", str(REPO_ROOT / "native/darlingserver"), str(src), "-o", str(exe)],
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run([str(exe)], check=True, timeout=20, capture_output=True, text=True)

    def test_kernel_async_waiter_state_machine_stress(self) -> None:
        cxx = shutil.which("clang++-18") or shutil.which("c++") or shutil.which("g++")
        self.assertIsNotNone(cxx, "C++ compiler required")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = tmp_path / "kernel_async_sim.cpp"
            exe = tmp_path / "kernel_async_sim"
            src.write_text(KERNEL_ASYNC_SIM_CPP, encoding="utf-8")
            subprocess.run(
                [cxx, "-std=c++17", "-O2", "-pthread", str(src), "-o", str(exe)],
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run([str(exe)], check=True, timeout=20, capture_output=True, text=True)

    def test_candidate_bundle_snapshot_verifies_if_built(self) -> None:
        if not CANDIDATE_BUNDLE.is_dir():
            self.skipTest(f"Candidate bundle absent: {CANDIDATE_BUNDLE}")
        snap_sha, manifest = builder.verify_bundle(CANDIDATE_BUNDLE)
        self.assertEqual(len(snap_sha), 64)
        self.assertIn("darlingserver", manifest["files"])
        receipt_path = CANDIDATE_BUNDLE.parent / "build-receipt.json"
        if receipt_path.is_file():
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            self.assertEqual(receipt["changed_files"], ["darlingserver"])
            self.assertEqual(receipt["provider_snapshot_sha256"], snap_sha)
            self.assertEqual(receipt["compile_units"], 46)

    def test_metal_sim_server_fast_mode_source_and_log_summary(self) -> None:
        src = (REPO_ROOT / "native/display/metal_sim_server.c").read_text(encoding="utf-8")
        self.assertIn("XSIM_METAL_SERVER_FAST", src)
        self.assertIn("--fast", src)
        self.assertIn("setvbuf(__stdoutp, g_fast_stdout_buf, 0, sizeof(g_fast_stdout_buf));", src)
        self.assertIn("!g_fast_mode && sync_in_logs_written < 64u", src)

        fast_log = "\n".join(
            [
                "metal-sim-server vulkan_connected socket=/Volumes/SystemRoot/tmp/mvh.sock",
                "metal-sim-server registration pid=12 uid=0 euid=0 service=com.apple.metal.simulator bootstrap_port=1 context=2 context_rc=0 listener_port=3 register_rc=0 self_lookup_rc=0 self_lookup_port=3",
                "metal-sim-server ready service=com.apple.metal.simulator",
                "metal-sim-server peer_connected peer=1 client_pid=42",
                "metal-sim-server recv seq=1 peer=1 client_pid=42 has_messageType=1 messageType=0 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server reply seq=1 handshake connType=0 processRef=1 version=3 registryID=0x100000001 hostFeatureProfile=0",
                "metal-sim-server recv seq=2 peer=1 client_pid=42 has_messageType=1 messageType=1 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server reply seq=2 messageType=1 bufferRef=11 shmem_mode=map_files_fd shmem_retained=0",
                "metal-sim-server recv seq=3 peer=1 client_pid=42 has_messageType=1 messageType=13 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server reply seq=3 messageType=13 op=47 iosurfaceTextureRef=210 width=1170 height=2532 bpr=4736 bpe=4 fmt=0x42475241 alloc=11991040 rot=0",
                "metal-sim-server recv seq=4 peer=1 client_pid=42 has_messageType=1 messageType=6 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server submit seq=4 commandBufferRef=1 commandQueue=2 segments=12 synced_bufs=1 vulkan_rc=0 status=4 error=0 sent_100_101=1",
                "metal-sim-server recv seq=5 peer=1 client_pid=42 has_messageType=1 messageType=10 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server reply seq=5 messageType=10 op=5 getBytes=ok bytes=4096",
                "metal-sim-server recv seq=6 peer=1 client_pid=42 has_messageType=1 messageType=14 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server delete seq=6 peer=1 processRef=1 op=1000 total_size=12 ref=11",
            ]
        )
        summary = summarize_metal_server_log(fast_log)
        self.assertTrue(summary["ready"])
        self.assertEqual(summary["peers"], [{"peer": 1, "client_pid": 42}])
        self.assertEqual(summary["total_messages"], 6)
        self.assertEqual(summary["vulkan_buffer_refs"], [11])
        self.assertEqual(summary["vulkan_iosurface_texture_refs"], [210])
        self.assertEqual(summary["vulkan_submit_completed_count"], 1)
        self.assertEqual(summary["vulkan_get_bytes_count"], 1)
        self.assertEqual(len(summary["deletes"]), 1)


if __name__ == "__main__":
    unittest.main()
