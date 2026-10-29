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
        self.assertEqual(list(signature(b.build).parameters),['out','base_root','pin','build_subdir','sealed_root','sealed_pin','baseline_receipt','baseline_pin'])
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(AssertionError):b.build(Path(d)/'out',Path(d),'invalid','../outside')

    def test_sealed_pin_base_and_dependency_refusals(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        import struct
        install='/usr/lib/system/libsystem_kernel.dylib'
        missing='/usr/lib/system/libmissing.dylib'
        raw=struct.pack('<6I',0x8000001f,24+len(missing)+1,24,0,0,0)+missing.encode()+b'\0'
        manifest={'base_snapshot_sha256':'base','baseline_policy':'historical-basename-full-raw-pair-v1','schema':'xsim-sealed-link-v2','tools':{n:{} for n in ('compiler','linker','python')},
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
        self.check_baseline_mismatch(False)

    def test_simulator_only_mismatch_prevents_compilation_and_provider(self):
        self.check_baseline_mismatch(True)

    def check_baseline_mismatch(self, simulator_only):
        from unittest.mock import patch
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);base=root/'base';base.mkdir()
            (base/'build').mkdir();(base/'build/adapter-build.json').write_text(json.dumps({'object_sha256':{},'command':['ld','-o','/historical/libxsim_kernel.dylib']}))
            out=root/'new'
            sealed={'tools':{'linker':{'path':'/pinned/ld'}},'environment':{'PATH':'/bin'},'files':{},'ordered_argv':['ld','-o','/historical/libxsim_kernel.dylib'],'object_sha256':{}}
            def wrong_link(argv,**kwargs):
                self.assertEqual(Path(argv[argv.index('-o')+1]),out/'baseline/libxsim_kernel.dylib')
                Path(argv[argv.index('-o')+1]).write_bytes(__import__('struct').pack('<8I',0xfeedfacf,0x01000007,3,6,0,0,0,0))
                return SimpleNamespace(returncode=0,stdout=b'',stderr=b'',check_returncode=lambda:None)
            (base/'libxsim_kernel.dylib').write_bytes(__import__('struct').pack('<8I',0xfeedfacf,0x01000007,3,6,0,0,0,0) if simulator_only else b'original')
            (base/'libxsim_kernel_sim.dylib').write_bytes(b'originalsim')
            with patch.object(b,'DATA',root),patch.object(b,'verify',return_value={}),patch.object(b,'sealed_inputs',return_value=sealed),patch.object(b,'sealed_command',side_effect=lambda command, directory, manifest, artifact, output: ['ld','-o',str(output)]),patch.object(b.subprocess,'run',side_effect=wrong_link) as run:
                with self.assertRaisesRegex(AssertionError,'baseline simulator mismatch' if simulator_only else 'baseline host mismatch'):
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
                    trial.update(base_snapshot_sha256='pin',baseline_policy='historical-basename-full-raw-pair-v1',schema='xsim-sealed-link-v2',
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
                m={'baseline_policy':'historical-basename-full-raw-pair-v1','schema':'xsim-sealed-link-v2','base_snapshot_sha256':'pin','libraries':libraries,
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

    def test_raw_comparison_refuses_missing_and_malformed_tables(self):
        import struct
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'object'
            for data in (b'',struct.pack('<8I',0xfeedfacf,0x01000007,3,1,0,0,0,0),
                         struct.pack('<8I',0xfeedfacf,0x01000007,3,1,1,8,0,0)+struct.pack('<2I',2,100)):
                p.write_bytes(data)
                with self.assertRaises(AssertionError):b.raw_image(p)

    def test_independent_comparison_refuses_changed_routes_and_missing_stream(self):
        import struct
        def image(route, dyld):
            name=route.encode()+b'\0';name+=b'\0'*((-len(name))%8)
            library=struct.pack('<6I',12,24+len(name),24,0,0,0)+name
            commands=library
            if dyld:commands+=struct.pack('<12I',0x80000022,48,*([0]*10))
            end=32+len(commands)+24
            commands+=struct.pack('<6I',2,24,end,0,end,1)
            return struct.pack('<8I',0xfeedfacf,0x01000007,3,6,2+int(dyld),len(commands),0,0)+commands+b'\0'
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);base=root/'base';new=root/'new';base.mkdir();new.mkdir()
            for helper in ('libsystem_kernel.dylib','libsystem_kernel_sim.dylib'):
                (base/helper).write_bytes(b'fixed');(new/helper).write_bytes(b'fixed')
            for name in ('libxsim_kernel.dylib','libxsim_kernel_sim.dylib'):
                (base/name).write_bytes(image('/original',True))
                (new/name).write_bytes(image('/forbidden',False))
            report=b.compare_changed_pair(base,new,base,new,{'object_sha256':{}})
            self.assertFalse(report['passed'])
            self.assertTrue(any('changed install/dependency' in g for g in report['gaps']))
            self.assertTrue(any('missing bind comparison' in g for g in report['gaps']))

    def test_retained_baseline_requires_pin_command_and_full_bytes(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);base=root/'base';(base/'build').mkdir(parents=True)
            previous=root/'previous';previous.mkdir();priorseal=root/'priorseal'
            manifest={'tools':{},'files':{},'environment':{},'ordered_argv':['ld','-o','/old/libxsim_kernel.dylib'],
                      'object_sha256':{},'libraries':{},'direct':{},'library_origins':{},
                      'compiler_config_policy':'fixed','python_policy':'fixed','baseline_policy':'fixed',
                      'helpers':{n:'fixed' for n in ('native/filesystem.c','tools/patch_darling_kernel.py','xsim/macho.py','xsim/__init__.py')}}
            (base/'build/adapter-build.json').write_text(json.dumps({'command':manifest['ordered_argv'],'object_sha256':{}}))
            for name in ('libxsim_kernel.dylib','libxsim_kernel_sim.dylib'):
                (base/name).write_bytes(b'original');(previous/name).write_bytes(b'original')
            command=['ld','-o',str(previous/'libxsim_kernel.dylib')]
            commands=root/'commands.json';receipt=root/'receipt.json'
            for defect in ('pin','command','bytes'):
                commands.write_text(json.dumps([{'exit_code':0,'command':command if defect!='command' else ['wrong']}]))
                receipt.write_text(json.dumps({'sealed_root':str(priorseal),'sealed_pin':'fixed',
                    'baseline_root':str(previous),'commands_path':str(commands),'commands_sha256':b.sha(commands)}))
                if defect=='bytes':(previous/'libxsim_kernel_sim.dylib').write_bytes(b'changed')
                with patch.object(b,'DATA',root),patch.object(b,'sealed_inputs',return_value=manifest),patch.object(b,'verify',return_value=manifest),patch.object(b,'sealed_command',return_value=command),patch.object(b.subprocess,'run') as run:
                    with self.assertRaisesRegex(AssertionError,{'pin':'receipt pin','command':'executed command','bytes':'raw baseline mismatch'}[defect]):
                        b.build(root/('out-'+defect),base,'base','',root/'seal','seal',receipt,'bad' if defect=='pin' else b.sha(receipt))
                    run.assert_not_called()
                self.assertFalse((root/('out-'+defect)/'provider').exists())

    def test_independent_export_trie_flags_route_and_bounds(self):
        # Root -> _a at offset 6; terminal flags=0, address=16, no children.
        data=b'\x00\x01_a\x00\x06\x02\x00\x10\x00'
        got=b.raw_exports({'dyld':{'export':data.hex()}})
        self.assertEqual(got,{'_a':{'flags':0,'address':16}})
        for bad in (data[:-1],b'\x00\x01_a\x00\x00',b'\x80'*11):
            with self.assertRaises(AssertionError):b.raw_exports({'dyld':{'export':bad.hex()}})
        with self.assertRaisesRegex(AssertionError,'missing export'):b.raw_exports({'dyld':{}})
