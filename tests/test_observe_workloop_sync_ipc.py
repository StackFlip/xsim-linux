"""Reject ambiguous or unmapped observer addresses before any attachment."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools.observe_workloop_sync_ipc import resolve_entry
from xsim.macho import MachO

ROOT = Path(__file__).resolve().parents[1]


class WorkloopObserverAddressTests(unittest.TestCase):
    def test_real_macho_mapping_and_rejected_addresses(self):
        if not all(shutil.which(tool) for tool in ('clang-19', 'ld64.lld')):
            self.skipTest('Mach-O compiler and linker are unavailable')
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large', prefix='tuple-map-test-') as tmp:
            directory = Path(tmp)
            source, obj, library = [directory / name for name in ('fixture.c', 'fixture.o', 'fixture.dylib')]
            source.write_text('int workloop_change(void *loop, void *event) { return loop == event ? 0 : 45; }\n'
                              'char xsim_workloop_sync_ipc_refusal[184];\n')
            subprocess.run(['clang-19', '--target=x86_64-apple-macos11', '-ffreestanding',
                            '-c', str(source), '-o', str(obj)], check=True, capture_output=True)
            subprocess.run(['ld64.lld', '-arch', 'x86_64', '-dylib', '-platform_version',
                            'macos', '11.0', '11.0', str(obj), '-o', str(library)],
                           check=True, capture_output=True)
            image = MachO(library.read_bytes())
            vm = image.symbols['_workloop_change']
            mapped = '70000000-70100000 r-xp 00000000 00:01 1 /owned/usr/lib/system/libxsim_kernel.dylib'
            entry = resolve_entry(image, mapped)
            self.assertEqual(entry['address'], 0x70000000 + vm)
            self.assertEqual(entry['code'], image.data[image.file_offset(vm):image.file_offset(vm) + 16].hex())
            record_vm = image.symbols['_xsim_workloop_sync_ipc_refusal']
            self.assertEqual(entry['record_address'], 0x70000000 + record_vm)
            for invalid in ('', mapped + '\n' + mapped,
                            mapped.replace('r-xp', 'rw-p'),
                            mapped.replace('00000000 00:01', '10000000 00:01'),
                            mapped.replace('70100000', '70000001')):
                with self.subTest(mapping=invalid), self.assertRaises(ValueError):
                    resolve_entry(image, invalid)
