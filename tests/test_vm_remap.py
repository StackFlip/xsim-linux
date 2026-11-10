"""Run the real remap implementation against Linux mappings, without Apple code."""
import os
import copy
import json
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

    def test_builder_applies_all_four_patches_to_shared_sources(self):
        from tools import build_vm_remap as builder
        from unittest.mock import patch
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'darlingserver'
            names = set(builder.PATCHED_FILES) | {
                'duct-tape/src/memory.c',
                'duct-tape/include/darlingserver/duct-tape/hooks.h'}
            for name in names:
                dest = source / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(BASE / name, dest)
            with patch.object(builder, 'EVIDENCE', Path(tmp) / 'evidence'):
                builder.patch_source(source)
                builder.patch_source(source, verify=True)
            server = (source / 'src/server.cpp').read_text()
            self.assertIn('xsim_remap', server)
            self.assertIn('timer_queue_rearm_locked',
                          (source / 'duct-tape/src/timer.c').read_text())
            thread = (source / 'src/thread.cpp').read_text()
            self.assertIn('_continuationCallback && _pendingCall && !_activeCall', thread)
            self.assertIn('kernelAsyncRunnerQueue.size() > kernelAsyncRunnersAvailable', thread)
            for patch_name in (builder.TIMER_PATCH, builder.PENDING_PATCH, builder.BACKLOG_PATCH):
                self.assertIn(patch_name, builder.INPUTS)

    def test_freeze_rejects_thread_source_changed_after_build(self):
        from tools import build_vm_remap as builder
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            source = output / 'source/darlingserver'
            for name in builder.PATCHED_FILES:
                dest = source / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text('compiled source')
            receipt = dict(
                source_sha256={n: builder.sha(ROOT / n) for n in builder.INPUTS},
                timer_source_sha256={n: builder.sha(source / n) for n in builder.TIMER_FILES},
                patched_source_sha256={n: builder.sha(source / n) for n in builder.PATCHED_FILES})
            (output / 'build-receipt.json').write_text(json.dumps(receipt))
            (source / 'src/thread.cpp').write_text('changed after compilation')
            with patch.object(builder, 'OUT', output), patch.object(builder, 'verify_snapshot', return_value={}):
                with self.assertRaisesRegex(ValueError, 'patched source changed since build'):
                    builder.freeze()
            self.assertFalse((output / 'provider').exists())

    def test_simulator_dependency_rejects_host_only_remap_helper(self):
        from tools.build_vm_remap import validate_simulator_dependencies, DATA
        # This is the failed launchd provider, with the real LC_LOAD_DYLIB
        # added to the host kernel. dyld_sim loads that kernel too.
        provider = DATA / 'kernel-remap-fixed-overwrite-20261110-r1/provider'
        handoff = json.loads((provider / 'handoff.json').read_text())
        with self.assertRaisesRegex(ValueError, 'overlay.*libxsim_remap'):
            validate_simulator_dependencies(provider, handoff)

        # Even if the file is present, a macOS-only helper is not one of
        # dyld_sim's magic host support dylibs and cannot load as iOS Simulator.
        handoff = copy.deepcopy(handoff)
        handoff['overlay_install_mapping']['libxsim_remap.dylib'] = 'usr/lib/system/libxsim_remap.dylib'
        with self.assertRaisesRegex(ValueError, 'platform.*libxsim_remap'):
            validate_simulator_dependencies(provider, handoff)

    def test_simulator_dependency_walk_checks_transitive_edges_and_files(self):
        from tools.build_vm_remap import validate_simulator_dependencies, PARENT
        import shutil
        handoff = json.loads((PARENT / 'handoff.json').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            provider = Path(tmp)
            names = set(handoff['overlay_install_mapping']) | {'libsystem_kernel.dylib',
                'libsystem_platform.dylib', 'libsystem_pthread.dylib'}
            for name in names:
                shutil.copyfile(PARENT / name, provider / name)
            edges = validate_simulator_dependencies(provider, handoff)
            self.assertTrue(any(edge['dependency'] == '/usr/lib/system/libxsim_process.dylib'
                for edge in edges))
            missing = handoff['overlay_install_mapping'].pop('libxsim_process_sim.dylib')
            with self.assertRaisesRegex(ValueError, 'overlay.*libxsim_process'):
                validate_simulator_dependencies(provider, handoff)
            handoff['overlay_install_mapping']['libxsim_process_sim.dylib'] = missing
            (provider / 'libxsim_process_sim.dylib').unlink()
            with self.assertRaisesRegex(ValueError, 'missing.*libxsim_process'):
                validate_simulator_dependencies(provider, handoff)

    def test_remap_dependency_loads_from_exact_simulator_overlay_path(self):
        from tools.build_vm_remap import validate_simulator_dependencies, DATA
        from tools.patch_darling_kernel import set_platform
        from xsim.macho import MachO
        import shutil
        old = DATA / 'kernel-remap-fixed-overwrite-20261110-r1/provider'
        handoff = json.loads((old / 'handoff.json').read_text())
        handoff['overlay_install_mapping']['libxsim_remap_sim.dylib'] = 'usr/lib/system/libxsim_remap.dylib'
        with tempfile.TemporaryDirectory() as tmp:
            provider = Path(tmp)
            # Only project-owned images, including the real kernel's new
            # transitive LC_LOAD_DYLIB. No Apple code runs in this test.
            for path in old.glob('*.dylib'):
                (provider / path.name).symlink_to(path)
            helper = provider / 'libxsim_remap_sim.dylib'
            shutil.copyfile(old / 'libxsim_remap.dylib', helper)
            set_platform(helper, 7)
            before = MachO.open(old / 'libxsim_remap.dylib')
            after = MachO.open(helper)
            self.assertEqual(before.symbols, after.symbols)
            self.assertIn('_xsim_s2c_remap_mmap', after.symbols)
            for segment in before.segments:
                # Retagging our own image changes load commands only.
                if segment.name != '__TEXT':
                    self.assertEqual(before.data[segment.file_offset:segment.file_offset + segment.file_size],
                        after.data[segment.file_offset:segment.file_offset + segment.file_size])
            edges = validate_simulator_dependencies(provider, handoff)
            self.assertIn(dict(source='libsystem_kernel.dylib',
                dependency='/usr/lib/system/libxsim_remap.dylib',
                payload='libxsim_remap_sim.dylib'), edges)
            handoff['overlay_install_mapping']['libxsim_remap_sim.dylib'] = 'usr/lib/system/host/libxsim_remap.dylib'
            with self.assertRaisesRegex(ValueError, 'overlay.*libxsim_remap'):
                validate_simulator_dependencies(provider, handoff)


if __name__ == '__main__':
    unittest.main()
