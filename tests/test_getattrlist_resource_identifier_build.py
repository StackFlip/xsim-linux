import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('resource_build',ROOT/'tools/build_getattrlist_resource_identifier.py')
b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
class BuildTests(unittest.TestCase):
    def test_snapshot_rejects_changed_payload_and_unlisted_file(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'value').write_bytes(b'object');(p/'value').chmod(0o444)
            (p/'snapshot.json').write_text(json.dumps({'files':{'value':b.sha(p/'value')}}))
            pin=b.sha(p/'snapshot.json');b.verify(p,pin)
            (p/'extra').write_bytes(b'unknown')
            with self.assertRaises(AssertionError):b.verify(p,pin)
            (p/'extra').unlink();(p/'value').chmod(0o644);(p/'value').write_bytes(b'changed')
            with self.assertRaises(AssertionError):b.verify(p,pin)

    def test_authenticated_base_parameters_and_escape_refusal(self):
        from inspect import signature
        self.assertEqual(list(signature(b.build).parameters),['out','base_root','pin','build_subdir','sealed_root','sealed_pin'])
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(AssertionError):b.build(Path(d)/'out',Path(d),'invalid','../outside')

    def test_sealed_pin_base_and_dependency_refusals(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        import struct
        install='/usr/lib/system/libsystem_kernel.dylib'
        missing='/usr/lib/system/libmissing.dylib'
        raw=struct.pack('<6I',0x8000001f,24+len(missing)+1,24,0,0,0)+missing.encode()+b'\0'
        manifest={'base_snapshot_sha256':'base','schema':'xsim-sealed-link-v1',
                  'direct':{n:'/usr/lib/system/lib'+n+'.dylib' for n in b.LIBRARIES},
                  'libraries':{install:'usr/lib/system/libsystem_kernel.dylib'},'files':{'usr/lib/system/libsystem_kernel.dylib':'hash'}}
        with patch.object(b,'verify',return_value=manifest),patch.object(b.MachO,'open',return_value=SimpleNamespace(data=raw,commands=[(0x8000001f,0,len(raw))])):
            with self.assertRaisesRegex(AssertionError,'unsealed dependency'):
                b.sealed_inputs(Path('/sealed'),'pin','base')
            with self.assertRaises(AssertionError):b.sealed_inputs(Path('/sealed'),'pin','wrong-base')
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/'snapshot.json').write_text('{}')
            with self.assertRaises(AssertionError):b.sealed_inputs(Path(d),'missing','base')

    def test_ordered_link_substitution_has_no_mutable_search_path(self):
        directory=Path('/sealed')
        m={'tools':{'linker':{'path':'/pinned/ld'}},
           'direct':{n:'/usr/lib/system/lib'+n+'.dylib' for n in b.LIBRARIES},
           'libraries':{'/usr/lib/system/lib'+n+'.dylib':'usr/lib/system/lib'+n+'.dylib' for n in b.LIBRARIES}}
        command=['ld','-dylib','-syslibroot','/mutable','-L/mutable','-lsystem_kernel',
                 '-ldyld','-o','/old/output','/old/build/objects/a.o','/old/build/objects/kqueue/b.o']
        got=b.sealed_command(command,directory,m,Path('/frozen'),Path('/new/output'))
        self.assertEqual(got,['/pinned/ld','-dylib','/sealed/usr/lib/system/libsystem_kernel.dylib',
                         '/sealed/usr/lib/system/libdyld.dylib','-o','/new/output',
                         '/frozen/build/objects/a.o','/frozen/build/objects/kqueue/b.o','-syslibroot','/sealed','-L/sealed/usr/lib/system','-L/sealed/usr/lib'])
        with self.assertRaises(AssertionError):b.sealed_command(['ld','-lunknown'],directory,m,Path('/frozen'),Path('/new'))

    def test_baseline_mismatch_prevents_compilation_and_provider(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);base=root/'base';base.mkdir()
            (base/'build').mkdir();(base/'build/adapter-build.json').write_text(json.dumps({'object_sha256':{},'command':['ld','-o','old']}))
            out=root/'new'
            sealed={'tools':{'linker':{'path':'/pinned/ld'}},'environment':{'PATH':'/bin'},'files':{}}
            def wrong_link(argv,**kwargs):
                Path(argv[argv.index('-o')+1]).write_bytes(b'wrong')
                return SimpleNamespace(returncode=0,stdout=b'',stderr=b'',check_returncode=lambda:None)
            (base/'libxsim_kernel.dylib').write_bytes(b'original')
            with patch.object(b,'DATA',root),patch.object(b,'verify',return_value={}),patch.object(b,'sealed_inputs',return_value=sealed),patch.object(b.subprocess,'run',side_effect=wrong_link) as run:
                with self.assertRaisesRegex(AssertionError,'baseline host mismatch'):
                    b.build(out,base,'pin','',root/'sealed','sealed-pin')
                self.assertEqual(run.call_count,1)
                self.assertFalse((out/'provider').exists())
