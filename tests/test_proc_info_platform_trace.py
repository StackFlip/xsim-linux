"""Compile the raw trace wrapper and check the frozen retained-code contract."""
import subprocess
import tempfile
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class PlatformTraceTests(unittest.TestCase):
    def test_forwarding_translation_bad_pointers_and_concurrent_pairs(self):
        with tempfile.TemporaryDirectory() as d:
            exe=Path(d)/'fixture'
            subprocess.run(['cc','-std=c11','-O2','-Wall','-Wextra','-Werror','-pthread',str(ROOT/'tools/proc_info_platform_trace.c'),str(ROOT/'tests/proc_info_platform_trace_fixture.c'),'-o',str(exe)],check=True,capture_output=True)
            import os
            failed=subprocess.run([str(exe)],env={**os.environ,"TRACE_IO_FAIL":"1"},capture_output=True,text=True,check=True)
            self.assertEqual(failed.stderr,"")
            p=subprocess.run([str(exe)],capture_output=True,text=True,check=True)
        rows=[dict(word.split('=',1) for word in line.split()[1:]) for line in p.stderr.splitlines()]
        self.assertEqual(len(rows),404)
        pairs={}
        for row in rows:
            self.assertEqual(row['pid'],'-123');self.assertEqual(row['arg'],'fedcba9876543210')
            self.assertEqual(row['call'],'2');self.assertEqual(row['flavor'],'30')
            self.assertGreater(int(row['host_tid']),0);self.assertGreater(int(row['caller_pc'],16),0)
            pairs.setdefault(row['seq'],[]).append(row)
        self.assertEqual(len(pairs),202)
        for pair in pairs.values():
            a,b=pair;self.assertEqual(a['phase'],'entry');self.assertEqual(b['phase'],'exit')
            for key in ['host_pid','host_tid','caller_pc','call','pid','flavor','arg','buffer','size']:self.assertEqual(a[key],b[key])
            self.assertLessEqual((int(a['mono_sec']),int(a['mono_nsec'])),(int(b['mono_sec']),int(b['mono_nsec'])))
        self.assertEqual(sum(r.get('result')=='-45' for r in rows),1)
        self.assertEqual(sum(r.get('result')=='-14' for r in rows),201)

    def test_authenticated_retained_object_code_and_other_objects_unchanged(self):
        import json
        import hashlib
        import struct
        from xsim.macho import MachO
        base=ROOT/'.cache/large/native-lsd-resource-identifier-20261028-r1/frozen-receiving/provider'
        candidate=ROOT/'.cache/large/native-proc-platform-trace-20261028-r1/frozen-receiving/provider'
        def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
        self.assertEqual(digest(base/'build/objects/proc_info.o'),'1c1dce07203495fc873ae662586c3ba03a4ddd999dd5f6e9d0c487f14ceb07bb')
        def sections(path):
            image=MachO.open(path);found={}
            for kind,offset,_ in image.commands:
                if kind!=0x19:continue
                count=struct.unpack_from('<I',image.data,offset+64)[0]
                for i in range(count):
                    sec=offset+72+80*i;name=image.data[sec:sec+16].split(b'\0')[0]
                    size=struct.unpack_from('<Q',image.data,sec+40)[0];start=struct.unpack_from('<I',image.data,sec+48)[0]
                    found[name]=image.data[start:start+size]
            return image,found
        a,aa=sections(base/'build/objects/proc_info.o');b,bb=sections(candidate/'build/objects/proc_info.o')
        self.assertEqual(aa,bb)
        self.assertEqual(a.symbols['_xsim_sys_proc_info'],b.symbols['_xsim_retained_proc_info'])
        objects=json.loads((base/'build/adapter-build.json').read_text())['object_sha256']
        for name,expected in objects.items():
            if name!='proc_info.o':self.assertEqual(digest(candidate/'build/objects'/name),expected,name)
        self.assertEqual(digest(candidate/'libsystem_kernel.dylib'),digest(base/'libsystem_kernel.dylib'))
        self.assertEqual(digest(candidate/'darlingserver'),digest(base/'darlingserver'))
