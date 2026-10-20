"""Exercise actual pidfd/mm/file matching. Task/audit inputs here are synthetic."""
import ctypes
import errno
import hashlib
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WRAPPER = r'''
#include "startup_binding.hpp"
#include <sys/socket.h>
#include <sys/wait.h>
struct TestBinding { Xsim::LoaderPin pin; Xsim::StartupBinding slot; Xsim::ExecWitness independent; uint64_t transaction=0; };
extern "C" {
void *make_binding(const char *path, const char *hash, int *error) {
    auto p = new TestBinding;
    *error = p->pin.initialize(path, hash);
    if (*error) { delete p; return nullptr; }
    return p;
}
void destroy_binding(void *p) { delete static_cast<TestBinding*>(p); }
int open_binding(void *p, int pid, uint64_t epoch) {
    auto &b = *static_cast<TestBinding*>(p);
    int error = b.slot.open(pid, {42, epoch, 123, 17, 19}, b.pin);
    if (!error && !b.transaction) {
        uintptr_t address=0;
        if ((error=b.independent.initialize(pid)) || (error=b.independent.executableAddress(address)) ||
            (error=b.independent.prepare(address,b.transaction))) return error;
    }
    return error;
}
int consume_binding(void *p, int fd, uint64_t epoch, uint64_t offset, uint64_t size, uintptr_t address) {
    auto &b = *static_cast<TestBinding*>(p);
    return b.slot.consume(fd, {42, epoch, 123, 17, 19}, b.pin, offset, size, address);
}
int consume_during_transition(void *p, int fd, uintptr_t address, int socket, int pid, int action) {
    auto &b = *static_cast<TestBinding*>(p);
    int callbackError = 0;
    int result = b.slot.consume(fd, {42, 1, 123, 17, 19}, b.pin, 0, 4096, address,
        [&](int, pid_t, uint64_t, uint64_t, uintptr_t) {
            char command = action ? 'q' : 'x';
            if (::send(socket, &command, 1, 0) != 1) { callbackError = EIO; return; }
            uintptr_t next = 0;
            if (!action) {
                struct pollfd ready{socket, POLLIN, 0};
                if (::poll(&ready, 1, 5000) != 1 || ::recv(socket, &next, sizeof(next), 0) != sizeof(next))
                    callbackError = EIO;
            } else {
                int status;
                if (::waitpid(pid, &status, 0) != pid) callbackError = EIO;
            }
        });
    return callbackError ? callbackError : result;
}
int validate_binding(void *p) {
    auto &b=*static_cast<TestBinding*>(p);
    return b.slot.validateCurrent({42,1,123,17,19},b.pin);
}
int independent_mm_state(void *p) {
    auto &b=*static_cast<TestBinding*>(p);
    return static_cast<int>(b.independent.observe(b.transaction).state);
}
void retire_binding(void *p) { static_cast<TestBinding*>(p)->slot.reset(); }
int is_bound(void *p) { return static_cast<TestBinding*>(p)->slot.bound(); }
}
'''

class StartupBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which('cc') or not shutil.which('c++'):
            raise unittest.SkipTest('C/C++ compilers required')
        cls.temporary = tempfile.TemporaryDirectory()
        cls.directory = Path(cls.temporary.name)
        cls.fixture = cls.directory / 'fixture'
        subprocess.run(['cc', '-static', '-O2', '-Wall', '-Wextra', '-Werror',
                        str(ROOT / 'tests/fixtures/startup_binding.c'), '-o', str(cls.fixture)], check=True)
        wrapper = cls.directory / 'wrapper.cpp'
        wrapper.write_text(WRAPPER)
        output = cls.directory / 'binding.so'
        subprocess.run(['c++', '-std=c++17', '-O2', '-Wall', '-Wextra', '-Werror', '-shared', '-fPIC',
                        '-I', str(ROOT / 'native'), str(wrapper), '-o', str(output)], check=True)
        cls.library = ctypes.CDLL(str(output))
        cls.library.make_binding.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int)]
        cls.library.make_binding.restype = ctypes.c_void_p
        cls.library.destroy_binding.argtypes = [ctypes.c_void_p]
        cls.library.open_binding.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint64]
        cls.library.consume_binding.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint64,
                                               ctypes.c_uint64, ctypes.c_uint64, ctypes.c_size_t]
        cls.library.consume_during_transition.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t,
                                                         ctypes.c_int, ctypes.c_int, ctypes.c_int]
        cls.library.validate_binding.argtypes=[ctypes.c_void_p]
        cls.library.independent_mm_state.argtypes=[ctypes.c_void_p]
        cls.library.retire_binding.argtypes=[ctypes.c_void_p]
        cls.library.is_bound.argtypes = [ctypes.c_void_p]
        cls.hash = hashlib.sha256(cls.fixture.read_bytes()).hexdigest().encode()

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def exercise(self, mode):
        initial_fds = len(os.listdir('/proc/self/fd'))
        data = struct.pack('<8I', 0xfeedfacf, 0x1000007, 3, 2, 1, 8, 0, 0) + struct.pack('<2I', 0x1b, 8)
        image = self.directory / 'image'
        other = self.directory / 'other'
        image.write_bytes(data.ljust(4096, b'\0'))
        other.write_bytes(image.read_bytes())
        parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        parent.settimeout(5)
        process = subprocess.Popen([str(self.fixture), str(child.fileno()), str(image),
                                    '0' if mode == 'nonexec' else '1'], pass_fds=(child.fileno(),))
        child.close()
        binding = None
        try:
            address, = struct.unpack('P', parent.recv(8))
            error = ctypes.c_int()
            binding = self.library.make_binding(os.fsencode(self.fixture), self.hash, ctypes.byref(error))
            self.assertEqual(error.value, 0)
            self.assertTrue(binding)
            self.assertEqual(self.library.open_binding(binding, process.pid, 1), 0)
            if mode == 'reexec':
                parent.send(b'x')
                parent.recv(8)
            if mode == 'dead':
                parent.send(b'q')
                self.assertEqual(process.wait(timeout=5), 0)
            fd = -1 if mode == 'missing' else os.open(other if mode == 'wrong' else image, os.O_RDONLY)
            offset = 1 if mode == 'offset' else 0
            epoch = 2 if mode == 'epoch' else 1
            if mode in ['during_reexec', 'during_dead']:
                result = self.library.consume_during_transition(binding, fd, address, parent.fileno(),
                    process.pid, int(mode=='during_dead'))
            else:
                result = self.library.consume_binding(binding, fd, epoch, offset, 4096, address)
            expected = {'valid': 0, 'wrong': errno.ESTALE, 'nonexec': errno.ESTALE,
                        'missing': errno.EINVAL, 'epoch': errno.ESTALE,
                        'reexec': errno.ESTALE, 'offset': errno.ENOEXEC, 'dead': errno.ESRCH,
                        'during_reexec': errno.ESTALE, 'during_dead': errno.ESRCH}[mode]
            self.assertEqual(result, expected)
            self.assertEqual(self.library.is_bound(binding), int(mode == 'valid'))
            if mode=='valid': self.assertEqual(self.library.validate_binding(binding),0)
            self.assertEqual(self.library.open_binding(binding, process.pid, 1), errno.EALREADY)
            self.assertEqual(self.library.is_bound(binding), int(mode == 'valid'))
            duplicate = os.open(image, os.O_RDONLY)
            self.assertEqual(self.library.consume_binding(binding, duplicate, 1, 0, 4096, address), errno.EALREADY)
            with self.assertRaises(OSError):
                os.fstat(duplicate)
            if fd >= 0 and mode != 'valid':
                with self.assertRaises(OSError):
                    os.fstat(fd)
        finally:
            if binding:
                self.library.destroy_binding(binding)
            if process.poll() is None:
                parent.send(b'q')
            process.wait(timeout=5)
            parent.close()
        self.assertEqual(len(os.listdir('/proc/self/fd')), initial_fds)

    def test_matching_descriptor(self): self.exercise('valid')
    def test_same_bytes_different_object(self): self.exercise('wrong')
    def test_nonexecutable_mapping(self): self.exercise('nonexec')
    def test_missing_descriptor_consumes(self): self.exercise('missing')
    def test_wrong_exec_epoch_consumes(self): self.exercise('epoch')
    def test_same_loader_raw_reexec_is_stale(self): self.exercise('reexec')
    def test_exec_during_inspection_invalidates(self): self.exercise('during_reexec')
    def test_death_during_inspection_invalidates(self): self.exercise('during_dead')
    def test_wrong_slice(self): self.exercise('offset')
    def test_dead_lifetime(self): self.exercise('dead')

    def test_wrong_pin_is_refused(self):
        error = ctypes.c_int()
        result = self.library.make_binding(os.fsencode(self.fixture), b'0' * 64, ctypes.byref(error))
        self.assertFalse(result)
        self.assertEqual(error.value, errno.ESTALE)

    def test_raw_same_loader_with_old_mm_retainer_never_reuses_bound_record(self):
        initial=len(os.listdir('/proc/self/fd'))
        image=self.directory/'retainer-image'
        image.write_bytes((struct.pack('<8I',0xfeedfacf,0x1000007,3,2,1,8,0,0)+struct.pack('<2I',0x1b,8)).ljust(4096,b'\0'))
        parent,child=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        parent.settimeout(5)
        process=subprocess.Popen([str(self.fixture),str(child.fileno()),str(image),'1'],pass_fds=(child.fileno(),))
        child.close();binding=None
        try:
            address,=struct.unpack('P',parent.recv(8))
            error=ctypes.c_int()
            binding=self.library.make_binding(os.fsencode(self.fixture),self.hash,ctypes.byref(error))
            self.assertEqual(error.value,0)
            self.assertEqual(self.library.open_binding(binding,process.pid,1),0)
            self.assertEqual(self.library.consume_binding(binding,os.open(image,os.O_RDONLY),1,0,4096,address),0)
            self.assertEqual(self.library.validate_binding(binding),0)
            parent.send(b'r')
            unmapped,=struct.unpack('P',parent.recv(8))
            self.assertEqual(unmapped,0)
            self.assertEqual(self.library.independent_mm_state(binding),1) # old mm really survives
            self.assertEqual(self.library.validate_binding(binding),errno.ESTALE) # ACTUAL target has no main yet
            self.library.retire_binding(binding) # production authenticated main Checkin retirement seam
            parent.send(b'c')
            next_header,=struct.unpack('P',parent.recv(8))
            self.assertGreater(next_header,0)
            self.assertEqual(self.library.validate_binding(binding),errno.ESTALE)
            self.assertEqual(self.library.consume_binding(binding,os.open(image,os.O_RDONLY),1,0,4096,next_header),errno.EALREADY)
        finally:
            if binding:self.library.destroy_binding(binding)
            if process.poll() is None:parent.send(b'q')
            process.wait(timeout=5);parent.close()
        self.assertEqual(len(os.listdir('/proc/self/fd')),initial)
