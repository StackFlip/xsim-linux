import json
import re
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class LsdLoadValidityTest(unittest.TestCase):
    def test_cdhash_matches_independently_authenticated_codedirectory_digest(self):
        # Frozen v2 CMS-authenticated CodeDirectory SHA-256, independently
        # recomputed over its declared 486-byte extent. XNU ubc_subr.c:4062-4070
        # truncates that digest to CS_CDHASH_LEN. Do not use lsdCdhash as oracle.
        digest = bytes.fromhex(
            "ba38a52bfadf1363ae1988110ca9a71adae345f3137364bba634ae1e93dbfe44")
        proof = json.loads((ROOT / ".cache/large/native-lsd-container-20261025-r1/records/lsd-codedirectory.json").read_text())
        self.assertEqual(proof["codedirectory"]["sha256"], digest.hex())
        expected = digest[:20]
        source = r'''
#include "lsd_load_validity.hpp"
#include <cstdio>
int main() {
    std::vector<unsigned char> bytes;
    if (Xsim::cdhashBytes(true,20,bytes)) return 1;
    for (unsigned char byte: bytes) std::printf("%02x",byte);
    std::puts("");
}
'''
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory)
            (path / "control.cpp").write_text(source)
            subprocess.run(["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                            "-pthread", "-I", str(ROOT / "native"),
                            str(path / "control.cpp"), "-o", str(path / "control")], check=True)
            result = subprocess.run([str(path / "control")], check=True, capture_output=True, text=True, timeout=10)
            self.assertEqual(bytes.fromhex(result.stdout.strip()), expected)
        probe = (ROOT / "native/csops_identity_probe.c").read_text()
        array = re.search(r"scoped_cdhash\[20\]\s*=\s*\{([^}]+)\}", probe).group(1)
        self.assertEqual(bytes(int(value,16) for value in array.split(",") if value.strip()), expected)

    def test_public_protection_paths_invalidate_before_the_real_transition(self):
        source = r'''
#define _GNU_SOURCE
#define XSIM_VM_DEALLOCATE_MIG_DELTA 1
#include "anonymous_vm.c"
#include <assert.h>
#include <errno.h>
#include <sys/mman.h>
#include <unistd.h>
uint32_t mach_task_self_=1;
static unsigned notifications, syscalls;
static int refuse;
long __linux_syscall(long n,long a,long b,long c,long d,long e,long f) {
    long result=syscall(n,a,b,c,d,e,f); return result<0 ? -errno : result;
}
long xsim_signing_prepare_write(uint64_t address,uint64_t size) {
    assert(address && size==4096); ++notifications; return refuse ? -45 : 0;
}
long xsim_original_sys_mprotect(void* address,size_t size,int protection) {
    if(protection&PROT_WRITE) assert(notifications==syscalls+1);
    ++syscalls; return mprotect(address,size,protection);
}
int xsim_original_mach_vm_protect(uint32_t task,uint64_t address,uint64_t size,int maximum,int protection) {
    assert(task==1 && !maximum); return xsim_original_sys_mprotect((void*)(uintptr_t)address,size,protection);
}
int main(void) {
    void* memory=mmap(0,4096,PROT_READ,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    assert(memory!=MAP_FAILED);
    assert(!xsim_sys_mprotect(memory,4096,PROT_READ|PROT_WRITE));
    *(volatile char*)memory=17;
    assert(notifications==1 && syscalls==1);
    assert(!mprotect(memory,4096,PROT_READ));
    refuse=1;
    assert(xsim_sys_mprotect(memory,4096,PROT_READ|PROT_WRITE)==-45);
    assert(notifications==2 && syscalls==1);
    refuse=0; notifications=1;
    assert(!xsim_mach_vm_protect(1,(uintptr_t)memory,4096,0,PROT_READ|PROT_WRITE));
    *(volatile char*)memory=23;
    assert(notifications==2 && syscalls==2);
    assert(!mprotect(memory,4096,PROT_READ));
    refuse=1;
    assert(xsim_mach_vm_protect(1,(uintptr_t)memory,4096,0,PROT_READ|PROT_WRITE)==46);
    assert(notifications==3 && syscalls==2);
    assert(!munmap(memory,4096));
}
'''
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory)
            (path / "control.c").write_text(source)
            subprocess.run(["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                            "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections",
                            "-I", str(ROOT / "native"), str(path / "control.c"),
                            "-o", str(path / "control")], check=True)
            subprocess.run([str(path / "control")], check=True, timeout=10)

    def test_signed_write_retirement_and_identity_contract(self):
        source = r'''
#include "lsd_load_validity.hpp"
#include <cassert>
#include <sys/mman.h>
int main() {
    using namespace Xsim;
    auto* memory=static_cast<unsigned char*>(mmap(nullptr,8192,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0));
    assert(memory!=MAP_FAILED);
    uint64_t p=reinterpret_cast<uintptr_t>(memory);
    memory[0]=17; memory[4096]=23;
    assert(!mprotect(memory,4096,PROT_READ|PROT_EXEC));
    SignedMainValidity state;
    assert(!state.valid());
    state.commit({{p,p+8192}});
    assert(state.valid());
    assert(!state.prepareWritable(getpid(),p+4096,4096));
    assert(state.valid()); // Ordinary already-writable data is unchanged.
    assert(!state.invalidate(p+8192,1));
    assert(state.valid());
    assert(state.prepareWritable(getpid(),p,4096));
    assert(!state.valid()); // Retired before the Linux writable transition.
    assert(!mprotect(memory,4096,PROT_READ|PROT_WRITE));
    memory[0]=42; memory[0]=17;
    assert(!mprotect(memory,4096,PROT_READ|PROT_EXEC));
    assert(!state.valid()); // Restored bytes cannot restore VALID.
    state.commit({{p,p+8192}});
    assert(state.invalidate(p+4096,1)); // Server writes retire signed data too.
    assert(!state.valid());
    state.commit({{p,p+8192}});
    assert(state.prepareWritable(getpid(),UINT64_MAX-1,8192));
    assert(!state.valid());
    state.commit({{p,p+8192}}); state.reset(); assert(!state.valid());
    std::vector<unsigned char> bytes;
    assert(identityBytes(false,"com.apple.lsd",7,bytes)==34 && bytes.empty());
    assert(identityBytes(false,"com.apple.lsd",1032,bytes)==22 && bytes.empty());
    assert(identityBytes(true,nullptr,1032,bytes)==2 && bytes.empty());
    assert(identityBytes(true,"com.apple.lsd",8,bytes)==34 && bytes.size()==8);
    assert(bytes==std::vector<unsigned char>({0,0,0,0,0,0,0,22}));
    assert(identityBytes(true,"com.apple.lsd",21,bytes)==34 && bytes.size()==8);
    assert(identityBytes(true,"com.apple.lsd",22,bytes)==0 && bytes.size()==22);
    assert(!memcmp(bytes.data()+8,"com.apple.lsd",14));
    // Scoped TEAMID: the verified CodeDirectory has teamOffset 0, so XNU
    // kern_proc.c:3966-3969 answers ENOENT rather than an invented team id.
    assert(identityBytes(true,lsdTeamId,1032,bytes)==2 && bytes.empty());
    assert(identityBytes(true,lsdIdentifier,1032,bytes)==0 && bytes.size()==22);
    assert(!memcmp(bytes.data()+8,lsdIdentifier,sizeof(lsdIdentifier)));
    // Scoped CDHASH: exactly 20 pinned bytes of the verified CodeDirectory;
    // any other size is XNU kern_proc.c:3712-3715 EINVAL, and an unscoped
    // target keeps the truthful unsupported answer.
    assert(cdhashBytes(true,20,bytes)==0 && bytes.size()==20);
    assert(!memcmp(bytes.data(),lsdCdhash,sizeof(lsdCdhash)));
    assert(cdhashBytes(true,8,bytes)==22 && bytes.empty());
    assert(cdhashBytes(true,1032,bytes)==22 && bytes.empty());
    assert(cdhashBytes(false,20,bytes)==45 && bytes.empty());
    assert(!munmap(memory,8192));
}
'''
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory)
            (path / "control.cpp").write_text(source)
            subprocess.run(["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                            "-pthread", "-I", str(ROOT / "native"),
                            str(path / "control.cpp"), "-o", str(path / "control")], check=True)
            subprocess.run([str(path / "control")], check=True, timeout=10)


if __name__ == "__main__":
    unittest.main()
