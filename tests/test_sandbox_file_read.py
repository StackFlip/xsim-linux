"""Production handler bounds, unchanged protocol, probe build and owner scope."""
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from tools import build_sandbox_file_read_probe as probe
from tools import build_sandbox_file_read_v84_server as builder
from tools import run_sandbox_file_read_v84 as runner

ROOT=Path(__file__).resolve().parents[1]


class SandboxFileReadTests(unittest.TestCase):
    def test_real_patched_call2_bounds_and_state_gates(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'.cache/large') as name:
            work=Path(name);(work/'src').mkdir()
            archive=builder.BASE/'identity-server-source.tar.gz'
            self.assertEqual(builder.sha(archive),builder.ARCHIVE_PIN)
            with tarfile.open(archive) as f:
                text=f.extractfile('source/darlingserver/src/sandbox.cpp').read().decode()
            source=work/'src/sandbox.cpp';source.write_text(text)
            subprocess.run(['patch','--batch','--fuzz=0','-p1','-d',str(work),'-i',
                str(ROOT/'native/patches/darlingserver-sandbox-file-read-v84.patch')],check=True,capture_output=True)
            text=source.read_text()
            readers=text[text.index('  auto read='):text.index('  struct PassthroughArguments')]
            body=text[text.index('  struct Header'):text.index(' } else if(_body.operation==1)')]
            (work/'sandbox-call2.inc').write_text(readers+body)
            subprocess.run(['c++','-std=c++17','-Wall','-Wextra','-Werror','-Wno-misleading-indentation',
                '-I',str(work),str(ROOT/'tests/sandbox_file_read_fixture.cpp'),'-o',str(work/'fixture')],
                check=True,capture_output=True)
            r=subprocess.run([str(work/'fixture')],capture_output=True,text=True,timeout=10)
            self.assertEqual(r.returncode,0,r.stdout+r.stderr)
            self.assertIn('checks=18 failures=0',r.stdout)

    def test_probe_compiles_and_links(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'.cache/large') as name:
            program=probe.build(Path(name)/'probe')
            self.assertTrue(program.is_file())

    def test_builder_refuses_outside_cache_before_creating_output(self):
        with tempfile.TemporaryDirectory(dir='/tmp') as name:
            output=Path(name)/'new'
            with self.assertRaises(ValueError):builder.prepare(output)
            self.assertFalse(output.exists())

    def test_install_refuses_existing_prefix_before_any_mutation(self):
        with tempfile.TemporaryDirectory() as name:
            with patch.object(runner,'PREFIX',Path(name)),patch.object(runner,'verify_snapshot'),patch.object(runner,'run') as run:
                with self.assertRaisesRegex(ValueError,'candidate prefix exists'):runner.install_run()
                run.assert_not_called()

    def test_build_changes_only_operation_dispatch_and_keeps_rpc_table(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'.cache/large') as name:
            source,wrapper,_,manifest=builder.prepare(Path(name)/'build')
            self.assertEqual(manifest['file_read_v84_changed'],['darlingserver/src/sandbox.cpp'])
            before=manifest['file_read_v84_source_before']
            after=manifest['file_read_v84_source_after']
            self.assertEqual(before['darlingserver/scripts/generate-rpc-wrappers.py'],after['darlingserver/scripts/generate-rpc-wrappers.py'])
            self.assertTrue((wrapper/'native/darlingserver/CMakeLists.txt').is_file())
            self.assertTrue((source/'darlingserver/src/sandbox.cpp').is_file())

    def test_install_tar_preserves_executable_server_mode(self):
        with tempfile.TemporaryDirectory() as name:
            binary=Path(name)/'server';binary.write_bytes(b'owned test provider');binary.chmod(0o644)
            archive=Path(name)/'install.tar';runner.server_archive(archive,binary)
            with tarfile.open(archive) as t:
                self.assertEqual(t.getnames(),['usr/bin/darlingserver'])
                self.assertEqual(t.getmember('usr/bin/darlingserver').mode,0o755)
                self.assertEqual(t.extractfile('usr/bin/darlingserver').read(),binary.read_bytes())


if __name__=='__main__':unittest.main()
