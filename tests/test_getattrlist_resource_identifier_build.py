import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('resource_build',ROOT/'tools/build_getattrlist_resource_identifier.py')
b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
class BuildTests(unittest.TestCase):
    def test_optimized_python_refuses_before_build(self):
        import os
        import subprocess
        import sys
        script=ROOT/'tools/build_getattrlist_resource_identifier.py'
        cases=[(['-O'],None),(['-OO'],None),([], '1'),([], '2')]
        for flags,optimize in cases:
            with self.subTest(flags=flags,optimize=optimize):
                env=dict(os.environ)
                env.pop('PYTHONOPTIMIZE',None)
                if optimize is not None:env['PYTHONOPTIMIZE']=optimize
                result=subprocess.run([sys.executable,*flags,str(script),'--help'],
                                      env=env,capture_output=True,text=True,timeout=10)
                self.assertNotEqual(result.returncode,0)
                self.assertIn('optimized Python is unsupported',result.stderr)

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
        manifest={'base_snapshot_sha256':'base','schema':'xsim-sealed-link-v2','tools':{n:{} for n in ('compiler','linker','python')},
                  'direct':{n:'/usr/lib/system/lib'+n+'.dylib' for n in b.LIBRARIES},
                  'libraries':{install:'usr/lib/system/libsystem_kernel.dylib'},'files':{'usr/lib/system/libsystem_kernel.dylib':'hash'}}
        with patch.object(b,'verify',return_value=manifest),patch.object(b,'sealed_execution'),patch.object(b.MachO,'open',return_value=SimpleNamespace(data=raw,commands=[(0x8000001f,0,len(raw))])):
            with self.assertRaisesRegex(AssertionError,'unsealed dependency'):
                b.sealed_inputs(Path('/sealed'),'pin','base')
            with self.assertRaises(AssertionError):b.sealed_inputs(Path('/sealed'),'pin','wrong-base')
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/'snapshot.json').write_text('{}')
            with self.assertRaises(AssertionError):b.sealed_inputs(Path(d),'missing','base')

    def link_manifest(self):
        command=['ld','-dylib','-arch','x86_64','-platform_version','macos','11.0','11.0',
                 '-syslibroot','/mutable','-L/mutable/usr/lib/system','-L/mutable/usr/lib',
                 *['-l'+n for n in b.LIBRARIES],'-current_version','1.0',
                 '-compatibility_version','1.0','-install_name',
                 '/usr/lib/system/libxsim_kernel.dylib','-o','old',
                 '/old/build/objects/a.o','/old/build/objects/kqueue/b.o']
        return {'tools':{'linker':{'path':'/pinned/ld'}},'ordered_argv':command,
                'historical_sysroot':'/mutable','object_sha256':{'a.o':'a','kqueue/b.o':'b'},
                'object_arguments':{'/old/build/objects/a.o':'a.o','/old/build/objects/kqueue/b.o':'kqueue/b.o'},
                'direct':{n:'/usr/lib/system/lib'+n+'.dylib' for n in b.LIBRARIES},
                'libraries':{'/usr/lib/system/lib'+n+'.dylib':'usr/lib/system/lib'+n+'.dylib' for n in b.LIBRARIES}}

    def test_ordered_link_substitution_has_no_mutable_search_path(self):
        m=self.link_manifest()
        got=b.sealed_command(m['ordered_argv'],Path('/sealed'),m,Path('/frozen'),Path('/new'))
        self.assertNotIn('/mutable',' '.join(got))
        self.assertEqual(got[-5:],['/frozen/build/objects/kqueue/b.o','-syslibroot',
                                 '/sealed','-L/sealed/usr/lib/system','-L/sealed/usr/lib'])

    def test_forbidden_argv_through_build_before_execution(self):
        from unittest.mock import patch
        for forbidden in ('/escape/lib.dylib','@response','-filelist','-force_load','-rpath','-lunknown',
                          '/old/build/objects/../../escape.o'):
            with self.subTest(arg=forbidden),tempfile.TemporaryDirectory() as d:
                root=Path(d);base=root/'base';(base/'build/objects/kqueue').mkdir(parents=True)
                m=self.link_manifest();m['environment']={'PATH':'/bin'};m['files']={}
                m['ordered_argv']=m['ordered_argv']+[forbidden]
                for n in m['object_sha256']:
                    (base/'build/objects'/n).write_bytes(n.encode())
                    m['object_sha256'][n]=b.sha(base/'build/objects'/n)
                (base/'build/adapter-build.json').write_text(json.dumps({'object_sha256':m['object_sha256'],'command':m['ordered_argv']}))
                with patch.object(b,'DATA',root),patch.object(b,'verify',return_value={}),patch.object(b,'sealed_inputs',return_value=m),patch.object(b.subprocess,'run') as run:
                    with self.assertRaises(AssertionError):
                        b.build(root/'out',base,'pin','',root/'sealed','pin')
                    run.assert_not_called()
                self.assertFalse((root/'out/provider').exists())

    def test_baseline_mismatch_prevents_compilation_and_provider(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);base=root/'base';base.mkdir()
            (base/'build').mkdir();(base/'build/adapter-build.json').write_text(json.dumps({'object_sha256':{},'command':['ld','-o','old']}))
            out=root/'new'
            sealed={'tools':{'linker':{'path':'/pinned/ld'}},'environment':{'PATH':'/bin'},'files':{},'ordered_argv':['ld','-o','old'],'object_sha256':{}}
            def wrong_link(argv,**kwargs):
                Path(argv[argv.index('-o')+1]).write_bytes(__import__('struct').pack('<8I',0xfeedfacf,0x01000007,3,6,0,0,0,0))
                return SimpleNamespace(returncode=0,stdout=b'',stderr=b'',check_returncode=lambda:None)
            (base/'libxsim_kernel.dylib').write_bytes(b'original')
            (base/'libxsim_kernel_sim.dylib').write_bytes(b'originalsim')
            with patch.object(b,'DATA',root),patch.object(b,'verify',return_value={}),patch.object(b,'sealed_inputs',return_value=sealed),patch.object(b,'sealed_command',return_value=['ld','-o',str(out/'baseline.dylib')]),patch.object(b.subprocess,'run',side_effect=wrong_link) as run:
                with self.assertRaisesRegex(AssertionError,'baseline host mismatch'):
                    b.build(out,base,'pin','',root/'sealed','sealed-pin')
                self.assertEqual(run.call_count,1)
                self.assertFalse((out/'provider').exists())

    def test_sealed_execution_header_config_dependency_environment_refusals(self):
        from unittest.mock import patch
        import copy
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);base=root/'base';base.mkdir();seal=root/'seal';seal.mkdir()
            (seal/'empty-home').mkdir();inc=seal/'resource/include';inc.mkdir(parents=True)
            for n in ('stddef.h','stdint.h'):(inc/n).write_text('header')
            dep=root/'dependency';dep.write_bytes(b'dependency')
            (seal/'dep').write_bytes(dep.read_bytes())
            m={'environment':{'PATH':'/usr/bin:/bin','LC_ALL':'C','LANG':'C',
                'HOME':str(seal/'empty-home'),'XDG_CONFIG_HOME':str(seal/'empty-home')},
               'compiler_config_policy':'--no-default-config','compiler_resource':'resource','files':{'resource/include/'+n:b.sha(inc/n) for n in ('stddef.h','stdint.h')},
               'execution_files':{str(dep):{'sha256':b.sha(dep),'resolved_path':str(dep),'mode':dep.stat().st_mode&0o777,'frozen_path':'dep'}}}
            m['files']['dep']=b.sha(dep)
            for defect in ('environment','header','mutated_header','config','config_policy','dependency','dependency_mode','missing_dependency','resource_escape'):
                with self.subTest(defect=defect):
                    trial=copy.deepcopy(m)
                    if defect=='environment':trial['environment']['CPATH']='/mutable'
                    if defect=='header':(inc/'stddef.h').unlink()
                    if defect=='mutated_header':(inc/'stddef.h').write_text('mutated')
                    if defect=='config':(seal/'empty-home/clang.cfg').write_text('config')
                    if defect=='config_policy':trial['compiler_config_policy']='implicit'
                    if defect=='missing_dependency':dep.unlink()
                    if defect=='dependency':dep.write_bytes(b'changed')
                    if defect=='dependency_mode':dep.chmod(0o444)
                    if defect=='resource_escape':trial['compiler_resource']='../outside'
                    # Run the real sealed-input verifier from build, with only the
                    # already-authenticated manifest boundary substituted.
                    trial.update(base_snapshot_sha256='pin',schema='xsim-sealed-link-v2',
                                 direct={n:'/usr/lib/system/lib'+n+'.dylib' for n in b.LIBRARIES},libraries={})
                    with patch.object(b,'DATA',root),patch.object(b,'verify',return_value=trial),patch.object(b.subprocess,'run') as run:
                        expected={'environment':'unsealed environment','header':'resource inventory',
                                  'mutated_header':'header/resource','config':'configuration must be empty',
                                  'config_policy':'compiler configuration policy','dependency':'execution dependency',
                                  'dependency_mode':'execution mode','missing_dependency':'dependency','resource_escape':''}[defect]
                        with self.assertRaisesRegex((AssertionError,FileNotFoundError),expected):
                            b.build(root/('out-'+defect),base,'pin','',seal,'seal-pin')
                        run.assert_not_called()
                    (inc/'stddef.h').write_text('header');dep.chmod(0o644) if dep.exists() else None;dep.write_bytes(b'dependency')
                    (seal/'empty-home/clang.cfg').unlink(missing_ok=True)

    def test_recursive_resolution_keeps_weak_upward_reexport_and_self_cycles(self):
        from unittest.mock import patch
        edges={'a':[{'kind':hex(k),'install_name':v} for k,v in
                    [(0xc,'b'),(0x80000018,'weak'),(0x8000001f,'self'),(0x80000023,'up')]],
               'b':[{'kind':'0xc','install_name':'a'}],'self':[]}
        with tempfile.TemporaryDirectory() as d:
            paths={n:Path(d)/n for n in edges}
            for p in paths.values():p.write_text(p.name)
            with patch.object(b,'library_edges',side_effect=lambda p:(p.name,edges[p.name])):
                got=b.recursive_libraries(['a'],paths)
            self.assertFalse(got['complete']);self.assertEqual(set(got['missing']),{'weak','up'})
            self.assertEqual(set(got['resolved']),{'a','b','self'})

    def test_isolated_source_only_real_cli_ignores_cache_and_site(self):
        import os,subprocess,sys,shutil,py_compile
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in ('tools/build_getattrlist_resource_identifier.py','tools/patch_darling_kernel.py','xsim/macho.py','xsim/__init__.py'):
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(ROOT/name,target)
            helper=root/'tools/patch_darling_kernel.py'
            original=helper.read_bytes();stat=helper.stat()
            # Timestamp-valid malicious bytecode with unchanged source metadata.
            helper.write_text("raise RuntimeError('CACHE_INJECTION')\n".ljust(len(original)))
            os.utime(helper,ns=(stat.st_atime_ns,stat.st_mtime_ns));py_compile.compile(str(helper),doraise=True)
            helper.write_bytes(original);os.utime(helper,ns=(stat.st_atime_ns,stat.st_mtime_ns))
            (root/'sitecustomize.py').write_text("raise RuntimeError('SITE_INJECTION')")
            env=dict(os.environ,PYTHONPATH=str(root))
            result=subprocess.run([sys.executable,'-I','-S',str(root/'tools/build_getattrlist_resource_identifier.py'),'--help'],env=env,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertNotIn('INJECTION',result.stderr)
            refused=subprocess.run([sys.executable,str(root/'tools/build_getattrlist_resource_identifier.py'),'--help'],capture_output=True,text=True)
            self.assertNotEqual(refused.returncode,0)
            self.assertIn('Python -I -S',refused.stderr)

    def test_bounded_elf_parser_never_executes_scanner(self):
        from unittest.mock import patch
        import sys
        with patch.object(b.subprocess,'run') as run:
            deps=b.elf_closure(sys.executable,['/lib/x86_64-linux-gnu','/usr/lib/x86_64-linux-gnu'])
            self.assertTrue(any('libc.so' in p for p in deps))
            with tempfile.TemporaryDirectory() as d:
                script=Path(d)/'scanner';script.write_text('#!/undeclared/interpreter\n')
                with self.assertRaisesRegex(ValueError,'ELF64'):b.elf_inputs(script)
            run.assert_not_called()

    def test_undeclared_or_script_elf_tool_refuses_through_build(self):
        import struct,sys
        from unittest.mock import patch
        for defect in ('script','missing_dependencies','changed_dependency'):
            with self.subTest(defect=defect),tempfile.TemporaryDirectory() as d:
                root=Path(d);seal=root/'seal';seal.mkdir();base=root/'base';base.mkdir()
                libraries={}
                for name in b.LIBRARIES:
                    install='/usr/lib/system/lib'+name+'.dylib'
                    relative=install.lstrip('/');path=seal/relative;path.parent.mkdir(parents=True,exist_ok=True)
                    command=struct.pack('<6I',13,24+len(install)+1,24,0,0,0)+install.encode()+b'\0'
                    path.write_bytes(struct.pack('<8I',0xfeedfacf,0x01000007,3,6,1,len(command),0,0)+command)
                    libraries[install]=relative
                tool=Path(sys.executable)
                if defect=='script':
                    tool=root/'scanner';tool.write_text('#!/unlisted/interpreter\n')
                deps={} if defect!='changed_dependency' else {'/unlisted/helper':'0'*64}
                m={'schema':'xsim-sealed-link-v2','base_snapshot_sha256':'pin','libraries':libraries,
                   'direct':{n:'/usr/lib/system/lib'+n+'.dylib' for n in b.LIBRARIES},
                   'files':{p:b.sha(seal/p) for p in libraries.values()},
                   'elf_search_directories':['/lib/x86_64-linux-gnu','/usr/lib/x86_64-linux-gnu'],
                   'tools':{n:{'path':str(tool),'sha256':b.sha(tool),'execution_dependencies':deps} for n in ('compiler','linker','python')}}
                with patch.object(b,'DATA',root),patch.object(b,'verify',side_effect=[{},m]),patch.object(b,'sealed_execution'),patch.object(b.subprocess,'run') as run:
                    with self.assertRaises((AssertionError,ValueError)):
                        b.build(root/'out',base,'pin','',seal,'seal-pin')
                    run.assert_not_called()
                self.assertFalse((root/'out').exists())

    def test_legacy_cli_cannot_bypass_baseline_gate(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);base=root/'base';base.mkdir()
            with patch.object(b,'DATA',root),patch.object(b.subprocess,'run') as run:
                with self.assertRaisesRegex(RuntimeError,'require sealed inputs and an empirical baseline'):
                    b.build(root/'out',base,'pin')
                run.assert_not_called()
            self.assertFalse((root/'out').exists())
