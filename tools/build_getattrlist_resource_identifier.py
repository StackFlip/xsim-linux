#!/usr/bin/env python3
"""Rebuild only filesystem.o from an authenticated complete paired snapshot."""
if not __debug__:
    raise RuntimeError('Authenticated builds require Python assertions; optimized Python is unsupported')

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
import struct
import re
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.patch_darling_kernel import set_platform
from xsim.macho import MachO
DATA=Path('/mnt/DATA/xsim-linux-cache')
BASE=DATA/'native-getattrlist-common-20261026-r1/revision-2/provider'
PIN='252b3db0759f1df9747014d0e942d255d38ef1700a98c84dc0c3d3d1e7e487c8'
def sha(p):
    with Path(p).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def verify(base,pin):
    assert sha(base/'snapshot.json')==pin
    m=json.loads((base/'snapshot.json').read_text())
    assert {str(p.relative_to(base)) for p in base.rglob('*') if p.is_file()}==set(m['files'])|{'snapshot.json'}
    for n,h in m['files'].items():
        assert not Path(n).is_absolute() and (base/n).resolve().is_relative_to(base.resolve())
        assert sha(base/n)==h,n
        assert not (base/n).stat().st_mode&0o222,n
    return m

LIBRARIES=('system_kernel','dyld','system_c','system_malloc','system_pthread','system_platform')
def library_edges(path):
    image=MachO.open(path);install=None;edges=[]
    assert struct.unpack_from('<I',image.data,12)[0]==6, 'expected dylib'
    for kind,start,size in image.commands:
        if kind in (0xd,0xc,0x80000018,0x8000001f,0x80000023):
            assert size>=24
            offset=struct.unpack_from('<I',image.data,start+8)[0]
            assert 24<=offset<size
            raw=image.data[start+offset:start+size]
            assert b'\0' in raw
            name=raw.split(b'\0',1)[0].decode()
            if kind==0xd:
                assert install is None
                install=name
            else:edges.append({'kind':hex(kind),'install_name':name})
    assert install is not None
    return install,edges


def recursive_libraries(direct,candidates):
    """Resolve cycles with explicit files, including an explicitly pinned self adapter.

    No filesystem search or weak-dependency exemption: unresolved edges are data.
    Candidate values are selected paths, never symbol-name substitutes.
    """
    pending=list(direct);resolved={};missing={}
    while pending:
        install=pending.pop(0)
        if install in resolved or install in missing:continue
        if install not in candidates:
            missing[install]=[];continue
        path=Path(candidates[install]);actual,edges=library_edges(path)
        assert actual==install,(actual,install)
        resolved[install]={'source_path':str(path),'resolved_path':str(path.resolve()),
                           'sha256':sha(path),'mode':path.stat().st_mode&0o777,'edges':edges}
        pending.extend(edge['install_name'] for edge in edges)
    for install,item in resolved.items():
        for edge in item['edges']:
            if edge['install_name'] in missing:
                missing[edge['install_name']].append({'from':install,'kind':edge['kind']})
    return {'resolved':resolved,'missing':missing,'complete':not missing}

def sealed_inputs(directory,pin,base_pin):
    """Authenticate a closed link tree; no mutable sysroot fallback.

    The manifest is independently pinned by the caller, not trusted because it
    is self-consistent. Exact old-pair reproduction is checked before compiling.
    All dylib dependency edges (including recursive reexports) must resolve.
    """
    directory=Path(directory).resolve()
    manifest=verify(directory,pin)
    assert not any(p.is_symlink() for p in directory.rglob('*'))
    assert manifest['base_snapshot_sha256']==base_pin
    assert manifest['schema']=='xsim-sealed-link-v2'
    sealed_execution(directory,manifest)
    libraries=manifest['libraries']
    assert set(manifest['direct'])==set(LIBRARIES)
    assert len(set(manifest['direct'].values()))==6
    for name in libraries.values():assert name in manifest['files']
    for install,name in libraries.items():
        assert install.startswith('/usr/lib/') and name==install.lstrip('/')
        image=MachO.open(directory/name)
        found=None
        for kind,start,size in image.commands:
            if kind in (0xd,0xc,0x80000018,0x8000001f,0x80000023):
                offset=struct.unpack_from('<I',image.data,start+8)[0]
                assert 24<=offset<size
                dep=image.data[start+offset:start+size].split(b'\0',1)[0].decode()
                if kind==0xd:found=dep
                else:assert dep in libraries,('unsealed dependency',dep)
        assert found==install,(found,install)
    for name,install in manifest['direct'].items():
        assert install=='/usr/lib/system/lib'+name+'.dylib'
        assert install in libraries
    for name in ('compiler','linker','python'):
        item=manifest['tools'][name]
        assert Path(item['path']).is_absolute()
        assert sha(item['path'])==item['sha256']
        assert item['execution_dependencies'] # explicitly pinned ELF closure
        for path,digest in item['execution_dependencies'].items():assert sha(path)==digest
        deps=subprocess.run([manifest['tools']['dependency_scanner']['path'],item['path']],capture_output=True,text=True,
                            env=manifest['environment'])
        assert deps.returncode==0 and 'not found' not in deps.stdout
        resolved=set(re.findall(r'(?:=>\s+|^\s*)(/[^\s()]+)',deps.stdout,re.M))
        assert resolved and resolved==set(item['execution_dependencies']),('ELF closure',resolved)
    assert Path(manifest['tools']['python']['path']).resolve()==Path(sys.executable).resolve()
    for name in ('tools/patch_darling_kernel.py','xsim/macho.py',
                 'tools/build_getattrlist_resource_identifier.py','native/filesystem.c'):
        assert sha(ROOT/name)==manifest['helpers'][name]
        assert str((ROOT/name).resolve()) in manifest['execution_files']
    return manifest

def sealed_command(command,directory,manifest,artifact,output):
    """Accept only the authenticated ordered command and its exact flag grammar."""
    assert command==manifest['ordered_argv'], 'unauthenticated ordered argv'
    assert manifest['object_arguments']=={arg:arg.split('/build/objects/',1)[1]
        for arg in command if '/build/objects/' in arg and arg.endswith('.o')}, 'object mapping'
    directory=Path(directory).resolve();artifact=Path(artifact).resolve()
    argv=[manifest['tools']['linker']['path']];i=1;objects=[];libs=[];seen=set()
    values={'-arch':['x86_64'],'-platform_version':['macos','11.0','11.0'],
            '-current_version':['1.0'],'-compatibility_version':['1.0'],
            '-install_name':['/usr/lib/system/libxsim_kernel.dylib']}
    while i<len(command):
        arg=command[i];i+=1
        if arg in values:
            expected=values[arg];assert command[i:i+len(expected)]==expected
            assert arg not in seen;seen.add(arg);argv.extend([arg,*expected]);i+=len(expected)
        elif arg=='-dylib':
            assert arg not in seen;seen.add(arg);argv.append(arg)
        elif arg=='-syslibroot':
            assert arg not in seen;seen.add(arg)
            assert command[i]==manifest['historical_sysroot'];i+=1
        elif arg.startswith('-L'):
            assert arg in ['-L'+manifest['historical_sysroot']+'/usr/lib/system',
                           '-L'+manifest['historical_sysroot']+'/usr/lib']
        elif arg.startswith('-l'):
            name=arg[2:];assert name in LIBRARIES
            libs.append(name)
            path=directory/manifest['libraries'][manifest['direct'][name]]
            assert path.resolve().is_relative_to(directory)
            argv.append(str(path))
        elif arg=='-o':
            assert arg not in seen;seen.add(arg);assert i<len(command)
            argv.extend(['-o',str(output)]);i+=1
        elif arg in manifest['object_arguments']:
            name=manifest['object_arguments'][arg]
            assert name in manifest['object_sha256']
            path=artifact/'build/objects'/name
            assert path.resolve().is_relative_to(artifact/'build/objects')
            objects.append(name);argv.append(str(path))
        else:raise AssertionError(('unsupported link argument',arg))
    assert objects==list(manifest['object_sha256']), 'object order'
    assert libs==list(LIBRARIES), 'direct library order'
    assert seen==set(values)|{'-dylib','-syslibroot','-o'}
    argv.extend(['-syslibroot',str(directory),'-L'+str(directory/'usr/lib/system'),'-L'+str(directory/'usr/lib')])
    return argv


def sealed_compile_flags(directory,manifest):
    directory=Path(directory).resolve()
    resource=directory/manifest['compiler_resource']
    assert resource.resolve().is_relative_to(directory)
    include=resource/'include'
    assert resource.is_relative_to(directory) and include.is_dir()
    assert all(str(include.relative_to(directory)/name) in manifest['files']
               for name in ('stddef.h','stdint.h'))
    actual={str(p.relative_to(directory)) for p in resource.rglob('*') if p.is_file()}
    expected={n for n in manifest['files'] if n.startswith(str(resource.relative_to(directory))+'/')}
    assert actual==expected, 'resource inventory'
    for name in expected:
        assert not (directory/name).is_symlink()
        assert sha(directory/name)==manifest['files'][name], ('header/resource',name)
    return ['--no-default-config','-nostdinc','-resource-dir',str(resource),
            '-isystem',str(include)]


def sealed_execution(directory,manifest):
    """Refuse ambient injection; pin runtime/header/config bytes before execution."""
    directory=Path(directory).resolve()
    expected={'PATH':'/usr/bin:/bin','LC_ALL':'C','LANG':'C',
              'HOME':str(directory/'empty-home'),'XDG_CONFIG_HOME':str(directory/'empty-home')}
    assert manifest['environment']==expected, 'unsealed environment'
    assert manifest['compiler_config_policy']=='--no-default-config', 'compiler configuration policy'
    assert (directory/'empty-home').is_dir()
    assert not list((directory/'empty-home').iterdir()), 'configuration must be empty'
    sealed_compile_flags(directory,manifest)
    records=manifest['execution_files']
    assert records, 'missing execution closure'
    for path,item in records.items():
        p=Path(path)
        assert p.is_absolute() and p.resolve()==Path(item['resolved_path'])
        assert sha(p)==item['sha256'], ('execution dependency',path)
        assert p.stat().st_mode & 0o777==item['mode'], ('execution mode',path)
        frozen=directory/item['frozen_path']
        assert frozen.resolve().is_relative_to(directory)
        assert sha(frozen)==item['sha256']
        assert item['frozen_path'] in manifest['files']
    for tool in manifest['tools'].values():
        assert tool['path'] in records
        assert set(tool['execution_dependencies']) <= set(records)
    # Python's already imported code and full stdlib inventory must be bound too.
    import sysconfig
    stdlib=Path(sysconfig.get_path('stdlib')).resolve()
    required={str(p.resolve()) for p in stdlib.rglob('*')
              if p.is_file() and '__pycache__' not in p.parts
              and 'site-packages' not in p.parts and 'dist-packages' not in p.parts}
    assert required and required<=set(records), 'Python runtime closure'
    for module in tuple(sys.modules.values()):
        filename=getattr(module,'__file__',None)
        if filename and Path(filename).is_file():
            assert str(Path(filename).resolve()) in records, ('Python module',filename)
    return expected

def inventory(base,pin):
    base=Path(base).resolve();m=verify(base,pin)
    retained=base/'received-handoff/qualification/link-inputs'
    candidates={}
    for name in LIBRARIES:
        path=retained/('lib'+name+'.dylib')
        assert str(path.relative_to(base)) in m['files']
        install,edges=library_edges(path)
        assert install=='/usr/lib/system/lib'+name+'.dylib'
        candidates[install]=path
    # The cycle is explicitly pinned to the old host output; never a mutable
    # build product, simulator image, or an export-name stand-in.
    candidates['/usr/lib/system/libxsim_kernel.dylib']=base/'libxsim_kernel.dylib'
    result=recursive_libraries([ '/usr/lib/system/lib'+n+'.dylib' for n in LIBRARIES],candidates)
    result.update(base_snapshot_sha256=pin,base=str(base),
                  baseline='not attempted: recursive inputs incomplete' if not result['complete'] else 'not attempted',
                  candidate=False,frozen_provider=False,original_image_sha256=None)
    return result

def build(out,base_root=BASE,pin=PIN,build_subdir='',sealed_root=None,sealed_pin=None):
    base_root=Path(base_root).resolve()
    artifact=(base_root/build_subdir).resolve()
    assert artifact.is_relative_to(base_root)
    out=out.resolve()
    assert out.is_relative_to(DATA) and not out.exists()
    m=verify(base_root,pin)
    sealed=None
    if sealed_root is not None or sealed_pin is not None:
        assert sealed_root is not None and sealed_pin is not None
        sealed_root=Path(sealed_root).resolve()
        sealed=sealed_inputs(sealed_root,sealed_pin,pin)
        toolchain={'toolchain':sealed['tools']}
        link_inputs={str(sealed_root/n):h for n,h in sealed['files'].items()}
    else:
        toolchain=json.loads((base_root/'host-launchd-provenance.json').read_text())
        for value in toolchain['toolchain'].values():assert sha(value['path'])==value['sha256']
        sysroot=ROOT/'.cache/darling-root/usr/libexec/darling'
        link_inputs={}
        for name in ['system_kernel','dyld','system_c','system_malloc','system_pthread','system_platform']:
            path=next(p for d in ['usr/lib/system','usr/lib'] for p in [sysroot/d/('lib'+name+'.dylib')] if p.exists())
            digest=sha(path);assert digest==toolchain['build_inputs'][str(path)]
            link_inputs[str(path)]=digest
    out.mkdir(parents=True)
    receipts=[]
    def run(argv):
        started=time.monotonic();p=subprocess.run(argv,capture_output=True,env=sealed['environment'] if sealed else None)
        receipts.append(dict(command=argv,exit_code=p.returncode,elapsed_seconds=time.monotonic()-started,stdout=p.stdout.decode(errors='replace'),stderr=p.stderr.decode(errors='replace')))
        (out/'commands.json').write_text(json.dumps(receipts,indent=2)+'\n')
        p.check_returncode()
    if sealed:
        old=json.loads((artifact/'build/adapter-build.json').read_text())
        assert sealed['ordered_argv']==old['command']
        assert sealed['object_sha256']==old['object_sha256']
        for name,digest in old['object_sha256'].items():
            assert sha(artifact/'build/objects'/name)==digest
        baseline=out/'baseline.dylib'
        run(sealed_command(old['command'],sealed_root,sealed,artifact,baseline))
        assert sha(baseline)==sha(base_root/'libxsim_kernel.dylib'),'baseline host mismatch'
        sim=out/'baseline_sim.dylib';shutil.copyfile(baseline,sim);set_platform(sim,7)
        assert sha(sim)==sha(base_root/'libxsim_kernel_sim.dylib'),'baseline simulator mismatch'
        # Detect input changes across the empirical link before any compilation.
        sealed_inputs(sealed_root,sealed_pin,pin)
    shutil.copytree(base_root,out/'rollback')
    provider=out/'provider';shutil.copytree(base_root,provider)
    for p in [provider,*provider.rglob('*')]:p.chmod(0o755 if p.is_dir() else 0o644)
    work=provider/build_subdir
    source=work/'source/native/filesystem.c';shutil.copyfile(ROOT/'native/filesystem.c',source)
    for name in ['tests/test_getattrlist_common.py','tests/getattrlist_common_fixture.c','tools/build_getattrlist_resource_identifier.py','tests/test_getattrlist_resource_identifier_build.py','tests/test_getattrlist_volume.py','tests/test_fullpath_extended.py','tests/fullpath_extended_fixture.c']:
        destination=work/'source'/name;destination.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ROOT/name,destination)
    base=json.loads((artifact/'build/adapter-build.json').read_text())
    for n in ['libxsim_kernel.dylib','libxsim_kernel_sim.dylib']:
        assert sha(artifact/n)==sha(base_root/n),n
    for n,h in base['object_sha256'].items():assert sha(artifact/'build/objects'/n)==h,n
    image=MachO.open(base_root/'libsystem_kernel.dylib');anchor=image.symbols['___linux_syscall']
    pairs=[('XSIM_VCHROOT_POINTER_DELTA','_vchroot_expand'),('XSIM_ATFD_POINTER_DELTA','_atfd'),('XSIM_UNEXPAND_POINTER_DELTA','_vchroot_unexpand'),('XSIM_GETATTRLISTAT_POINTER_DELTA','_sys_getattrlistat'),('XSIM_ERRNO_POINTER_DELTA','_errno_linux_to_bsd')]
    obj=work/'build/objects/filesystem.o'
    run([sealed['tools']['compiler']['path'] if sealed else 'clang-19',*(sealed_compile_flags(sealed_root,sealed) if sealed else []),'--target=x86_64-apple-macos11.0','-std=c11','-ffreestanding','-fPIC','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector','-DXSIM_FILEPORT_BACKEND',*[f'-D{k}={image.symbols[v]-anchor}LL' for k,v in pairs],'-c',str(source),'-o',str(obj)])
    cmd=base['command'][:]
    if not sealed:cmd[cmd.index('-o')+1]=str(provider/'libxsim_kernel.dylib')
    for i,arg in enumerate(cmd):
        if not sealed and arg.endswith('.o'):
            name=next(n for n in base['object_sha256'] if arg.endswith('/'+n))
            cmd[i]=str(work/'build/objects'/name)
    if sealed:cmd=sealed_command(cmd,sealed_root,sealed,work,provider/'libxsim_kernel.dylib')
    run(cmd)
    if sealed:sealed_inputs(sealed_root,sealed_pin,pin)
    shutil.copyfile(provider/'libxsim_kernel.dylib',provider/'libxsim_kernel_sim.dylib');set_platform(provider/'libxsim_kernel_sim.dylib',7)
    hashes={n:sha(work/'build/objects'/n) for n in base['object_sha256']}
    assert [n for n in hashes if hashes[n]!=base['object_sha256'][n]]==['filesystem.o']
    provenance=dict(command=cmd,object_sha256=hashes,changed_objects=['filesystem.o'],source_sha256=sha(source),host_sha256=sha(provider/'libxsim_kernel.dylib'),sim_sha256=sha(provider/'libxsim_kernel_sim.dylib'),base_sender_sha256=pin,base_build_sha256=sha(artifact/'build/adapter-build.json'),toolchain=toolchain['toolchain'],link_inputs=link_inputs,builder_sha256=sha(__file__),rollback=str(out/'rollback'))
    (work/'build/adapter-build.json').write_text(json.dumps(provenance,indent=2)+'\n')
    m['kind']='Complete paired composition with truthful partial attributes'
    if sealed:provenance['sealed_inputs']={'directory':str(sealed_root),'snapshot_sha256':sealed_pin,'baseline_host_sha256':sha(out/'baseline.dylib'),'baseline_sim_sha256':sha(out/'baseline_sim.dylib'),'environment':sealed['environment']}
    (work/'build/adapter-build.json').write_text(json.dumps(provenance,indent=2)+'\n')
    m['previous_sender']=dict(directory=str(base_root),snapshot_sha256=pin)
    m['receiving_prefix']=str(DATA/'ri1p')
    m['receiving_overlay']=str(out.parent/'overlay')
    m.pop('original_budget',None)
    m.setdefault('provenance',{})['resource_identifier_build']=dict(path=str(work/'build/adapter-build.json'),sha256=sha(work/'build/adapter-build.json'))
    for name in ['libxsim_kernel.dylib','libxsim_kernel_sim.dylib','source/native/filesystem.c','build/adapter-build.json','build/objects/filesystem.o']:
        location=(provider/name) if name.startswith('lib') else (work/name)
        m['provenance'][name]=dict(path=str(location),sha256=sha(location))
    # Every preexisting payload except the paired adapters and selected build/source stays exact.
    allowed={'libxsim_kernel.dylib','libxsim_kernel_sim.dylib'}
    allowed.update(str(p.relative_to(provider)) for p in (work/'source').rglob('*') if p.is_file() and sha(p)!=m['files'].get(str(p.relative_to(provider))))
    allowed.update(str((work/n).relative_to(provider)) for n in ['build/adapter-build.json','build/objects/filesystem.o'])
    for n,h in m['files'].items():
        if n not in allowed:assert sha(provider/n)==h,n
    m['files']={str(p.relative_to(provider)):sha(p) for p in sorted(provider.rglob('*')) if p.is_file() and p!=provider/'snapshot.json'}
    (provider/'snapshot.json').write_text(json.dumps(m,indent=2)+'\n')
    if sealed:
        # Preparation only: byte-identical old-pair reproduction authenticates
        # inputs, not the changed pair's relocated interpositions/routes. Until
        # an independent complete comparison exists, leave candidate writable
        # and explicitly unreceivable. Never freeze on symbol names alone.
        (provider/'snapshot.json').unlink()
        raise RuntimeError('sealed candidate is NOT frozen: independent export/bind/relocation/protocol comparison required')
    for p in [provider,*provider.rglob('*')]:p.chmod(0o555 if p.is_dir() else 0o444)
    verify(provider,sha(provider/'snapshot.json'));verify(out/'rollback',pin)
    print(json.dumps(provenance,indent=2))
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    parser.add_argument('--base',type=Path,default=BASE)
    parser.add_argument('--pin',default=PIN)
    parser.add_argument('--build-subdir',default='')
    parser.add_argument('--sealed-root',type=Path)
    parser.add_argument('--sealed-pin')
    parser.add_argument('--inventory-only',action='store_true')
    args=parser.parse_args()
    if args.inventory_only:
        assert not args.output.exists()
        args.output.write_text(json.dumps(inventory(args.base,args.pin),indent=2)+'\n')
        sys.exit(0)
    build(args.output,args.base,args.pin,args.build_subdir,args.sealed_root,args.sealed_pin)
