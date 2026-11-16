"""Compile the component and refuse incomplete or unsuccessful evidence."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from tools import memory_entry_store_reply as probe
from tools import build_memory_entry_copy_v85 as builder
from tools import run_memory_entry_copy_v85 as runner
from unittest.mock import patch


class StoreReplyProbeTests(unittest.TestCase):
    def test_build_and_install_refuse_existing_paths_before_mutation(self):
        with tempfile.TemporaryDirectory(dir='/tmp') as name:
            output = Path(name) / 'new'
            with self.assertRaises(ValueError): builder.prepare(output)
            self.assertFalse(output.exists())
            with patch.object(runner, 'PREFIX', Path(name)), patch.object(runner, 'verify_snapshot') as verify:
                with self.assertRaises(ValueError): runner.install(Path('/unused'))
                verify.assert_not_called()

    def test_real_linux_copy_backings_preserve_source_and_consumer_isolation(self):
        with tempfile.TemporaryDirectory(dir=probe.CACHE) as name:
            program = Path(name) / 'fixture'
            subprocess.run(['cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
                str(probe.ROOT / 'tests/named_copy_fixture.c'), '-o', str(program)], check=True, capture_output=True)
            r = subprocess.run([str(program)], capture_output=True, text=True, timeout=10)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn('source_and_consumer_isolation=1', r.stdout)

    def test_probe_builds_platform7_with_descriptor_abi_assertions(self):
        with tempfile.TemporaryDirectory(dir=probe.CACHE) as name:
            self.assertTrue(probe.build(Path(name) / 'probe').is_file())
            self.assertTrue(probe.build(Path(name) / 'share', probe.ROOT / 'native/memory_entry_share_probe.c').is_file())

    def test_measure_refuses_foreign_paths_before_creating_output(self):
        with tempfile.TemporaryDirectory() as name:
            output = Path(name) / 'absent'
            with self.assertRaises(ValueError):
                probe.measure(output, Path('/unused'), prefix=Path('/foreign'))
            self.assertFalse(output.exists())

    def test_result_requires_every_case_and_actual_mapping(self):
        lines = []
        for n in range(5):
            lines.extend([f'SENDER case={n} shape=anonymous-copy flags=0x200043 result=0 name=0x00000103 size=1048576',
                f'CLIENT case={n} received=0x00000203 disposition=17',
                f'CLIENT_MAP case={n} map=0 map2=0 bytes=1 isolated=1'])
        text = '\n'.join(lines) + '\nSUMMARY server=0 child_status=0 component_only=1\n'
        self.assertTrue(probe.parse(text)['copy_component_pass'])
        self.assertFalse(probe.parse(text.replace('map=0', 'map=46'))['copy_component_pass'])
        for bad in (text.replace('CLIENT case=0', 'CLIENT case=8'), text.replace('child_status=0', 'child_status=3')):
            with self.assertRaises(ValueError): probe.parse(bad)


if __name__ == '__main__': unittest.main()
