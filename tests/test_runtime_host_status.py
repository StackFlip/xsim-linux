"""Offline rule-10 gate for the no-stop runtime-host status reader.

A synthetic host program maps a file named XsimRuntimeHostInitSim.dylib at
offset 0 with a zero-fill style anonymous page at +0x3000 holding the three
status ints, takes SIGRTMIN+1 and a breakpoint trap, is read by the exact
reader script used against original backboardd, keeps running unstopped,
then faults at a null address. No Apple code is involved.
"""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.runtime_host_status import READER, interpret, status_offsets  # noqa: E402

FIXTURE = r'''
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <unistd.h>
static volatile sig_atomic_t handled;
static void handler(int signal) { handled++; }
int main(int argc, char **argv) {
    prctl(PR_SET_PTRACER, PR_SET_PTRACER_ANY);
    int fd = open(argv[1], O_RDONLY);
    char *base = mmap(0, 0x4000, PROT_READ, MAP_PRIVATE, fd, 0);
    if (base == MAP_FAILED) return 2;
    int *data = mmap(base + 0x3000, 0x1000, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0);
    if ((char *)data != base + 0x3000) return 3;
    data[0] = 1; data[1] = 0; data[2] = 1;
    signal(SIGRTMIN + 1, handler); signal(SIGTRAP, handler);
    raise(SIGRTMIN + 1);
    __asm__ volatile("int3");
    printf("READY %d\n", (int)handled); fflush(stdout);
    char line[8];
    if (!fgets(line, sizeof line, stdin)) return 4;
    printf("CONTINUED handled=%d ready=%d result=%d attempted=%d\n", (int)handled, data[0], data[1], data[2]); fflush(stdout);
    *(volatile int *)0 = 1;
    return 0;
}
'''


@unittest.skipUnless(shutil.which("cc"), "needs a host C compiler")
class RuntimeHostStatusReaderGate(unittest.TestCase):
    def test_offsets_match_frozen_runtime_host_dylib_layout(self):
        dylib = Path("/mnt/DATA/xsim-linux-cache/bootstrap-ui-replay-v44-r2-prefix-bridge/XsimRuntimeHostInitSim.dylib")
        if not dylib.exists():
            self.skipTest("frozen bridge dylib not present")
        self.assertEqual(status_offsets(dylib.read_bytes()), {"_ready": 0x3000, "_last_result": 0x3004, "_attempted": 0x3008})

    def test_reader_reads_status_without_stopping_through_signals_then_fault(self):
        with tempfile.TemporaryDirectory() as work:
            work = Path(work)
            (work / "fixture.c").write_text(FIXTURE)
            subprocess.run(["cc", "-O0", "-o", str(work / "fixture"), str(work / "fixture.c")], check=True)
            image = work / "XsimRuntimeHostInitSim.dylib"
            image.write_bytes(b"\0" * 0x4000)
            process = subprocess.Popen([str(work / "fixture"), str(image)], stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, text=True)
            try:
                self.assertEqual(process.stdout.readline().strip(), "READY 2")
                stat = Path("/proc/%d/stat" % process.pid).read_text()
                starttime = stat[stat.rindex(")") + 2:].split()[19]
                offsets = {"ready": 0x3000, "last_result": 0x3004, "attempted": 0x3008}
                result = subprocess.run([sys.executable, "-c", READER, str(process.pid), starttime,
                                         "/XsimRuntimeHostInitSim.dylib", json.dumps(offsets)],
                                        capture_output=True, text=True, timeout=20)
                report = json.loads(result.stdout)
                self.assertEqual(report["result"], "read")
                self.assertEqual(report["values"], {"ready": 1, "last_result": 0, "attempted": 1})
                self.assertTrue(report["same_identity_after"])
                self.assertNotIn(report["after"]["state"], ("t", "T", "Z"))
                self.assertEqual(interpret(report["values"]), "constructor-ready-mask-7")
                process.stdin.write("go\n"); process.stdin.flush()
                self.assertEqual(process.stdout.readline().strip(), "CONTINUED handled=2 ready=1 result=0 attempted=1")
                self.assertEqual(process.wait(timeout=20), -11)
            finally:
                if process.poll() is None:
                    process.kill(); process.wait()

    def test_reader_refuses_wrong_identity(self):
        result = subprocess.run([sys.executable, "-c", READER, "1", "nonmatching", "/x.dylib", "{}"],
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(json.loads(result.stdout)["result"], "identity-mismatch-or-exited")

    def test_interpretation(self):
        self.assertEqual(interpret({"ready": 0, "attempted": 0, "last_result": 0}), "constructor-not-attempted")
        self.assertEqual(interpret({"ready": 0, "attempted": 1, "last_result": 15}), "constructor-failed-result-15")
        self.assertEqual(interpret({}), "unread")


if __name__ == "__main__":
    unittest.main()
