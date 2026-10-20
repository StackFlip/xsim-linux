"""Exercise the production Linux witness against genuine process transitions."""
import ctypes
import errno
import os
from pathlib import Path
import select
import shutil
import socket
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WRAPPER = r'''
#include "exec_witness.hpp"
extern "C" {
void *create_witness(int pid, int *error) {
    auto *witness = new Xsim::ExecWitness();
    *error = witness->initialize(pid);
    if (*error) { delete witness; return nullptr; }
    return witness;
}
void destroy_witness(void *w) { delete static_cast<Xsim::ExecWitness *>(w); }
int begin_witness(void *w, uintptr_t address, uint64_t *transaction) {
    return static_cast<Xsim::ExecWitness *>(w)->prepare(address, *transaction);
}
int executable_address(void *w, uintptr_t *address) {
    return static_cast<Xsim::ExecWitness *>(w)->executableAddress(*address);
}
int observe_witness(void *w, uint64_t transaction, int *error) {
    auto result = static_cast<Xsim::ExecWitness *>(w)->observe(transaction);
    *error = result.error;
    return static_cast<int>(result.state);
}
bool finish_witness(void *w, uint64_t transaction) {
    return static_cast<Xsim::ExecWitness *>(w)->finish(transaction);
}
}
'''


class ExecWitnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler, cxx = shutil.which("cc"), shutil.which("c++")
        if not compiler or not cxx:
            raise unittest.SkipTest("C and C++ compilers required")
        cls.temporary = tempfile.TemporaryDirectory()
        directory = Path(cls.temporary.name)
        wrapper = directory / "wrapper.cpp"
        wrapper.write_text(WRAPPER)
        output = directory / "witness.so"
        subprocess.run([cxx, "-std=c++17", "-Wall", "-Wextra", "-Werror", "-O2",
                        "-shared", "-fPIC", "-I", str(ROOT / "native"), str(wrapper),
                        "-o", str(output)], check=True)
        cls.fixture = directory / "fixture"
        subprocess.run([compiler, "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
                        str(ROOT / "tests/fixtures/exec_witness.c"), "-o", str(cls.fixture)],
                       check=True)
        cls.library = ctypes.CDLL(str(output))
        cls.library.create_witness.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
        cls.library.create_witness.restype = ctypes.c_void_p
        cls.library.destroy_witness.argtypes = [ctypes.c_void_p]
        cls.library.begin_witness.argtypes = [ctypes.c_void_p, ctypes.c_size_t,
                                             ctypes.POINTER(ctypes.c_uint64)]
        cls.library.executable_address.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t)]
        cls.library.observe_witness.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
                                               ctypes.POINTER(ctypes.c_int)]
        cls.library.finish_witness.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
        cls.library.finish_witness.restype = ctypes.c_bool

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def exercise(self, mode, expected, stale_controls=False):
        baseline = len(os.listdir("/proc/self/fd"))
        parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        parent.settimeout(5)
        listener, writer = os.pipe()
        release_reader, release_writer = os.pipe()
        process = subprocess.Popen([str(self.fixture), mode, str(child.fileno()), str(writer),
                                    str(release_reader), "0"],
                                   pass_fds=(child.fileno(), writer, release_reader),
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        child.close()
        os.close(writer)
        os.close(release_reader)
        witness = None
        try:
            first = parent.recv(256).decode().split()
            self.assertEqual(first[:2], ["before", str(process.pid)])
            address = int(first[2])
            error = ctypes.c_int()
            witness = self.library.create_witness(process.pid, ctypes.byref(error))
            self.assertEqual(error.value, 0)
            self.assertTrue(witness)
            executable = ctypes.c_size_t()
            self.assertEqual(self.library.executable_address(witness, ctypes.byref(executable)), 0)
            self.assertGreater(executable.value, 0)
            token = ctypes.c_uint64(0xAABB)
            self.assertEqual(self.library.begin_witness(witness, 1, ctypes.byref(token)), errno.EIO)
            self.assertEqual(token.value, 0xAABB)
            self.assertEqual(self.library.begin_witness(witness, address, ctypes.byref(token)), 0)
            if stale_controls:
                old = token.value
                self.assertEqual(self.library.begin_witness(witness, address, ctypes.byref(token)), errno.EBUSY)
                self.assertTrue(self.library.finish_witness(witness, old))
                self.assertFalse(self.library.finish_witness(witness, old))
                self.assertEqual(self.library.begin_witness(witness, address, ctypes.byref(token)), 0)
                self.assertGreater(token.value, old)
                self.assertEqual(self.library.observe_witness(witness, old, ctypes.byref(error)), 0)
                self.assertEqual(error.value, errno.ESTALE)
                self.assertFalse(self.library.finish_witness(witness, old))
                self.assertEqual(self.library.observe_witness(witness, token.value, ctypes.byref(error)), 1)
            parent.send(b"g")
            after = parent.recv(256).decode().split()
            if mode == "exit":
                self.assertFalse(after)
                process.wait(timeout=5)
            else:
                self.assertTrue(after)
            self.assertTrue(select.select([listener], [], [], 3)[0])
            self.assertEqual(os.read(listener, 1), b"F" if mode == "failed_exec_byte" else b"")
            observed = self.library.observe_witness(witness, token.value, ctypes.byref(error))
            self.assertEqual((observed, error.value), expected)
            # This proves helper repeatability only. Actual Process callback/
            # checkin ordering and audit-generation behavior need live controls.
            self.assertEqual(self.library.observe_witness(witness, token.value, ctypes.byref(error)), observed)
            self.assertTrue(self.library.finish_witness(witness, token.value))
            self.assertFalse(self.library.finish_witness(witness, token.value))
            if mode in ("exec_shared_mm", "exec_fork_copy"):
                os.write(release_writer, b"r")
            if mode != "exit":
                parent.send(b"d")
            stdout, stderr = process.communicate(timeout=5)
            self.assertEqual(process.returncode, 0, (stdout, stderr))
        finally:
            if witness:
                self.library.destroy_witness(witness)
            if process.poll() is None:
                try:
                    os.write(release_writer, b"r")
                except OSError:
                    pass
                process.kill()
            process.communicate(timeout=5)
            parent.close()
            os.close(listener)
            os.close(release_writer)
        self.assertEqual(len(os.listdir("/proc/self/fd")), baseline)

    def test_real_exec_retires_old_mm(self):
        self.exercise("exec", (2, 0))

    def test_fork_copy_does_not_retain_target_mm(self):
        self.exercise("exec_fork_copy", (2, 0))

    def test_clone_vm_retainer_leaves_exec_unproved(self):
        self.exercise("exec_shared_mm", (1, 0))

    def test_close_without_exec_cannot_replace(self):
        self.exercise("close_only", (1, 0), stale_controls=True)

    def test_unmapping_is_eio_not_retirement(self):
        self.exercise("unmap", (1, errno.EIO))

    def test_prot_none_keeps_old_mm_active(self):
        self.exercise("prot_none", (1, 0))

    def test_failed_exec_eof_leaves_exec_unproved(self):
        self.exercise("failed_exec", (1, 0))

    def test_failed_exec_byte_leaves_exec_unproved(self):
        self.exercise("failed_exec_byte", (1, 0))

    def test_dead_pidfd_rejects_zero_old_mm(self):
        self.exercise("exit", (3, errno.ESRCH))
