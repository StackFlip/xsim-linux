"""Host-only real mapping/witness controls. Task/audit values are synthetic.

The extracted diagnostic runs unchanged from the patch with a minimal logger.
No container, Apple image, runtime approval or identity operation is exercised.
"""
import ctypes
import errno
import hashlib
import os
from pathlib import Path
import socket
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / 'native/patches/darlingserver-lsd-current-binding-diagnostic.patch'


def diagnostic_body():
    additions = '\n'.join(line[1:] for line in PATCH.read_text().splitlines()
                          if line.startswith('+') and not line.startswith('+++'))
    return additions[additions.rindex('#ifdef XSIM_DIAGNOSTIC_EXPECTED_MAIN_HPP'):]


class LsdDiagnosticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.directory = Path(cls.temp.name)
        source = cls.directory / 'diagnostic.cpp'
        source.write_text(r'''
#include "main_image_join.hpp"
#include "startup_binding.hpp"
#include <atomic>
#include <cstdlib>
#include <sstream>
#include <sys/mman.h>
#include <iostream>
char expectedHash[65];
namespace Xsim {
inline const ApprovedMainVerdict diagnosticExpectedMain{expectedHash,expectedHash,
    expectedHash,expectedHash,expectedHash,8192,0,8192};
inline const ApprovedMainVerdict approvedStartupMain{"wrong", "wrong", "", "", "",8192,0,8192};
}
struct Logger {
    std::ostringstream records;
    const char* endLog = "\n";
    std::ostringstream& info() { return records; }
} processLog;
struct Owner {
    int _nspid = getpid();
    Xsim::StartupIdentity _startupIdentityLocked() { return {42,1,123,17,19}; }
    bool observe(int actualFD, pid_t actualPID, uint64_t actualOffset,
                 uint64_t actualSize, uintptr_t actualHeader) {
        auto joined = Xsim::inspectMainImage(actualFD, actualPID, actualOffset,
            actualSize, actualHeader, Xsim::approvedStartupMain);
        auto original = joined;
        errno = E2BIG;
''' + diagnostic_body() + r'''
        return errno == E2BIG && joined.error == original.error &&
            joined.segments == original.segments && joined.fileBytes == original.fileBytes &&
            joined.verdictMatched == original.verdictMatched && joined.error == ENOTSUP;
    }
};
int main(int argc, char** argv) {
    if (argc != 4 || std::strlen(argv[2]) != 64) return 2;
    std::memcpy(expectedHash,argv[2],65);
    int fd = ::open(argv[1],O_RDONLY);
    if (fd < 0) return 3;
    void* address = mmap(nullptr,8192,PROT_READ|PROT_EXEC,MAP_PRIVATE,fd,0);
    if (address == MAP_FAILED || mprotect(static_cast<char*>(address)+4096,4096,PROT_READ|PROT_WRITE)) return 4;
    Owner owner;
    bool preserved = true;
    for (int i=0; i<std::atoi(argv[3]); ++i)
        preserved &= owner.observe(fd,getpid(),0,8192,reinterpret_cast<uintptr_t>(address));
    std::cout << processLog.records.str() << "production_and_errno_preserved=" << preserved << "\n";
    munmap(address,8192); close(fd);
    return preserved ? 0 : 5;
}
''')
        cls.executable = cls.directory / 'diagnostic'
        subprocess.run(['c++', '-std=c++17', '-Wall', '-Wextra', '-Werror',
                        '-DXSIM_DIAGNOSTIC_EXPECTED_MAIN_HPP', '-I', str(ROOT / 'native'),
                        str(source), '-o', str(cls.executable)], check=True)
        cls.disabled = cls.directory / 'compiled-off'
        subprocess.run(['c++', '-std=c++17', '-Wall', '-Wextra', '-Werror',
                        '-I', str(ROOT / 'native'), str(source), '-o', str(cls.disabled)], check=True)
        def segment(name, address, offset, protection):
            return struct.pack('<II16sQQQQIIII', 0x19,72,name,address,4096,offset,4096,7,protection,0,0)
        data = struct.pack('<8I',0xfeedfacf,0x1000007,3,2,2,144,0,0)
        data += segment(b'__TEXT',0x100000000,0,5) + segment(b'__DATA',0x100001000,4096,3)
        data = data.ljust(8192,b'7')
        cls.image = cls.directory / 'image'
        cls.image.write_bytes(data)
        cls.digest = hashlib.sha256(data).hexdigest()

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def run_observer(self, enabled=None, wrong=False, compiled_off=False):
        env = dict(os.environ)
        env.pop('XSIM_LSD_CURRENT_BINDING_DIAGNOSTIC',None)
        if enabled is not None:
            env['XSIM_LSD_CURRENT_BINDING_DIAGNOSTIC'] = enabled
        result = subprocess.run([str(self.disabled if compiled_off else self.executable),
                                 str(self.image),'0'*64 if wrong else self.digest,'12'],
                                env=env,text=True,capture_output=True,check=True)
        self.assertIn('production_and_errno_preserved=1',result.stdout)
        return [line for line in result.stdout.splitlines() if line.startswith('XSIM_LSD_')]

    def test_runtime_default_off(self):
        self.assertEqual(self.run_observer(),[])

    def test_compile_default_off(self):
        self.assertEqual(self.run_observer('1',compiled_off=True),[])

    def test_runtime_exact_opt_in(self):
        self.assertEqual(self.run_observer('true'),[])

    def test_actual_mapping_comparison_and_global_bound(self):
        records = self.run_observer('1')
        self.assertEqual(len(records),8)
        for index,line in enumerate(records,1):
            for field in [f'record={index} ', 'comparison_error=0 ', 'segments=2 ',
                          'file_bytes=8192 ', 'verdict_match=1 ', 'production_join_error=95 ',
                          'process=42 task=123 epoch=1 audit_pid=17 audit_version=19 ',
                          'preguest=1 final_receipt_pending=1 runtime_status_authority=0']:
                self.assertIn(field,line)

    def test_wrong_expected_image_does_not_change_production(self):
        records = self.run_observer('1',wrong=True)
        self.assertEqual(len(records),8)
        self.assertTrue(all('comparison_error=95 ' in line and 'verdict_match=0 ' in line for line in records))


class LsdCurrentReceiptControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.directory = Path(cls.temp.name)
        cls.fixture = cls.directory / 'fixture'
        subprocess.run(['cc','-static','-O2',str(ROOT/'tests/fixtures/startup_binding.c'),
                        '-o',str(cls.fixture)],check=True)
        source = cls.directory / 'receipt.cpp'
        source.write_text(r'''
#include "startup_binding.hpp"
struct Binding { Xsim::LoaderPin loader; Xsim::StartupBinding receipt; };
extern "C" {
void* make(const char* path,const char* hash,int pid,int* error) {
    auto* b = new Binding;
    *error = b->loader.initialize(path,hash);
    if (!*error) *error = b->receipt.open(pid,{42,1,123,17,19},b->loader);
    if (*error) { delete b; return nullptr; }
    return b;
}
int consume(void* ptr,int fd,uintptr_t address,int control) {
    auto& b = *static_cast<Binding*>(ptr);
    Xsim::StartupIdentity identity{42,1,123,17,19};
    if (control==1) ++identity.epoch;
    if (control==2) ++identity.auditVersion;
    return b.receipt.consume(fd,identity,b.loader,0,4096,address);
}
int current(void* ptr,int control) {
    auto& b = *static_cast<Binding*>(ptr);
    Xsim::StartupIdentity identity{42,1,123,17,19};
    if (control==1) ++identity.epoch;
    if (control==2) ++identity.auditVersion;
    if (control==3) ++identity.task;
    return b.receipt.validateCurrent(identity,b.loader);
}
void destroy(void* ptr) { delete static_cast<Binding*>(ptr); }
}
''')
        target = cls.directory / 'receipt.so'
        subprocess.run(['c++','-std=c++17','-shared','-fPIC','-Wall','-Wextra','-Werror',
                        '-I',str(ROOT/'native'),str(source),'-o',str(target)],check=True)
        cls.lib = ctypes.CDLL(str(target))
        cls.lib.make.argtypes = [ctypes.c_char_p,ctypes.c_char_p,ctypes.c_int,ctypes.POINTER(ctypes.c_int)]
        cls.lib.make.restype = ctypes.c_void_p
        cls.lib.consume.argtypes = [ctypes.c_void_p,ctypes.c_int,ctypes.c_size_t,ctypes.c_int]
        cls.lib.current.argtypes = [ctypes.c_void_p,ctypes.c_int]
        cls.lib.destroy.argtypes = [ctypes.c_void_p]

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def exercise(self, control=0, wrong_image=False):
        data = struct.pack('<8I',0xfeedfacf,0x1000007,3,2,1,8,0,0)+struct.pack('<2I',0x1b,8)
        image = self.directory / 'main'
        image.write_bytes(data.ljust(4096,b'\0'))
        other = self.directory / 'wrong'
        other.write_bytes(image.read_bytes())
        parent,child = socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        parent.settimeout(5)
        process = subprocess.Popen([str(self.fixture),str(child.fileno()),str(image),'1'],pass_fds=(child.fileno(),))
        child.close()
        binding = None
        try:
            address, = struct.unpack('P',parent.recv(8))
            error = ctypes.c_int()
            binding = self.lib.make(os.fsencode(self.fixture),hashlib.sha256(self.fixture.read_bytes()).hexdigest().encode(),process.pid,ctypes.byref(error))
            self.assertEqual(error.value,0)
            result = self.lib.consume(binding,os.open(other if wrong_image else image,os.O_RDONLY),address,control)
            self.assertEqual(result,errno.ESTALE if control or wrong_image else 0)
            if not control and not wrong_image:
                self.assertEqual(self.lib.current(binding,0),0)
                for stale in [1,2,3]:
                    self.assertEqual(self.lib.current(binding,stale),errno.ESTALE)
                self.assertEqual(self.lib.current(binding,0),0)
        finally:
            if binding:
                self.lib.destroy(binding)
            if process.poll() is None:
                parent.send(b'q')
            process.wait(timeout=5)
            parent.close()

    def test_real_current_witness_and_stale_epoch_audit_task(self):
        self.exercise()

    def test_stale_epoch_consumption(self):
        self.exercise(control=1)

    def test_stale_audit_consumption(self):
        self.exercise(control=2)

    def test_same_bytes_wrong_image_inode(self):
        self.exercise(wrong_image=True)
