"""Run the real remap implementation against Linux mappings, without Apple code."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASE = Path('/mnt/DATA/xsim-linux-cache/kernel-sigterm-dirty-control-20261110-r1/source/darlingserver')


def fixture_source(baseline=False):
    source = (BASE / 'duct-tape/src/memory.c').read_text()
    helpers = source[source.index('static dtape_map_shared_descriptor_t*'):source.index('// TODO: we should have')]
    helpers = source[source.index('static int dtape_map_shared_entry_compare'):source.index('vm_map_t dtape_vm_map_create')] + helpers
    if baseline:
        remap = source[source.index('static kern_return_t mach_vm_remap_external_shared('):source.index('// Code copied from xnu/osfmk/vm/vm_user.c', source.index('static kern_return_t mach_vm_remap_external_shared('))]
    else:
        remap = '#include "native/vm_remap.h"\n' + source[source.index('kern_return_t mach_vm_remap_external(vm_map_t'):source.index('// Code copied from xnu/osfmk/vm/vm_user.c', source.index('kern_return_t mach_vm_remap_external(vm_map_t'))]
    if not baseline:
        remap = remap.replace(' vm_map_t first =', ' if (!target_map || !src_map || !address || !cur_protection || !max_protection) return KERN_INVALID_ARGUMENT;\n vm_map_t first =')
    return (ROOT / 'tests/vm_remap_fixture.c').read_text().replace('/* HELPERS */', helpers).replace('/* REMAP */', remap)


class VmRemapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.exe = Path(cls.tmp.name) / 'remap'
        src = cls.exe.with_suffix('.c')
        (src.parent / 'remap-tree.h').write_bytes((BASE / 'duct-tape/xnu/libkern/libkern/tree.h').read_bytes())
        src.write_text(fixture_source(bool(os.environ.get('XSIM_REMAP_BASELINE'))))
        result = subprocess.run(['clang-18', '-std=gnu11', '-g', '-Wall', '-Wextra', '-Werror',
            '-Wno-unused-function', '-Wno-unused-parameter', '-Wno-unused-variable',
            '-I', str(ROOT), str(src), '-o', str(cls.exe)], capture_output=True, text=True)
        if result.returncode:
            raise AssertionError(result.stderr)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_case(self, name):
        result = subprocess.run([str(self.exe), name], capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        print(result.stdout, end='')

    def test_attributegraph_growth(self):
        self.run_case('growth')

    def test_anywhere_copy_protections_inheritance(self):
        self.run_case('modes')

    def test_errors_and_partial_overwrite_tracking(self):
        self.run_case('errors')

    def test_smaps_and_errno_contract(self):
        code = r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cerrno>
#include "native/remap_linux.hpp"
int main() {
 int maximum=-1,inheritance=-1;
 std::istringstream maps("1000-3000 rw-s 0000 00:00 0\nVmFlags: rd wr dc mr mw me sh\n");
 assert(xsim_remap_smaps(maps,0x2000,maximum,inheritance));
 assert(maximum==7&&inheritance==2);
 std::istringstream readonly("1000-3000 r--s 0000 00:00 0\nVmFlags: rd mr me sh\n");
 assert(xsim_remap_smaps(readonly,0x1000,maximum,inheritance));
 assert(maximum==5&&inheritance==0);
 std::istringstream io("1000-3000 rw-p 0000 00:00 0\nVmFlags: rd wr mr mw io\n");
 assert(!xsim_remap_smaps(io,0x1000,maximum,inheritance));
 assert(xsim_remap_errno(EEXIST)==3&&xsim_remap_errno(ENOMEM)==3);
 assert(xsim_remap_errno(EACCES)==2&&xsim_remap_errno(EINVAL)==4);
 assert(xsim_remap_errno(ENOSYS)==46&&xsim_remap_errno(EIO)==5);
}'''
        src = Path(self.tmp.name) / 'smaps.cpp'
        src.write_text(code)
        exe = src.with_suffix('')
        result = subprocess.run(['clang++-18', '-std=c++17', '-Wall', '-Wextra', '-Werror',
            '-I', str(ROOT), str(src), '-o', str(exe)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        subprocess.run([str(exe)], check=True)

    def test_client_binding_changes_only_checked_call_and_keeps_prior_symbols(self):
        from tools.build_vm_remap import bind_client, PARENT
        from xsim.macho import MachO
        original = MachO.open(PARENT / 'libsystem_kernel.dylib')
        output = Path(self.tmp.name) / 'client.dylib'
        receipt = bind_client(PARENT / 'libsystem_kernel.dylib', output)
        candidate = MachO.open(output)
        self.assertEqual(original.symbols, candidate.symbols)
        self.assertTrue(receipt['unchanged_other_code'])
        site, slot = receipt['call_site'], receipt['binding_slot']
        at = candidate.file_offset(site)
        self.assertEqual(candidate.data[at:at+2], b'\xff\x15')
        import struct
        self.assertEqual(site + 6 + struct.unpack_from('<i', candidate.data, at+2)[0], slot)

    def test_patch_replays_on_exact_shutdown_source(self):
        import shutil
        patch = ROOT / 'native/patches/darlingserver-remap-fixed-overwrite.patch'
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)
            for name in ('duct-tape/src/memory.c', 'duct-tape/include/darlingserver/duct-tape/hooks.h', 'src/server.cpp'):
                destination = source / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(BASE / name, destination)
            result = subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(source), '-i', str(patch)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            memory = (source / 'duct-tape/src/memory.c').read_text()
            self.assertNotIn('static kern_return_t mach_vm_remap_external_shared(', memory)
            self.assertIn('#include "vm_remap.h"', memory)
            start = memory.index('kern_return_t mach_vm_remap_external(vm_map_t')
            end = memory.index('// Code copied from xnu/osfmk/vm/vm_user.c', start)
            actual = memory[start:end]
            synthetic = fixture_source()[fixture_source().index('kern_return_t mach_vm_remap_external(vm_map_t'):]
            self.assertTrue(synthetic.startswith(actual))


if __name__ == '__main__':
    unittest.main()
