"""Compile the actual native probe and compare its production bulk records."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from tools import catalog_getattrlistbulk as catalog

ROOT = Path(__file__).resolve().parents[1]


class CatalogBulkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(dir=ROOT/'.cache/large')
        cls.work=Path(cls.temp.name);cls.program=cls.work/'probe'
        subprocess.run(['cc','-O2','-Wall','-Wextra','-Werror','-c',str(ROOT/'tests/catalog_bulk_fixture.c'),'-o',str(cls.work/'probe.o')],check=True,capture_output=True)
        subprocess.run(['c++','-std=c++17','-O2','-pthread',str(ROOT/'tests/device_identity_registry.cpp'),str(cls.work/'probe.o'),'-o',str(cls.program)],check=True,capture_output=True)

    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()

    def test_native_probe_matches_real_listing_metadata_and_child_counts(self):
        with tempfile.TemporaryDirectory(dir=self.work) as temp:
            root=Path(temp)
            for relative in catalog.DIRECTORIES:
                d=root/relative;d.mkdir(parents=True)
                (d/'real.app').mkdir();(d/'real.app'/'Info.plist').write_bytes(b'actual data')
                (d/'ordinary').write_bytes(b'ordinary');(d/'link').symlink_to('ordinary')
                (d/'quote"line\n').write_bytes(b'quoted name')
            result=subprocess.run([str(self.program),*[str(root/p) for p in catalog.DIRECTORIES]],capture_output=True,text=True,timeout=15)
            self.assertEqual(result.returncode,0,result.stderr+result.stdout)
            value=catalog.compare(result.stdout,root)
            self.assertTrue(value['component_pass'])
            self.assertEqual([d['records'] for d in value['directories']],[4,4])
            lines=result.stdout.splitlines();first=json.loads(lines[0]);first['stat_fileid']+=1
            with self.assertRaisesRegex(ValueError,'inode'):catalog.compare('\n'.join([json.dumps(first),*lines[1:]]),root)
            with self.assertRaisesRegex(ValueError,'incomplete'):catalog.compare('\n'.join(lines[:-1]),root)
            with self.assertRaisesRegex(ValueError,'mismatch'):catalog.compare('\n'.join([lines[0],*lines]),root)

    def test_probe_real_open_error_does_not_claim_eof(self):
        result=subprocess.run([str(self.program),str(self.work/'absent')],capture_output=True,text=True,timeout=15)
        self.assertEqual(result.returncode,1)
        value=json.loads(result.stdout);self.assertEqual(value['kind'],'open-error');self.assertEqual(value['errno'],2)

    def test_production_probe_cross_compiles(self):
        subprocess.run(['clang-19','--target=x86_64-apple-ios26.5-simulator','-std=c11','-O2','-ffreestanding','-Wall','-Wextra','-Werror','-fno-stack-protector','-c',str(ROOT/'native/catalog_bulk_probe.c'),'-o',str(self.work/'sim.o')],check=True,capture_output=True)

    def test_receipt_command_and_exit_streams(self):
        result=catalog.record(self.work,'negative-control',['python3','-c','import sys;print("retained");sys.exit(7)'])
        self.assertEqual(result.returncode,7)
        receipt=json.loads((self.work/'negative-control.json').read_text())
        self.assertEqual(receipt['exit_code'],7);self.assertGreaterEqual(receipt['elapsed_seconds'],0)
        self.assertEqual(receipt['stdout_sha256'],catalog.sha(self.work/'negative-control.stdout'))

if __name__=='__main__':unittest.main()
