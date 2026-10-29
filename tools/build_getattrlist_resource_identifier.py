#!/usr/bin/env python3
"""Rebuild only filesystem.o from an authenticated complete paired snapshot."""
if not __debug__:
    raise RuntimeError('Authenticated builds require Python assertions; optimized Python is unsupported')
import sys
if __name__ == '__main__':
    if not (sys.flags.isolated and sys.flags.no_site):
        raise RuntimeError('Run the builder with Python -I -S (isolated, no site startup)')
    import _frozen_importlib_external as _bootstrap

    def _source_code(self, fullname):
        path = self.get_filename(fullname)
        return compile(self.get_data(path), path, 'exec', dont_inherit=True)
    _bootstrap.SourceFileLoader.get_code = _source_code
    def _no_sourceless(self, fullname):
        raise ImportError('sourceless bytecode is unsupported: '+fullname)
    _bootstrap.SourcelessFileLoader.get_code = _no_sourceless
    sys.path[:] = [sys._stdlib_dir, sys._stdlib_dir+'/lib-dynload']
    sys.dont_write_bytecode = True
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
import struct
import re
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.patch_darling_kernel import set_platform
from xsim.macho import MachO
DATA = Path('/mnt/DATA/xsim-linux-cache')
BASE = DATA / 'native-getattrlist-common-20261026-r1/revision-2/provider'
PIN = '252b3db0759f1df9747014d0e942d255d38ef1700a98c84dc0c3d3d1e7e487c8'

def require(condition, message):
    if not condition:
        raise AssertionError(message)

def sha(p):
    with Path(p).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def verify(base,pin):
    require(sha(base/'snapshot.json')==pin, 'required build gate refused')
    m=json.loads((base/'snapshot.json').read_text())
    require({str(p.relative_to(base)) for p in base.rglob('*') if p.is_file()}==set(m['files'])|{'snapshot.json'}, 'required build gate refused')
    for n,h in m['files'].items():
        require(not Path(n).is_absolute() and (base/n).resolve().is_relative_to(base.resolve()), 'required build gate refused')
        require(sha(base/n)==h, n)
        require(not (base/n).stat().st_mode&0o222, n)
    return m
LIBRARIES = ('system_kernel', 'dyld', 'system_c', 'system_malloc', 'system_pthread', 'system_platform')

def library_edges(path):
    image=MachO.open(path);install=None;edges=[]
    require(struct.unpack_from('<I',image.data,12)[0]==6, 'expected dylib')
    for kind,start,size in image.commands:
        if kind in (0xd,0xc,0x80000018,0x8000001f,0x80000023):
            require(size>=24, 'required build gate refused')
            offset=struct.unpack_from('<I',image.data,start+8)[0]
            require(24<=offset<size, 'required build gate refused')
            raw=image.data[start+offset:start+size]
            require(b'\0' in raw, 'required build gate refused')
            name=raw.split(b'\0',1)[0].decode()
            if kind==0xd:
                require(install is None, 'required build gate refused')
                install=name
            else:edges.append({'kind':hex(kind),'install_name':name})
    require(install is not None, 'required build gate refused')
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
        require(actual==install, (actual,install))
        resolved[install]={'source_path':str(path),'resolved_path':str(path.resolve()),
                           'sha256':sha(path),'mode':path.stat().st_mode&0o777,'edges':edges}
        pending.extend(edge['install_name'] for edge in edges)
    for install,item in resolved.items():
        for edge in item['edges']:
            if edge['install_name'] in missing:
                missing[edge['install_name']].append({'from':install,'kind':edge['kind']})
    return {'resolved':resolved,'missing':missing,'complete':not missing}

def sealed_inputs(directory, pin, base_pin):
    """Authenticate a closed link tree; no mutable sysroot fallback.

    The manifest is independently pinned by the caller, not trusted because it
    is self-consistent. Exact old-pair reproduction is checked before compiling.
    All dylib dependency edges (including recursive reexports) must resolve.
    """
    directory = Path(directory).resolve()
    manifest = verify(directory, pin)
    if not not any((p.is_symlink() for p in directory.rglob('*'))):
        raise AssertionError('required build gate refused')
    if not manifest['base_snapshot_sha256'] == base_pin:
        raise AssertionError('required build gate refused')
    if not manifest['schema'] == 'xsim-sealed-link-v2':
        raise AssertionError('required build gate refused')
    sealed_execution(directory, manifest)
    require(set(manifest['tools'])=={'compiler','linker','python'}, 'only declared ELF tools are supported')
    libraries = manifest['libraries']
    if not set(manifest['direct']) == set(LIBRARIES):
        raise AssertionError('required build gate refused')
    if not len(set(manifest['direct'].values())) == 6:
        raise AssertionError('required build gate refused')
    for name in libraries.values():
        if not name in manifest['files']:
            raise AssertionError('required build gate refused')
    for install, name in libraries.items():
        if not (install.startswith('/usr/lib/') and name == install.lstrip('/')):
            raise AssertionError('required build gate refused')
        image = MachO.open(directory / name)
        found = None
        for kind, start, size in image.commands:
            if kind in (13, 12, 2147483672, 2147483679, 2147483683):
                offset = struct.unpack_from('<I', image.data, start + 8)[0]
                if not 24 <= offset < size:
                    raise AssertionError('required build gate refused')
                dep = image.data[start + offset:start + size].split(b'\x00', 1)[0].decode()
                if kind == 13:
                    found = dep
                elif not dep in libraries:
                    raise AssertionError(('unsealed dependency', dep))
        if not found == install:
            raise AssertionError((found, install))
    for name, install in manifest['direct'].items():
        if not install == '/usr/lib/system/lib' + name + '.dylib':
            raise AssertionError('required build gate refused')
        if not install in libraries:
            raise AssertionError('required build gate refused')
    for name in ('compiler', 'linker', 'python'):
        item = manifest['tools'][name]
        if not Path(item['path']).is_absolute():
            raise AssertionError('required build gate refused')
        if not sha(item['path']) == item['sha256']:
            raise AssertionError('required build gate refused')
        dependencies = elf_closure(item['path'], manifest['elf_search_directories'])
        if not dependencies == item['execution_dependencies']:
            raise AssertionError(('ELF closure', name))
        for path, digest in dependencies.items():
            if not sha(path) == digest:
                raise AssertionError('required build gate refused')
    if not Path(manifest['tools']['python']['path']).resolve() == Path(sys.executable).resolve():
        raise AssertionError('required build gate refused')
    for name in ('tools/patch_darling_kernel.py', 'xsim/macho.py', 'tools/build_getattrlist_resource_identifier.py', 'native/filesystem.c', 'xsim/__init__.py'):
        if not sha(ROOT / name) == manifest['helpers'][name]:
            raise AssertionError('required build gate refused')
        if not str((ROOT / name).resolve()) in manifest['execution_files']:
            raise AssertionError('required build gate refused')
    return manifest

def sealed_command(command,directory,manifest,artifact,output):
    """Accept only the authenticated ordered command and its exact flag grammar."""
    require(command==manifest['ordered_argv'], 'unauthenticated ordered argv')
    require(manifest['object_arguments']=={arg:arg.split('/build/objects/',1)[1]
        for arg in command if '/build/objects/' in arg and arg.endswith('.o')}, 'object mapping')
    directory=Path(directory).resolve();artifact=Path(artifact).resolve()
    argv=[manifest['tools']['linker']['path']];i=1;objects=[];libs=[];seen=set()
    values={'-arch':['x86_64'],'-platform_version':['macos','11.0','11.0'],
            '-current_version':['1.0'],'-compatibility_version':['1.0'],
            '-install_name':['/usr/lib/system/libxsim_kernel.dylib']}
    while i<len(command):
        arg=command[i];i+=1
        if arg in values:
            expected=values[arg];require(command[i:i+len(expected)]==expected, 'required build gate refused')
            require(arg not in seen, 'required build gate refused');seen.add(arg);argv.extend([arg,*expected]);i+=len(expected)
        elif arg=='-dylib':
            require(arg not in seen, 'required build gate refused');seen.add(arg);argv.append(arg)
        elif arg=='-syslibroot':
            require(arg not in seen, 'required build gate refused');seen.add(arg)
            require(command[i]==manifest['historical_sysroot'], 'required build gate refused');i+=1
        elif arg.startswith('-L'):
            require(arg in ['-L'+manifest['historical_sysroot']+'/usr/lib/system',
                           '-L'+manifest['historical_sysroot']+'/usr/lib'], 'required build gate refused')
        elif arg.startswith('-l'):
            name=arg[2:];require(name in LIBRARIES, 'required build gate refused')
            libs.append(name)
            path=directory/manifest['libraries'][manifest['direct'][name]]
            require(path.resolve().is_relative_to(directory), 'required build gate refused')
            argv.append(str(path))
        elif arg=='-o':
            require(arg not in seen, 'required build gate refused');seen.add(arg);require(i<len(command), 'required build gate refused')
            argv.extend(['-o',str(output)]);i+=1
        elif arg in manifest['object_arguments']:
            name=manifest['object_arguments'][arg]
            require(name in manifest['object_sha256'], 'required build gate refused')
            path=artifact/'build/objects'/name
            require(path.resolve().is_relative_to(artifact/'build/objects'), 'required build gate refused')
            objects.append(name);argv.append(str(path))
        else:raise AssertionError(('unsupported link argument',arg))
    require(objects==list(manifest['object_sha256']), 'object order')
    require(libs==list(LIBRARIES), 'direct library order')
    require(seen==set(values)|{'-dylib','-syslibroot','-o'}, 'required build gate refused')
    argv.extend(['-syslibroot',str(directory),'-L'+str(directory/'usr/lib/system'),'-L'+str(directory/'usr/lib')])
    return argv

def sealed_compile_flags(directory,manifest):
    directory=Path(directory).resolve()
    resource=directory/manifest['compiler_resource']
    require(resource.resolve().is_relative_to(directory), 'required build gate refused')
    include=resource/'include'
    require(resource.is_relative_to(directory) and include.is_dir(), 'required build gate refused')
    require(all(str(include.relative_to(directory)/name) in manifest['files']
               for name in ('stddef.h','stdint.h')), 'required build gate refused')
    actual={str(p.relative_to(directory)) for p in resource.rglob('*') if p.is_file()}
    expected={n for n in manifest['files'] if n.startswith(str(resource.relative_to(directory))+'/')}
    require(actual==expected, 'resource inventory')
    for name in expected:
        require(not (directory/name).is_symlink(), 'required build gate refused')
        require(sha(directory/name)==manifest['files'][name], ('header/resource',name))
    return ['--no-default-config','-nostdinc','-resource-dir',str(resource),
            '-isystem',str(include)]

def sealed_execution(directory, manifest):
    """Refuse ambient injection; pin runtime/header/config bytes before execution."""
    directory = Path(directory).resolve()
    expected = {'PATH': '/usr/bin:/bin', 'LC_ALL': 'C', 'LANG': 'C', 'HOME': str(directory / 'empty-home'), 'XDG_CONFIG_HOME': str(directory / 'empty-home')}
    if not manifest['environment'] == expected:
        raise AssertionError('unsealed environment')
    if not manifest['compiler_config_policy'] == '--no-default-config':
        raise AssertionError('compiler configuration policy')
    if not (directory / 'empty-home').is_dir():
        raise AssertionError('required build gate refused')
    if not not list((directory / 'empty-home').iterdir()):
        raise AssertionError('configuration must be empty')
    sealed_compile_flags(directory, manifest)
    require(not Path('/etc/ld.so.preload').exists(), 'ambient loader preload unsupported')
    records = manifest['execution_files']
    if not records:
        raise AssertionError('missing execution closure')
    for path, item in records.items():
        p = Path(path)
        if not (p.is_absolute() and p.resolve() == Path(item['resolved_path'])):
            raise AssertionError('required build gate refused')
        if not sha(p) == item['sha256']:
            raise AssertionError(('execution dependency', path))
        if not p.stat().st_mode & 511 == item['mode']:
            raise AssertionError(('execution mode', path))
        frozen = directory / item['frozen_path']
        if not frozen.resolve().is_relative_to(directory):
            raise AssertionError('required build gate refused')
        if not sha(frozen) == item['sha256']:
            raise AssertionError('required build gate refused')
        if not item['frozen_path'] in manifest['files']:
            raise AssertionError('required build gate refused')
    for tool in manifest['tools'].values():
        if not tool['path'] in records:
            raise AssertionError('required build gate refused')
        if not set(tool['execution_dependencies']) <= set(records):
            raise AssertionError('required build gate refused')
    if not (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode):
        raise AssertionError('source-only isolated startup required')
    if not manifest['python_policy'] == 'isolated-no-site-source-only-v1':
        raise AssertionError('required build gate refused')
    import sysconfig
    stdlib = Path(sysconfig.get_path('stdlib')).resolve()
    required = {str(p.resolve()) for p in stdlib.rglob('*') if p.is_file() and '__pycache__' not in p.parts and ('site-packages' not in p.parts) and ('dist-packages' not in p.parts)}
    if not (required and required <= set(records)):
        raise AssertionError('Python runtime closure')
    for module in tuple(sys.modules.values()):
        filename = getattr(module, '__file__', None)
        if filename and Path(filename).is_file():
            if not str(Path(filename).resolve()) in records:
                raise AssertionError(('Python module', filename))
            if Path(filename).suffix=='.so':
                for dep,digest in elf_closure(filename,manifest['elf_search_directories']).items():
                    if dep not in records or records[dep]['sha256']!=digest:
                        raise AssertionError(('Python extension dependency',dep))
    return expected

def elf_inputs(path):
    """Read only bounded ELF64 x86_64 program headers and dynamic strings.

    Never run ldd, a script interpreter, PATH helper or the inspected image.
    The dynamic loader/system search policy is explicit experiment input.
    """
    data = Path(path).read_bytes()
    if data[:7] != b'\x7fELF\x02\x01\x01' or len(data) < 64:
        raise ValueError('expected ELF64 little endian executable: ' + str(path))
    if struct.unpack_from('<H', data, 18)[0] != 62:
        raise ValueError('ELF architecture')
    offset = struct.unpack_from('<Q', data, 32)[0]
    stride, count = struct.unpack_from('<HH', data, 54)
    if stride != 56 or offset + stride * count > len(data):
        raise ValueError('ELF header bounds')
    segments = []
    dynamic = None
    interpreter = None
    for i in range(count):
        kind, flags, off, va, pa, size, mem, align = struct.unpack_from('<II6Q', data, offset + i * stride)
        if off + size > len(data):
            raise ValueError('ELF segment bounds')
        if kind == 1:
            segments.append((va, off, size))
        if kind == 2:
            dynamic = (off, size)
        if kind == 3:
            interpreter = data[off:off + size].rstrip(b'\x00').decode()
            if not interpreter.startswith('/'):
                raise ValueError('ELF interpreter')
    if dynamic is None:
        return (interpreter, [], [])
    off, size = dynamic
    entries = []
    if size % 16:
        raise ValueError('ELF dynamic bounds')
    for cursor in range(off, off + size, 16):
        tag, value = struct.unpack_from('<qQ', data, cursor)
        if tag == 0:
            break
        entries.append((tag, value))
    else:
        raise ValueError('ELF dynamic terminator')
    strings = dict(entries).get(5)
    length = dict(entries).get(10)
    if strings is None or length is None:
        raise ValueError('ELF strings absent')
    for va, off, size in segments:
        if va <= strings and strings + length <= va + size:
            raw = data[off + strings - va:off + strings - va + length]
            break
    else:
        raise ValueError('ELF strings bounds')

    def string(index):
        end = raw.find(b'\x00', index)
        if index >= len(raw) or end < 0:
            raise ValueError('ELF string bounds')
        return raw[index:end].decode()
    return (interpreter, [string(v) for t, v in entries if t == 1], [string(v) for t, v in entries if t in (15, 29)])

def elf_closure(path, search):
    result = {}
    pending = [str(Path(path).resolve())]
    visited = set()
    while pending:
        current = pending.pop()
        if current in visited:
            continue
        visited.add(current)
        interpreter, needed, rpaths = elf_inputs(current)
        directories = []
        for entry in rpaths:
            for part in entry.split(':'):
                part = part.replace('${ORIGIN}', str(Path(current).parent)).replace('$ORIGIN', str(Path(current).parent))
                if not part.startswith('/') or '$' in part:
                    raise ValueError('unsupported ELF search path')
                directories.append(part)
        directories.extend(search)
        selected = []
        if interpreter:
            selected.append(interpreter)
        for name in needed:
            if '/' in name:
                raise ValueError('unsupported ELF dependency name')
            found = next((str(Path(d) / name) for d in directories if (Path(d) / name).is_file()), None)
            if found is None:
                raise ValueError('unresolved ELF dependency ' + name)
            selected.append(found)
        for item in selected:
            resolved = str(Path(item).resolve())
            result[resolved] = sha(resolved)
            pending.append(resolved)
    result.pop(str(Path(path).resolve()), None)
    return dict(sorted(result.items()))

def prepare_seal(directory, base, pin, subdir, corpus, corpus_pin, closure_path):
    """New empirical inputs on trusted host OS; never historical authentication."""
    import sysconfig
    directory = Path(directory).resolve()
    base = Path(base).resolve()
    corpus = Path(corpus).resolve()
    if not (directory.is_relative_to(DATA) and (not directory.exists())):
        raise AssertionError('required build gate refused')
    verify(base, pin)
    if not sha(corpus / 'snapshot.json') == corpus_pin:
        raise AssertionError('required build gate refused')
    cm = json.loads((corpus / 'snapshot.json').read_text())
    if not {str(p.relative_to(corpus)) for p in corpus.rglob('*') if p.is_file()} == set(cm['files']) | {'snapshot.json'}:
        raise AssertionError('required build gate refused')
    for n, item in cm['files'].items():
        if not (corpus / n).resolve().is_relative_to(corpus):
            raise AssertionError('required build gate refused')
        if not (sha(corpus / n) == item['sha256'] and (not (corpus / n).stat().st_mode & 146)):
            raise AssertionError('required build gate refused')
    closure = json.loads(Path(closure_path).read_text())
    if not closure['corpus_snapshot_sha256'] == corpus_pin:
        raise AssertionError('required build gate refused')
    artifact = base / subdir
    receipt = artifact / 'build/adapter-build.json'
    if not sha(receipt) == '1e999972858dcefceb6c0fe5c9b958ed33b5eaf194413d4ba810ce0e0bb468b1':
        raise AssertionError('required build gate refused')
    old = json.loads(receipt.read_text())
    if not len(old['object_sha256']) == 48:
        raise AssertionError('required build gate refused')
    directory.mkdir(parents=True)
    (directory / 'empty-home').mkdir()

    def copy(source, name):
        destination = directory / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        if not sha(source) == sha(destination):
            raise AssertionError('required build gate refused')
    libraries = {}
    origins = {}
    for install, item in closure['selected'].items():
        source = Path(item['corpus_path'])
        if not source.is_relative_to(corpus):
            raise AssertionError('required build gate refused')
        if not sha(source) == item['sha256']:
            raise AssertionError('required build gate refused')
        for alternative in closure['alternatives'][install]:
            if not alternative['sha256'] == item['sha256']:
                raise AssertionError('required build gate refused')
        libraries[install] = install.lstrip('/')
        origins[install] = item
        copy(source, libraries[install])
    for install, item in closure['direct_seed_reference']['resolved'].items():
        source = Path(item['source_path'])
        if not source.is_relative_to(base):
            raise AssertionError('required build gate refused')
        if not sha(source) == item['sha256']:
            raise AssertionError('required build gate refused')
        libraries[install] = install.lstrip('/')
        origins[install] = item
        copy(source, libraries[install])
    if not len(libraries) == 38:
        raise AssertionError('required build gate refused')
    policy = ['/lib/x86_64-linux-gnu', '/usr/lib/x86_64-linux-gnu', '/lib64', '/usr/lib64']
    provenance = json.loads((base / 'host-launchd-provenance.json').read_text())
    tools = {}
    execution = set()
    for name, key in (('compiler', 'clang-19'), ('linker', 'ld64.lld'), ('python', None)):
        path = provenance['toolchain'][key]['path'] if key else str(Path(sys.executable).resolve())
        if key:
            if not sha(path) == provenance['toolchain'][key]['sha256']:
                raise AssertionError('required build gate refused')
        deps = elf_closure(path, policy)
        tools[name] = {'path': path, 'sha256': sha(path), 'execution_dependencies': deps}
        execution.add(path)
        execution.update(deps)
    helpers = {}
    for name in ('tools/patch_darling_kernel.py', 'xsim/macho.py', 'tools/build_getattrlist_resource_identifier.py', 'native/filesystem.c', 'xsim/__init__.py'):
        helpers[name] = sha(ROOT / name)
        execution.add(str((ROOT / name).resolve()))
    stdlib = Path(sysconfig.get_path('stdlib')).resolve()
    for path in stdlib.rglob('*'):
        if path.is_file() and '__pycache__' not in path.parts and ('site-packages' not in path.parts) and ('dist-packages' not in path.parts):
            execution.add(str(path.resolve()))
    for module in tuple(sys.modules.values()):
        filename=getattr(module,'__file__',None)
        if filename and Path(filename).suffix=='.so':
            execution.update(elf_closure(filename,policy))
    loader_config=[Path('/etc/ld.so.cache'),Path('/etc/ld.so.conf')]
    loader_config.extend(sorted(Path('/etc/ld.so.conf.d').glob('*')))
    require(not Path('/etc/ld.so.preload').exists(), 'ambient loader preload unsupported')
    execution.update(str(p) for p in loader_config if p.is_file())
    records = {}
    for index, path in enumerate(sorted(execution)):
        frozen = 'execution/' + str(index)
        copy(path, frozen)
        records[path] = {'resolved_path': str(Path(path).resolve()), 'sha256': sha(path), 'mode': Path(path).stat().st_mode & 511, 'frozen_path': frozen}
    resource = Path('/usr/lib/llvm-19/lib/clang/19')
    for path in resource.rglob('*'):
        if path.is_file():
            copy(path, str(Path('resource') / path.relative_to(resource)))
    command = old['command']
    m = {'schema': 'xsim-sealed-link-v2', 'base_snapshot_sha256': pin, 'corpus_snapshot_sha256': corpus_pin, 'library_origins': origins, 'libraries': libraries, 'direct': {n: '/usr/lib/system/lib' + n + '.dylib' for n in LIBRARIES}, 'ordered_argv': command, 'historical_sysroot': command[command.index('-syslibroot') + 1], 'object_arguments': {arg: arg.split('/build/objects/', 1)[1] for arg in command if '/build/objects/' in arg and arg.endswith('.o')}, 'object_sha256': old['object_sha256'], 'tools': tools, 'elf_search_directories': policy, 'helpers': helpers, 'execution_files': records, 'compiler_resource': 'resource', 'compiler_config_policy': '--no-default-config', 'python_policy': 'isolated-no-site-source-only-v1', 'environment': {'PATH': '/usr/bin:/bin', 'LC_ALL': 'C', 'LANG': 'C', 'HOME': str(directory / 'empty-home'), 'XDG_CONFIG_HOME': str(directory / 'empty-home')}, 'limits': ['Trusted host OS, CPython frozen import bootstrap, dynamic loader and system search policy; not an OS sandbox or historical invocation proof.', 'Controller assembles pins; isolated build revalidates live host execution bytes and frozen copies before and after link.', 'Named library closure is not independent symbol/ABI compatibility proof; actual link diagnostics and whole-pair comparison remain required.']}
    m['files'] = {str(p.relative_to(directory)): sha(p) for p in sorted(directory.rglob('*')) if p.is_file()}
    (directory / 'snapshot.json').write_text(json.dumps(m, indent=2) + '\n')
    for path in [directory, *directory.rglob('*')]:
        path.chmod(365 if path.is_dir() else 292)
    print(json.dumps({'sealed_root': str(directory), 'sealed_pin': sha(directory / 'snapshot.json'), 'files': len(m['files'])}))

def inventory(base,pin):
    base=Path(base).resolve();m=verify(base,pin)
    retained=base/'received-handoff/qualification/link-inputs'
    candidates={}
    for name in LIBRARIES:
        path=retained/('lib'+name+'.dylib')
        require(str(path.relative_to(base)) in m['files'], 'required build gate refused')
        install,edges=library_edges(path)
        require(install=='/usr/lib/system/lib'+name+'.dylib', 'required build gate refused')
        candidates[install]=path
    # The cycle is explicitly pinned to the old host output; never a mutable
    # build product, simulator image, or an export-name stand-in.
    candidates['/usr/lib/system/libxsim_kernel.dylib']=base/'libxsim_kernel.dylib'
    result=recursive_libraries([ '/usr/lib/system/lib'+n+'.dylib' for n in LIBRARIES],candidates)
    result.update(base_snapshot_sha256=pin,base=str(base),
                  baseline='not attempted: recursive inputs incomplete' if not result['complete'] else 'not attempted',
                  candidate=False,frozen_provider=False,original_image_sha256=None)
    return result

def build(out, base_root=BASE, pin=PIN, build_subdir='', sealed_root=None, sealed_pin=None):
    base_root = Path(base_root).resolve()
    artifact = (base_root / build_subdir).resolve()
    if not artifact.is_relative_to(base_root):
        raise AssertionError('required build gate refused')
    out = out.resolve()
    if not (out.is_relative_to(DATA) and (not out.exists())):
        raise AssertionError('required build gate refused')
    if sealed_root is None and sealed_pin is None:
        raise RuntimeError('Legacy CLI accepted, but candidate builds require sealed inputs and an empirical baseline; use --inventory-only for inventory')
    m = verify(base_root, pin)
    sealed = None
    if sealed_root is not None or sealed_pin is not None:
        if not (sealed_root is not None and sealed_pin is not None):
            raise AssertionError('required build gate refused')
        sealed_root = Path(sealed_root).resolve()
        sealed = sealed_inputs(sealed_root, sealed_pin, pin)
        toolchain = {'toolchain': sealed['tools']}
        link_inputs = {str(sealed_root / n): h for n, h in sealed['files'].items()}
    else:
        toolchain = json.loads((base_root / 'host-launchd-provenance.json').read_text())
        for value in toolchain['toolchain'].values():
            if not sha(value['path']) == value['sha256']:
                raise AssertionError('required build gate refused')
        sysroot = ROOT / '.cache/darling-root/usr/libexec/darling'
        link_inputs = {}
        for name in ['system_kernel', 'dyld', 'system_c', 'system_malloc', 'system_pthread', 'system_platform']:
            path = next((p for d in ['usr/lib/system', 'usr/lib'] for p in [sysroot / d / ('lib' + name + '.dylib')] if p.exists()))
            digest = sha(path)
            if not digest == toolchain['build_inputs'][str(path)]:
                raise AssertionError('required build gate refused')
            link_inputs[str(path)] = digest
    out.mkdir(parents=True)
    receipts = []

    def run(argv):
        started = time.monotonic()
        p = subprocess.run(argv, capture_output=True, env=sealed['environment'] if sealed else None)
        receipts.append(dict(command=argv, exit_code=p.returncode, elapsed_seconds=time.monotonic() - started, stdout=p.stdout.decode(errors='replace'), stderr=p.stderr.decode(errors='replace')))
        (out / 'commands.json').write_text(json.dumps(receipts, indent=2) + '\n')
        p.check_returncode()
    if sealed:
        old = json.loads((artifact / 'build/adapter-build.json').read_text())
        if not sealed['ordered_argv'] == old['command']:
            raise AssertionError('required build gate refused')
        if not sealed['object_sha256'] == old['object_sha256']:
            raise AssertionError('required build gate refused')
        for name, digest in old['object_sha256'].items():
            if not sha(artifact / 'build/objects' / name) == digest:
                raise AssertionError('required build gate refused')
        baseline = out / 'baseline.dylib'
        run(sealed_command(old['command'], sealed_root, sealed, artifact, baseline))
        sim = out / 'baseline_sim.dylib'
        shutil.copyfile(baseline, sim)
        set_platform(sim, 7)
        comparison = {}
        for produced, original in ((baseline, base_root / 'libxsim_kernel.dylib'), (sim, base_root / 'libxsim_kernel_sim.dylib')):
            left = produced.read_bytes()
            right = original.read_bytes()
            differences = [i for i, (a, b) in enumerate(zip(left, right)) if a != b]
            image = MachO(left)
            regions = []
            for kind, start, size in image.commands:
                count = sum((start <= i < start + size for i in differences))
                if count:
                    regions.append({'command': hex(kind), 'offset': start, 'size': size, 'differing_bytes': count})
            comparison[produced.name] = {'sha256': sha(produced), 'expected_sha256': sha(original), 'size': len(left), 'expected_size': len(right), 'equal': left == right, 'differing_shared_bytes': len(differences), 'first_offsets': differences[:64], 'load_command_differences': regions, 'outside_load_commands': sum((i >= 32 + image.command_size for i in differences))}
        (out / 'baseline-comparison.json').write_text(json.dumps(comparison, indent=2) + '\n')
        sealed_inputs(sealed_root, sealed_pin, pin)
        verify(base_root,pin)
        if not comparison['baseline.dylib']['equal']:
            raise AssertionError('baseline host mismatch')
        if not comparison['baseline_sim.dylib']['equal']:
            raise AssertionError('baseline simulator mismatch')
        sealed_inputs(sealed_root, sealed_pin, pin)
    shutil.copytree(base_root, out / 'rollback')
    provider = out / 'provider'
    shutil.copytree(base_root, provider)
    for p in [provider, *provider.rglob('*')]:
        p.chmod(493 if p.is_dir() else 420)
    work = provider / build_subdir
    source = work / 'source/native/filesystem.c'
    shutil.copyfile(ROOT / 'native/filesystem.c', source)
    for name in ['tests/test_getattrlist_common.py', 'tests/getattrlist_common_fixture.c', 'tools/build_getattrlist_resource_identifier.py', 'tests/test_getattrlist_resource_identifier_build.py', 'tests/test_getattrlist_volume.py', 'tests/test_fullpath_extended.py', 'tests/fullpath_extended_fixture.c']:
        destination = work / 'source' / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, destination)
    base = json.loads((artifact / 'build/adapter-build.json').read_text())
    for n in ['libxsim_kernel.dylib', 'libxsim_kernel_sim.dylib']:
        if not sha(artifact / n) == sha(base_root / n):
            raise AssertionError(n)
    for n, h in base['object_sha256'].items():
        if not sha(artifact / 'build/objects' / n) == h:
            raise AssertionError(n)
    image = MachO.open(base_root / 'libsystem_kernel.dylib')
    anchor = image.symbols['___linux_syscall']
    pairs = [('XSIM_VCHROOT_POINTER_DELTA', '_vchroot_expand'), ('XSIM_ATFD_POINTER_DELTA', '_atfd'), ('XSIM_UNEXPAND_POINTER_DELTA', '_vchroot_unexpand'), ('XSIM_GETATTRLISTAT_POINTER_DELTA', '_sys_getattrlistat'), ('XSIM_ERRNO_POINTER_DELTA', '_errno_linux_to_bsd')]
    obj = work / 'build/objects/filesystem.o'
    run([sealed['tools']['compiler']['path'] if sealed else 'clang-19', *(sealed_compile_flags(sealed_root, sealed) if sealed else []), '--target=x86_64-apple-macos11.0', '-std=c11', '-ffreestanding', '-fPIC', '-O2', '-Wall', '-Wextra', '-Werror', '-fno-stack-protector', '-DXSIM_FILEPORT_BACKEND', *[f'-D{k}={image.symbols[v] - anchor}LL' for k, v in pairs], '-c', str(source), '-o', str(obj)])
    cmd = base['command'][:]
    if not sealed:
        cmd[cmd.index('-o') + 1] = str(provider / 'libxsim_kernel.dylib')
    for i, arg in enumerate(cmd):
        if not sealed and arg.endswith('.o'):
            name = next((n for n in base['object_sha256'] if arg.endswith('/' + n)))
            cmd[i] = str(work / 'build/objects' / name)
    if sealed:
        cmd = sealed_command(cmd, sealed_root, sealed, work, provider / 'libxsim_kernel.dylib')
    run(cmd)
    if sealed:
        sealed_inputs(sealed_root, sealed_pin, pin)
    shutil.copyfile(provider / 'libxsim_kernel.dylib', provider / 'libxsim_kernel_sim.dylib')
    set_platform(provider / 'libxsim_kernel_sim.dylib', 7)
    hashes = {n: sha(work / 'build/objects' / n) for n in base['object_sha256']}
    if not [n for n in hashes if hashes[n] != base['object_sha256'][n]] == ['filesystem.o']:
        raise AssertionError('required build gate refused')
    provenance = dict(command=cmd, object_sha256=hashes, changed_objects=['filesystem.o'], source_sha256=sha(source), host_sha256=sha(provider / 'libxsim_kernel.dylib'), sim_sha256=sha(provider / 'libxsim_kernel_sim.dylib'), base_sender_sha256=pin, base_build_sha256=sha(artifact / 'build/adapter-build.json'), toolchain=toolchain['toolchain'], link_inputs=link_inputs, builder_sha256=sha(__file__), rollback=str(out / 'rollback'))
    (work / 'build/adapter-build.json').write_text(json.dumps(provenance, indent=2) + '\n')
    m['kind'] = 'Complete paired composition with truthful partial attributes'
    if sealed:
        provenance['sealed_inputs'] = {'directory': str(sealed_root), 'snapshot_sha256': sealed_pin, 'baseline_host_sha256': sha(out / 'baseline.dylib'), 'baseline_sim_sha256': sha(out / 'baseline_sim.dylib'), 'environment': sealed['environment']}
    (work / 'build/adapter-build.json').write_text(json.dumps(provenance, indent=2) + '\n')
    m['previous_sender'] = dict(directory=str(base_root), snapshot_sha256=pin)
    m['receiving_prefix'] = str(DATA / 'ri1p')
    m['receiving_overlay'] = str(out.parent / 'overlay')
    m.pop('original_budget', None)
    m.setdefault('provenance', {})['resource_identifier_build'] = dict(path=str(work / 'build/adapter-build.json'), sha256=sha(work / 'build/adapter-build.json'))
    for name in ['libxsim_kernel.dylib', 'libxsim_kernel_sim.dylib', 'source/native/filesystem.c', 'build/adapter-build.json', 'build/objects/filesystem.o']:
        location = provider / name if name.startswith('lib') else work / name
        m['provenance'][name] = dict(path=str(location), sha256=sha(location))
    allowed = {'libxsim_kernel.dylib', 'libxsim_kernel_sim.dylib'}
    allowed.update((str(p.relative_to(provider)) for p in (work / 'source').rglob('*') if p.is_file() and sha(p) != m['files'].get(str(p.relative_to(provider)))))
    allowed.update((str((work / n).relative_to(provider)) for n in ['build/adapter-build.json', 'build/objects/filesystem.o']))
    for n, h in m['files'].items():
        if n not in allowed:
            if not sha(provider / n) == h:
                raise AssertionError(n)
    m['files'] = {str(p.relative_to(provider)): sha(p) for p in sorted(provider.rglob('*')) if p.is_file() and p != provider / 'snapshot.json'}
    (provider / 'snapshot.json').write_text(json.dumps(m, indent=2) + '\n')
    (provider / 'snapshot.json').unlink()
    raise RuntimeError('candidate is NOT frozen: independent export/bind/relocation/protocol comparison required')
if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path)
    parser.add_argument('--base', type=Path, default=BASE)
    parser.add_argument('--pin', default=PIN)
    parser.add_argument('--build-subdir', default='')
    parser.add_argument('--sealed-root', type=Path)
    parser.add_argument('--sealed-pin')
    parser.add_argument('--inventory-only', action='store_true')
    parser.add_argument('--prepare-seal', action='store_true')
    parser.add_argument('--verify-seal', action='store_true')
    parser.add_argument('--corpus', type=Path)
    parser.add_argument('--corpus-pin')
    parser.add_argument('--closure', type=Path)
    args = parser.parse_args()
    if args.verify_seal:
        sealed_inputs(args.sealed_root,args.sealed_pin,args.pin)
        verify(args.base,args.pin)
        print('sealed inputs and retained rollback verified; no tool executed')
        sys.exit(0)
    if args.prepare_seal:
        prepare_seal(args.output, args.base, args.pin, args.build_subdir, args.corpus, args.corpus_pin, args.closure)
        sys.exit(0)
    if args.inventory_only:
        if not not args.output.exists():
            raise AssertionError('required build gate refused')
        args.output.write_text(json.dumps(inventory(args.base, args.pin), indent=2) + '\n')
        sys.exit(0)
    build(args.output, args.base, args.pin, args.build_subdir, args.sealed_root, args.sealed_pin)
