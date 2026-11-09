"""Host tests of the production named-create and mapping functions."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from tools import build_memory_entry_named_create as build


class NamedCreateTests(unittest.TestCase):
    def test_production_creation_mapping_and_cross_process_lifetime(self):
        source = (build.WORK/'source/darlingserver/duct-tape/src/memory.c').read_text()
        start = source.index('static kern_return_t mach_vm_map_external_xsim_unlocked(')
        end = source.index('\nkern_return_t mach_vm_map_external(', start)
        fixture = (build.ROOT/'tests/fixtures/named_create_host.c').read_text()
        fixture = fixture.replace('/* PRODUCTION_CREATE */', build.HEADER.read_text())
        fixture = fixture.replace('/* PRODUCTION_MAP */', source[start:end])
        start = source.index('void\nmach_destroy_memory_entry(')
        end = source.index('\n// </copied>', start)
        fixture = fixture.replace('/* PRODUCTION_DESTROY */', source[start:end])
        controls = []
        for function in ('mach_vm_purgable_control', 'mach_memory_entry_purgable_control'):
            start = source.index('kern_return_t '+function+'(')
            end = source.index('};', start)+2
            controls.append(source[start:end])
        fixture = fixture.replace('/* PRODUCTION_CONTROLS */', '\n'.join(controls))
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p/'test.c').write_text(fixture)
            c = subprocess.run(['clang-18', '-std=gnu11', '-Wall', '-Wextra', '-Werror',
                '-Wno-unused-parameter', '-fsanitize=undefined,address', str(p/'test.c'), '-o', str(p/'test')], capture_output=True, text=True)
            self.assertEqual(c.returncode, 0, c.stderr)
            r = subprocess.run([str(p/'test')], capture_output=True, text=True, timeout=20)
            self.assertEqual(r.returncode, 0, r.stdout+r.stderr)
            print(r.stdout, end='')

    def test_exact_patch_and_only_expected_source_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            files = ['duct-tape/src/memory.c', 'duct-tape/xnu/osfmk/vm/vm_map.h']
            for name in files:
                dest = p/name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes((build.BASE/'source/darlingserver'/name).read_bytes())
            subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(p), '-i', str(build.PATCH)], check=True, capture_output=True)
            for name in files:
                self.assertEqual((p/name).read_bytes(), (build.WORK/'source/darlingserver'/name).read_bytes())
        source = (build.WORK/'source/darlingserver/duct-tape/src/memory.c').read_text()
        for function in ('mach_vm_purgable_control', 'mach_memory_entry_purgable_control'):
            body = source[source.index('kern_return_t '+function+'('):].split('};', 1)[0]
            self.assertIn('return KERN_NOT_SUPPORTED;', body)
        self.assertLess(source.index('return dtape_named_create('), source.index('if (!dtape_hooks->task_get_memory_region_info'))


if __name__ == '__main__':
    unittest.main()
