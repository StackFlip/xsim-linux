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
    require(manifest.get('baseline_policy') == 'historical-basename-full-raw-pair-v1', 'baseline source policy')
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
    m = {'schema': 'xsim-sealed-link-v2', 'base_snapshot_sha256': pin, 'corpus_snapshot_sha256': corpus_pin, 'library_origins': origins, 'libraries': libraries, 'direct': {n: '/usr/lib/system/lib' + n + '.dylib' for n in LIBRARIES}, 'ordered_argv': command, 'historical_sysroot': command[command.index('-syslibroot') + 1], 'object_arguments': {arg: arg.split('/build/objects/', 1)[1] for arg in command if '/build/objects/' in arg and arg.endswith('.o')}, 'object_sha256': old['object_sha256'], 'tools': tools, 'elf_search_directories': policy, 'helpers': helpers, 'execution_files': records, 'compiler_resource': 'resource', 'compiler_config_policy': '--no-default-config', 'python_policy': 'isolated-no-site-source-only-v1', 'baseline_policy': 'historical-basename-full-raw-pair-v1', 'environment': {'PATH': '/usr/bin:/bin', 'LC_ALL': 'C', 'LANG': 'C', 'HOME': str(directory / 'empty-home'), 'XDG_CONFIG_HOME': str(directory / 'empty-home')}, 'limits': ['Trusted host OS, CPython frozen import bootstrap, dynamic loader and system search policy; not an OS sandbox or historical invocation proof.', 'Controller assembles pins; isolated build revalidates live host execution bytes and frozen copies before and after link.', 'Named library closure is not independent symbol/ABI compatibility proof; actual link diagnostics and whole-pair comparison remain required.']}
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

def raw_image(path):
    """Independent bounded x86_64 table reader; no candidate-generated assertions."""
    data = Path(path).read_bytes()
    def take(offset, size):
        require(0 <= offset <= len(data) and 0 <= size <= len(data)-offset, 'raw table bounds')
        return data[offset:offset+size]
    def unpack(fmt, offset):
        return struct.unpack(fmt, take(offset, struct.calcsize(fmt)))
    require(unpack('<I', 0)[0] == 0xfeedfacf and unpack('<I', 4)[0] == 0x1000007, 'raw architecture')
    count, size = unpack('<II', 16); end = 32+size; take(32, size)
    result = {'sha256': sha(path), 'sections': [], 'symbols': [], 'commands': [], 'dyld': {}, 'libraries': []}
    cursor = 32; symtab = None
    for _ in range(count):
        kind, length = unpack('<II', cursor)
        require(length >= 8 and cursor+length <= end, 'raw command bounds')
        payload = take(cursor, length)
        result['commands'].append({'kind': kind, 'bytes': payload.hex()})
        if kind == 0x19:
            require(length >= 72, 'raw segment bounds')
            nsects = unpack('<I', cursor+64)[0]
            require(72+80*nsects == length, 'raw section count')
            for index in range(nsects):
                at = cursor+72+80*index
                sect, seg, address, span, offset, align, reloc, nreloc, flags, r1, r2, r3 = unpack('<16s16sQQ8I', at)
                zero = flags & 255 in (1, 12, 18)
                body = b'' if zero else take(offset, span)
                relocs = []
                for j in range(nreloc):
                    where, bits = unpack('<iI', reloc+j*8)
                    require(where >= 0 and where+(1 << ((bits >> 25) & 3)) <= span, 'raw relocation bounds')
                    relocs.append({'offset': where, 'symbol': bits & 0xffffff, 'pcrel': (bits >> 24) & 1,
                                   'width': 1 << ((bits >> 25) & 3), 'external': (bits >> 27) & 1, 'type': bits >> 28})
                result['sections'].append({'section': sect.rstrip(b'\0').decode(), 'segment': seg.rstrip(b'\0').decode(),
                    'address': address, 'size': span, 'offset': offset, 'flags': flags, 'reserved': [r1,r2,r3],
                    'align': align, 'sha256': hashlib.sha256(body).hexdigest(), 'relocations': relocs})
        elif kind == 2:
            symtab = unpack('<4I', cursor+8)
        elif kind in (0xc, 0xd, 0x80000018, 0x8000001f, 0x80000023):
            off = unpack('<I', cursor+8)[0]
            require(24 <= off < length and b'\0' in payload[off:], 'raw dylib name')
            result['libraries'].append([kind, payload[off:].split(b'\0')[0].decode(), payload[12:24].hex()])
        elif kind in (0x22, 0x80000022):
            values = unpack('<10I', cursor+8)
            for name, off, span in zip(('rebase','bind','weak','lazy','export'), values[::2], values[1::2]):
                result['dyld'][name] = take(off, span).hex()
        cursor += length
    require(cursor == end and symtab is not None, 'raw complete command/symbol tables')
    offset, count, strings, span = symtab; names = take(strings, span)
    for i in range(count):
        index, kind, section, desc, value = unpack('<IBBHQ', offset+16*i)
        require(index < len(names) and b'\0' in names[index:], 'raw symbol bounds')
        result['symbols'].append({'name': names[index:].split(b'\0')[0].decode(), 'kind':kind, 'section':section, 'desc':desc, 'value':value})
    return result


def raw_exports(image):
    """Decode every export-trie terminal, including reexports and resolvers."""
    require('export' in image['dyld'], 'missing export stream')
    data=bytes.fromhex(image['dyld']['export']);exports={}
    def uleb(at):
        value=0
        for shift in range(0,70,7):
            require(at < len(data), 'export ULEB bounds')
            byte=data[at];at+=1;value|=(byte&127)<<shift
            if not byte&128:return value,at
        raise AssertionError('export ULEB overflow')
    def string(at, end):
        stop=data.find(b'\0',at,end)
        require(stop>=at,'export string bounds')
        return data[at:stop].decode(),stop+1
    def walk(at,prefix,active):
        require(at not in active and len(active)<512,'export trie cycle/depth')
        active=active|{at};size,cursor=uleb(at);end=cursor+size
        require(end<len(data),'export terminal bounds')
        if size:
            flags,cursor=uleb(cursor);record={'flags':flags}
            if flags&8:
                record['ordinal'],cursor=uleb(cursor);record['import'],cursor=string(cursor,end)
            else:
                record['address'],cursor=uleb(cursor)
                if flags&16:record['resolver'],cursor=uleb(cursor)
            require(cursor==end and prefix not in exports,'export terminal coverage/duplicate')
            exports[prefix]=record
        count=data[end];cursor=end+1
        for _ in range(count):
            label,cursor=string(cursor,len(data));child,cursor=uleb(cursor)
            require(bool(label),'empty export edge');walk(child,prefix+label,active)
    if data:walk(0,'',set())
    return exports


def mapped_identity(image, atoms, value):
    """An address identity includes its object, section, atom and byte offset."""
    found=[a for a in atoms if a['address']<=value<a['address']+a['size']]
    if len(found)==1:
        a=found[0];return [a['key'],value-a['address']]
    ends=[a for a in atoms if a['address']==value and a['size']==0]
    if len(ends)==1:return [ends[0]['key'],0]
    # Coalesced strings do not retain their input symbol names in lld's map.
    strings=[s for s in image['sections'] if s['section']=='__cstring' and s['address']<=value<s['address']+s['size']]
    require(len(strings)==1,'unmapped reference '+hex(value))
    return [['coalesced cstring',strings[0]['sha256']],value-strings[0]['address']]


def image_layout(path, image, atoms):
    """Bound every file region, decode layout records, and retain exact padding.

    Section bodies are accounted separately by the atom, pointer and unwind
    comparators. No arbitrary metadata region is excluded from this ledger.
    """
    data=path.read_bytes();regions=[];segments=[];records=[]
    def read(fmt,at):
        size=struct.calcsize(fmt);require(0<=at and at+size<=len(data),'layout read bounds')
        return struct.unpack_from(fmt,data,at)
    def region(at,size,kind):
        require(0<=at<=len(data) and 0<=size<=len(data)-at,'layout extent '+kind)
        if size:regions.append([at,at+size,kind])
    def identity(value):return mapped_identity(image,atoms,value)
    end=32+read('<I',20)[0];region(0,end,'header and commands')
    require(read('<4I',0)==(0xfeedfacf,0x1000007,3,6),'dylib header ABI')
    require(read('<I',28)[0]==0,'reserved header field')
    records.append(['header flags',read('<I',24)[0]])
    for c in image['commands']:
        kind=c['kind'];raw=bytes.fromhex(c['bytes'])
        if kind==0x19:
            _,length,name,vm,vs,off,size,maxp,initp,ns,flags=struct.unpack_from('<II16s4Q4I',raw)
            require(off+size<=len(data) and size<=vs,'segment extent')
            require(vm%4096==off%4096,'segment page congruence')
            segment=dict(name=name.rstrip(b'\0').decode(),address=vm,size=vs,offset=off,file_size=size)
            segments.append(segment);records.append(['segment',segment['name'],maxp,initp,flags])
        elif kind==2:
            _,_,off,count,strings,size=struct.unpack('<6I',raw)
            region(off,count*16,'nlist');region(strings,size,'string table')
            names=data[strings:strings+size];used=bytearray(size)
            require(names[:2]==b' \0','lld string sentinel');used[:2]=b'\1\1'
            for i,s in enumerate(image['symbols']):
                index=read('<I',off+16*i)[0];stop=names.find(b'\0',index)
                require(stop>=index,'string terminator');used[index:stop+1]=b'\1'*(stop+1-index)
                value=s['value']
                if s['kind']&0xe==0xe:
                    require(0<s['section']<=len(image['sections']),'nlist section')
                    value=identity(value)
                elif s['kind']&0xe==0:
                    require(value==0,'undefined symbol nonzero')
                else:require(s['kind']&0xe==2,'unknown nlist kind')
                records.append(['symbol',s['name'],s['kind'],s['section'],s['desc'],value])
            require(all(u or byte==0 for u,byte in zip(used,names)),'unreferenced nonzero string bytes')
        elif kind==0xb:
            values=struct.unpack('<20I',raw)
            require(not any(values[8:14]) and not any(values[16:]),'unsupported dynamic symbol tables')
            off,count=values[14:16];region(off,count*4,'indirect table')
            require(values[2]==0 and values[3]==values[4] and values[4]+values[5]==values[6] and values[6]+values[7]==len(image['symbols']),'symbol partitions')
            records.append(['symbol partitions validated'])
            indexes=read('<'+str(count)+'I',off)
            records.append(['indirect',[i if i&0xc0000000 else [image['symbols'][i][k] for k in ('name','kind','desc')] for i in indexes]])
        elif kind in (0x22,0x80000022):
            for name,off,size in zip(('rebase','bind','weak','lazy','export'),struct.unpack('<10I',raw[8:])[::2],struct.unpack('<10I',raw[8:])[1::2]):
                region(off,size,name)
        elif kind in (0x26,0x29):
            _,_,off,size=struct.unpack('<4I',raw);region(off,size,'function starts' if kind==0x26 else 'data in code')
            body=data[off:off+size]
            if kind==0x26:
                at=0;value=0;starts=[]
                while at<len(body):
                    delta,at=read_leb(body,at)
                    if delta==0:break
                    value+=delta;starts.append(identity(value))
                require(not any(body[at:]),'function starts padding');records.append(['function starts',starts])
            else:
                require(size%8==0,'data-in-code stride')
                records.append(['data in code',[[identity(a),n,k] for a,n,k in struct.iter_unpack('<IHH',body)]])
        elif kind==0x1b:
            require(len(raw)==24,'UUID width')
        else:
            require(kind in (0xc,0xd,0x32),'unknown load command '+hex(kind));records.append(['fixed command',raw.hex()])
    for s in image['sections']:
        matches=[g for g in segments if g['name']==s['segment'] and g['address']<=s['address'] and s['address']+s['size']<=g['address']+g['size']]
        require(len(matches)==1,'section VM containment');g=matches[0]
        require(s['address']%(1<<s['align'])==0,'section alignment')
        require(not s['relocations'],'output relocation tables unsupported')
        records.append(['section',s['segment'],s['section'],s['flags'],s['align'],s['reserved']])
        if s['flags']&255 not in (1,12,18):
            require(s['offset']-g['offset']==s['address']-g['address'] and s['offset']+s['size']<=g['offset']+g['file_size'],'section file containment')
            region(s['offset'],s['size'],s['segment']+'/'+s['section'])
    regions.sort();require(all(a[1]<=b[0] for a,b in zip(regions,regions[1:])),'overlapping file regions')
    padding=[];at=0
    for start,stop,kind in regions+[[len(data),len(data),'end']]:
        if at<start:
            require(not any(data[at:start]),'nonzero unexplained image padding '+hex(at))
            padding.append([at,start,'zero'])
        at=stop
    return dict(records=records,segments=segments,regions=regions,padding=padding,size=len(data))


def read_leb(data, at, signed=False):
    value=0
    for shift in range(0,70,7):
        require(at<len(data),'LEB bounds');byte=data[at];at+=1;value|=(byte&127)<<shift
        if not byte&128:
            if signed and byte&64:value-=1<<(shift+7)
            return value,at
    raise AssertionError('LEB overflow')


def dyld_records(path,image,atoms,segments):
    """Decode classic rebase/bind streams including every lazy-program reset."""
    body=path.read_bytes();out={}
    for name in ('rebase','bind','weak','lazy'):
        data=bytes.fromhex(image['dyld'][name]);at=0;seg=None;offset=0;typ=1;ordinal=0;symbol=None;flags=0;addend=0;records=[]
        def emit():
            require(typ==1 and seg is not None and seg<len(segments),'dyld pointer state')
            g=segments[seg];require(0<=offset and offset+8<=g['file_size'],'dyld site extent')
            site=g['address']+offset;file=g['offset']+offset
            route=mapped_identity(image,atoms,site)
            if name=='rebase':target=mapped_identity(image,atoms,struct.unpack_from('<Q',body,file)[0])
            else:
                require(symbol is not None and -3<=ordinal<=len([x for x in image['libraries'] if x[0]!=0xd]),'dyld import route')
                target=[ordinal,symbol,flags,addend]
            records.append([route,target])
        while at<len(data):
            byte=data[at];at+=1;op=byte&240;imm=byte&15
            if op==0:
                if name=='lazy':seg=None;offset=0;typ=1;ordinal=0;symbol=None;flags=0;addend=0;continue
                require(not any(data[at:]),'dyld DONE residual');break
            if name=='rebase':
                if op==0x10:typ=imm
                elif op==0x20:seg=imm;offset,at=read_leb(data,at)
                elif op==0x30:n,at=read_leb(data,at);offset+=n
                elif op==0x40:offset+=imm*8
                elif op in (0x50,0x60):
                    n=imm
                    if op==0x60:n,at=read_leb(data,at)
                    require(n<=len(body)//8,'rebase count')
                    for _ in range(n):emit();offset+=8
                elif op==0x70:emit();n,at=read_leb(data,at);offset+=8+n
                elif op==0x80:
                    n,at=read_leb(data,at);skip,at=read_leb(data,at);require(n<=len(body)//8,'rebase count')
                    for _ in range(n):emit();offset+=8+skip
                else:raise AssertionError('unknown rebase opcode')
            else:
                if op==0x10:ordinal=imm
                elif op==0x20:ordinal,at=read_leb(data,at)
                elif op==0x30:ordinal=imm-16 if imm else 0
                elif op==0x40:
                    stop=data.find(b'\0',at);require(stop>=at,'bind symbol bounds');symbol=data[at:stop].decode();at=stop+1;flags=imm
                elif op==0x50:typ=imm
                elif op==0x60:addend,at=read_leb(data,at,True)
                elif op==0x70:seg=imm;offset,at=read_leb(data,at)
                elif op==0x80:n,at=read_leb(data,at);offset+=n
                elif op==0x90:emit();offset+=8
                elif op==0xa0:emit();n,at=read_leb(data,at);offset+=8+n
                elif op==0xb0:emit();offset+=8+imm*8
                elif op==0xc0:
                    n,at=read_leb(data,at);skip,at=read_leb(data,at);require(n<=len(body)//8,'bind count')
                    for _ in range(n):emit();offset+=8+skip
                else:raise AssertionError('unknown bind opcode')
        out[name]=records
    exports=raw_exports(image)
    for record in exports.values():
        for field in ('address','resolver'):
            if field in record:record[field]=mapped_identity(image,atoms,record[field])
    out['exports']=exports
    return out


def whole_image_comparison(base_root, provider, artifact, work, old, maps, pins):
    report=mapped_relocation_comparison(base_root,provider,artifact,work,old,*maps,pins,True)
    require(report['atom_comparison_passed'],'held atom comparison')
    sides=[]
    for root,mp,pin in zip((base_root,provider),maps,pins):
        path=root/'libxsim_kernel.dylib';image=raw_image(path)
        atoms=qualified_map(mp,image,old['object_sha256'],pin)
        layout=image_layout(path,image,atoms)
        sides.append(dict(layout=layout,dyld=dyld_records(path,image,atoms,layout['segments']),
                          pointers=mapped_pointer_sections(path,image,atoms),unwind=compact_unwind_records(path,image,atoms),
                          coverage=section_coverage(path,image,atoms,[(artifact if root==base_root else work)/'build/objects'/n for n in old['object_sha256']])))
    report['whole_image']=sides
    def stable(records):
        output=[]
        def filesystem(value):
            return isinstance(value,list) and bool(value) and (value[0]=='filesystem.o' or any(filesystem(v) for v in value))
        for r in records:
            if r[0]=='symbol' and filesystem(r[-1]):
                # Only local defined filesystem symbols may be added by the repair.
                if not r[2]&1:continue
            if r[0]=='function starts':r=[r[0],[v for v in r[1] if not filesystem(v)]]
            if r[0]=='data in code':r=[r[0],[v for v in r[1] if not filesystem(v)]]
            output.append(r)
        return output
    require(stable(sides[0]['layout']['records'])==stable(sides[1]['layout']['records']),'layout record mismatch')
    for kind in ('dyld','pointers','unwind'):
        require(sides[0][kind]==sides[1][kind],kind+' record mismatch')
    for e in report['accepted']:
        for f in e.get('fields',[]):
            if 'import_symbol' in f:
                site=[e['atom']['key'],f['relocation']['offset']]
                # Input section offset must be translated relative to this atom.
                obj=raw_image(artifact/'build/objects'/e['atom']['object'])
                anchor=next(s for s in obj['symbols'] if s['name']==e['atom']['name'] and s['section'])
                sec=obj['sections'][anchor['section']-1]
                site[1]-=anchor['value']-sec['address']
                for side in sides:
                    matches=[r for stream in ('bind','weak','lazy') for r in side['dyld'][stream] if r[0]==site]
                    require(len(matches)==1 and matches[0][1][1]==f['import_symbol'],'zero relocation import route mismatch')
    return report


def diagnostic_link_map(command, expected_command, environment, expected_image, output):
    """Only output directory and a map sidecar may differ from the qualified link.

    A map is evidence only after the complete linked image reproduces. The caller
    authenticates the sealed inputs and expected command before this operation.
    No compile, provider replacement or snapshot creation occurs here.
    """
    require(command == expected_command, 'diagnostic executed command substitution')
    require(command.count('-o') == 1 and '-map' not in command, 'diagnostic link grammar')
    require(output.name == Path(command[command.index('-o')+1]).name, 'diagnostic basename')
    require(not output.parent.exists(), 'diagnostic output must be new')
    output.parent.mkdir(parents=True)
    argv = command[:]
    argv[argv.index('-o')+1] = str(output)
    map_path = output.with_suffix('.map')
    argv.extend(['-map', str(map_path)])
    started = time.monotonic()
    process = subprocess.run(argv, env=environment, capture_output=True)
    receipt = dict(command=argv, original_command=command, exit_code=process.returncode,
        elapsed_seconds=time.monotonic()-started, stdout=process.stdout.decode(errors='replace'),
        stderr=process.stderr.decode(errors='replace'), expected_image_sha256=sha(expected_image),
        output_sha256=sha(output) if output.exists() else None, map_qualified=False)
    receipt['map_qualified'] = process.returncode == 0 and receipt['output_sha256'] == receipt['expected_image_sha256'] and map_path.is_file()
    if map_path.is_file(): receipt['map_sha256'] = sha(map_path)
    (output.parent/'diagnostic-receipt.json').write_text(json.dumps(receipt, indent=2)+'\n')
    require(receipt['map_qualified'], 'diagnostic map changed complete output or link failed; mapping unusable')
    return receipt


def qualified_map(path, image, objects, receipt_pin):
    """Read lld's map only when its adjacent whole-output receipt qualifies it."""
    receipt_path=path.parent/'diagnostic-receipt.json'
    require(receipt_pin and sha(receipt_path)==receipt_pin,'diagnostic receipt pin')
    receipt=json.loads(receipt_path.read_text())
    require(receipt['map_qualified'] and receipt['exit_code']==0, 'unqualified map')
    require(receipt['map_sha256']==sha(path), 'map digest')
    require(receipt['output_sha256']==receipt['expected_image_sha256']==image['sha256'], 'map image identity')
    return parse_link_map(path.read_text(), image, objects)


def parse_link_map(text, image, objects):
    files={};atoms=[];sections=[];mode=None
    for line in text.splitlines():
        if line.startswith('# Object files:'):mode='files';continue
        if line.startswith('# Sections:'):mode='sections';continue
        if line.startswith('# Symbols:'):mode='symbols';continue
        if line.startswith('#') or not line:continue
        if mode=='files':
            m=re.fullmatch(r'\[\s*(\d+)\] (.+)',line)
            require(m is not None,'map object syntax');idx=int(m[1]);require(idx not in files,'map duplicate object')
            files[idx]=m[2]
        elif mode=='sections':
            m=re.fullmatch(r'0x([0-9A-Fa-f]+)\s+0x([0-9A-Fa-f]+)\s+(\S+)\s+(\S+)',line)
            require(m is not None,'map section syntax')
            sections.append((int(m[1],16),int(m[2],16),m[3],m[4]))
        elif mode=='symbols':
            m=re.fullmatch(r'0x([0-9A-Fa-f]+)\s+0x([0-9A-Fa-f]+)\s+\[\s*(\d+)\] (.+)',line)
            require(m is not None,'map atom syntax');addr,size,idx=int(m[1],16),int(m[2],16),int(m[3])
            require(idx in files,'map missing object')
            matches=[sec for sec in image['sections'] if sec['address']<=addr<sec['address']+sec['size'] and addr+size<=sec['address']+sec['size']]
            require(len(matches)==1,'map atom section bounds');sec=matches[0]
            file=files[idx];name=file.split('/build/objects/',1)[-1] if '/build/objects/' in file else file.rsplit('/',1)[-1]
            if file.endswith('.o'):require(name in objects,'map undeclared object')
            key=(name,sec['segment'],sec['section'],m[4])
            atoms.append(dict(key=list(key),address=addr,size=size,object_index=idx,name=m[4],object=name,
                section=sec['section'],segment=sec['segment'],file_offset=None if sec['flags']&255 in (1,12,18) else sec['offset']+addr-sec['address']))
        else:raise AssertionError('map unknown block')
    require(sections==[(s['address'],s['size'],s['segment'],s['section']) for s in image['sections']], 'map section inventory')
    for sec in image['sections']:
        spans=sorted((a['address'],a['address']+a['size']) for a in atoms if a['size'] and (a['segment'],a['section'])==(sec['segment'],sec['section']))
        require(all(a[1]<=b[0] for a,b in zip(spans,spans[1:])), 'map overlapping atom bounds')
    return atoms


def exact_platform_pair(host, simulator):
    """Independently account for every byte in the authored platform transform."""
    data=host.read_bytes();actual=simulator.read_bytes();image=raw_image(host)
    commands=[bytes.fromhex(c['bytes']) for c in image['commands'] if c['kind'] not in (0x24,0x25,0x2f,0x30,0x32)]
    content=b''.join(commands)+struct.pack('<6I',0x32,24,7,0x0d0000,0x0d0000,0)
    old_size=struct.unpack_from('<I',data,20)[0];extent=max(old_size,len(content))
    require(len(data)>=32+extent,'platform command bounds')
    require(len(content)<=old_size or not any(data[32+old_size:32+len(content)]),'platform expansion padding')
    expected=bytearray(data);expected[32:32+extent]=content.ljust(extent,b'\0')
    struct.pack_into('<II',expected,16,len(commands)+1,len(content))
    require(bytes(expected)==actual,'simulator differs from exact platform transformation')
    return dict(host_sha256=sha(host),sim_sha256=sha(simulator),command_extent=extent,body_sha256=hashlib.sha256(data[32+extent:]).hexdigest())


def mapped_relocation_comparison(base_root, provider, artifact, work, old, old_map, new_map, receipt_pins, audit_all_fields=False):
    """Compare original object-qualified atoms; an unknown byte stays held.

    The reproduced baseline identifies the old link. Relocation fields are
    accepted only when their concrete destination has the same qualified atom
    identity and offset in the new link. Object records supply field bounds;
    untouched residual bytes must match. This supplements, never erases, the
    legacy comparator's unresolved records.
    """
    left=raw_image(base_root/'libxsim_kernel.dylib');right=raw_image(provider/'libxsim_kernel.dylib')
    require(len(receipt_pins)==2,'two diagnostic receipt pins required')
    la=qualified_map(old_map,left,old['object_sha256'],receipt_pins[0]);ra=qualified_map(new_map,right,old['object_sha256'],receipt_pins[1])
    lb=(base_root/'libxsim_kernel.dylib').read_bytes();rb=(provider/'libxsim_kernel.dylib').read_bytes()
    report=dict(schema='xsim-mapped-atoms-v1',old_image=left['sha256'],new_image=right['sha256'],
                maps=[sha(old_map),sha(new_map)],accepted=[],held=[],atom_comparison_passed=False,complete_pair_passed=False)
    def identity(atoms,value):
        matches=[a for a in atoms if a['address']<=value<a['address']+a['size']]
        require(len(matches)==1, 'target has no unique bounded map atom: '+hex(value))
        a=matches[0];return a['key'],value-a['address']
    def counterpart(atom):
        matches=[a for a in ra if a['key']==atom['key'] and a['size']==atom['size']]
        require(len(matches)==1, 'new atom absent/ambiguous or resized')
        return matches[0]
    for name,digest in old['object_sha256'].items():
        if name=='filesystem.o':continue
        before=artifact/'build/objects'/name;after=work/'build/objects'/name
        require(sha(before)==sha(after)==digest,'mapped unrelated object pin')
        obj=raw_image(before);ob=before.read_bytes()
        for atom in [a for a in la if a['object']==name and a['size'] and a['file_offset'] is not None and a['section'] not in ('__cstring',)]:
            entry=dict(atom=atom,object_sha256=digest,old_image=left['sha256'],new_image=right['sha256'])
            try:
                other=counterpart(atom);entry['new_atom']=other
                x=lb[atom['file_offset']:atom['file_offset']+atom['size']];y=rb[other['file_offset']:other['file_offset']+other['size']]
                require(len(x)==len(y)==atom['size'],'linked atom extent')
                if audit_all_fields and atom['section']=='__eh_frame':
                    require(x==y,'changed input-qualified eh_frame bytes')
                    entry['class']='exact eh_frame; incoming references checked by frame parser'
                    report['accepted'].append(entry);continue
                if x==y and not audit_all_fields:
                    entry['class']='identical bounded atom';report['accepted'].append(entry);continue
                anchors=[s for s in obj['symbols'] if s['name']==atom['name'] and s['kind']&0xe==0xe and s['section'] and obj['sections'][s['section']-1]['section']==atom['section']]
                require(len(anchors)==1,'input atom absent/ambiguous')
                anchor=anchors[0];sec=obj['sections'][anchor['section']-1];start=anchor['value']-sec['address']
                require(0<=start and start+atom['size']<=sec['size'],'input atom bounds')
                relocs=[r for r in sec['relocations'] if start<=r['offset']<start+atom['size']]
                patched=bytearray(y);fields=[];occupied=set()
                paired=set()
                for r in relocs:
                    off=r['offset']-start;w=r['width'];typ=r['type']
                    if id(r) in paired:continue
                    require(off+w<=len(x),'relocation crosses atom')
                    require(not occupied.intersection(range(off,off+w)),'overlapping relocation fields')
                    occupied.update(range(off,off+w))
                    if x[off:off+w]==y[off:off+w] and not audit_all_fields:continue
                    if typ==5:
                        matches=[v for v in relocs if v is not r and v['offset']==r['offset'] and v['type']==0 and v['width']==w]
                        require(len(matches)==1 and r['external'] and matches[0]['external'],'subtractor pair')
                        pair=matches[0];paired.add(id(pair));destinations=[]
                        for symbol in (r['symbol'],pair['symbol']):
                            sym=obj['symbols'][symbol]
                            aa=[a for a in la if a['object']==name and a['name']==sym['name']]
                            bb=[a for a in ra if a['object']==name and a['name']==sym['name']]
                            require(len(aa)==len(bb)==1,'subtractor symbol mapping')
                            destinations.append([aa[0]['address'],bb[0]['address']])
                        addend=int.from_bytes(ob[sec['offset']+r['offset']:sec['offset']+r['offset']+w],'little',signed=True)
                        for body,idx in ((x,0),(y,1)):
                            expected=destinations[1][idx]-destinations[0][idx]+addend
                            require(int.from_bytes(body[off:off+w],'little',signed=True)==expected,'subtractor destination mismatch')
                        fields.append(dict(relocation=r,paired_relocation=pair,targets=destinations,addend=addend));patched[off:off+w]=x[off:off+w];continue
                    require(typ in (0,1,2,3,4,6,7,8,9),'relocation requires distinct paired semantics')
                    require((typ==0 and not r['pcrel'] and w==8) or (typ!=0 and r['pcrel'] and w==4),'relocation type/width/pcrel')
                    bias={6:1,7:2,8:4}.get(typ,0)
                    ov=int.from_bytes(x[off:off+w],'little',signed=bool(r['pcrel']));nv=int.from_bytes(y[off:off+w],'little',signed=bool(r['pcrel']))
                    ot=ov+(atom['address']+off+w+bias if r['pcrel'] else 0)
                    nt=nv+(other['address']+off+w+bias if r['pcrel'] else 0)
                    original=ob[sec['offset']+r['offset']:sec['offset']+r['offset']+w]
                    addend=int.from_bytes(original,'little',signed=bool(r['pcrel']))+bias
                    target=obj['symbols'][r['symbol']] if r['external'] else None
                    entry['pending_field']=dict(relocation=r,old_target=ot,new_target=nt,original_target=target,input_addend=addend)
                    if target is not None:
                        if audit_all_fields and atom['section']=='__thread_vars' and off%24==16:
                            destinations=[]
                            for im,atoms,value in ((left,la,ot),(right,ra,nt)):
                                tls=next(s for s in im['sections'] if s['section']=='__thread_bss')
                                require(0<=value<tls['size'],'TLS template offset bounds')
                                destinations.append(mapped_identity(im,atoms,tls['address']+value))
                            require(destinations[0]==destinations[1] and destinations[0][0][3]==target['name'],'TLS template target mismatch')
                            fields.append(dict(relocation=r,template=destinations[0]));continue
                        if audit_all_fields and target['kind']&0xe==0 and ot==nt==0:
                            # Loader binding of this zero slot is checked independently.
                            fields.append(dict(relocation=r,import_symbol=target['name'],zero_slot=True));continue
                        target_section=obj['sections'][target['section']-1] if target['section'] else None
                        if audit_all_fields and target_section and target_section['section']=='__cstring':
                            offset=target_section['offset']+target['value']-target_section['address']+addend
                            stop=ob.find(b'\0',offset);require(stop>=offset,'input cstring bounds');string=ob[offset:stop+1]
                            for im,body,dest in ((left,lb,ot),(right,rb,nt)):
                                ss=next(s for s in im['sections'] if s['section']=='__cstring');delta=dest-ss['address']
                                require(0<=delta and delta+len(string)<=ss['size'] and body[ss['offset']+delta:ss['offset']+delta+len(string)]==string,'coalesced string target mismatch')
                            fields.append(dict(relocation=r,cstring=string.hex()));continue
                        oi=identity(la,ot-addend);ni=identity(ra,nt-addend)
                        require(oi==ni,'relocation destination identity/addend changed')
                        require(oi[0][3]==target['name'] or oi[0][3]=='non-lazy-pointer-to-local: '+target['name'], 'relocation target differs from original symbol')
                    else:
                        require(0<r['symbol']<=len(obj['sections']),'local relocation section index')
                        ts=obj['sections'][r['symbol']-1]
                        if ts['flags']&255 in (3,4,14):
                            width={3:4,4:8,14:16}[ts['flags']&255]
                            input_target=addend+(sec['address']+r['offset']+w+bias if r['pcrel'] else 0)
                            delta=input_target-ts['address']
                            require(0<=delta and delta+width<=ts['size'] and delta%width==0,'input literal extent/alignment')
                            value=ob[ts['offset']+delta:ts['offset']+delta+width]
                            for im,body,destination in ((left,lb,ot),(right,rb,nt)):
                                target_sections=[ss for ss in im['sections'] if ss['section']=='__literals' and ss['address']<=destination and destination+width<=ss['address']+ss['size']]
                                require(len(target_sections)==1,'linked literal bounds')
                                ss=target_sections[0];offset=ss['offset']+destination-ss['address']
                                require(destination%width==0 and body[offset:offset+width]==value,'literal target value/alignment differs from exact input')
                            oi=('coalesced literal',width,value.hex());ni=oi
                        else:
                            oi=identity(la,ot);ni=identity(ra,nt)
                            require(oi==ni,'local relocation destination changed')
                    fields.append(dict(relocation=r,input_offset=sec['offset']+r['offset'],input_bytes=ob[sec['offset']+r['offset']:sec['offset']+r['offset']+w].hex(),
                        original_target=target,input_addend=addend,old_value=ov,new_value=nv,old_target=ot,new_target=nt,target_identity=oi,
                        old_bytes=x[off:off+w].hex(),new_bytes=y[off:off+w].hex()))
                    patched[off:off+w]=x[off:off+w]
                require(bytes(patched)==x,'residual nonrelocation bytes differ')
                entry.update({'class':'typed relocation destinations and exact residual bytes','fields':fields})
                report['accepted'].append(entry)
            except (AssertionError,IndexError) as error:
                entry['reason']=str(error);report['held'].append(entry)
    report['platform']=[exact_platform_pair(root/'libxsim_kernel.dylib',root/'libxsim_kernel_sim.dylib') for root in (base_root,provider)]
    # This atom ledger alone must never authorize a complete provider freeze.
    report['atom_comparison_passed']=not report['held']
    return report


def mapped_pointer_sections(image_path, image, atoms):
    """Decode pointer/stub sites into qualified map identities and offsets."""
    data=image_path.read_bytes();records=[]
    def identity(value):
        found=[a for a in atoms if a['address']<=value<a['address']+max(a['size'],1)]
        require(len(found)==1,'pointer target map ambiguity: '+hex(value))
        return [found[0]['key'],value-found[0]['address']]
    def read(fmt,at):
        size=struct.calcsize(fmt);require(0<=at and at+size<=len(data),'pointer read bounds');return struct.unpack_from(fmt,data,at)
    dys=[bytes.fromhex(c['bytes']) for c in image['commands'] if c['kind']==0xb]
    require(len(dys)==1,'indirect symbol command');fields=struct.unpack('<20I',dys[0]);off,count=fields[14:16]
    require(off+count*4<=len(data),'indirect table extent')
    indirect=read('<'+str(count)+'I',off)
    for sec in image['sections']:
        typ=sec['flags']&255;start=sec['offset'];address=sec['address']
        if typ in (6,7,8):
            width=sec['reserved'][1] if typ==8 else 8
            require(width==6 if typ==8 else width==8,'stub/pointer stride')
            require(sec['size']%width==0,'indirect section size')
            for i in range(sec['size']//width):
                idx=sec['reserved'][0]+i;require(idx<len(indirect),'indirect index bounds');symbol=indirect[idx]
                if symbol&0xc0000000:
                    require(symbol in (0x80000000,0xc0000000),'indirect marker');route=['marker',symbol]
                else:
                    require(symbol<len(image['symbols']),'indirect symbol bounds');sym=image['symbols'][symbol]
                    route=[sym['name'],sym['kind'],sym['desc']]
                at=start+i*width;vm=address+i*width
                if typ==8:
                    require(data[at:at+2]==b'\xff\x25','stub opcode')
                    value=vm+6+read('<i',at+2)[0]
                else:value=read('<Q',at)[0]
                records.append(dict(section=sec['section'],index=i,route=route,target=identity(value) if value else ['zero']))
        elif sec['section']=='__interpose':
            require(sec['size']%16==0,'interpose tuple bounds')
            for i in range(sec['size']//8):
                value=read('<Q',start+i*8)[0];records.append(dict(section='__interpose',index=i,target=identity(value) if value else ['zero']))
        elif typ==19:
            require(sec['size']%24==0,'TLS descriptor width')
            for i in range(sec['size']//24):
                thunk,key,offset=read('<3Q',start+i*24)
                records.append(dict(section=sec['section'],index=i,thunk=identity(thunk) if thunk else ['zero'],key=key,template_offset=offset))
        elif typ in (18,12,1):
            records.append(dict(section=sec['section'],zero_fill_size=sec['size'],align=sec['align'],flags=sec['flags']))
        elif sec['section']=='__stub_helper':
            require(sec['size']>=16 and (sec['size']-16)%10==0,'lazy helper extent')
            require(data[start:start+3]==b'\x4c\x8d\x1d' and data[start+7:start+10]==b'\x41\x53\xff' and data[start+10]==0x25,'helper header opcode')
            records.append(dict(section='__stub_helper',header_private=identity(address+7+read('<i',start+3)[0]),binder=identity(address+15+read('<i',start+11)[0]),tail=data[start+15:start+16].hex()))
            for i in range((sec['size']-16)//10):
                at=start+16+10*i;vm=address+16+10*i
                require(data[at]==0x68 and data[at+5]==0xe9,'lazy helper opcode')
                target=vm+10+read('<i',at+6)[0];require(target==address,'lazy helper branch target')
                stream=read('<I',at+1)[0];require(stream<len(bytes.fromhex(image['dyld']['lazy'])),'lazy stream index bounds')
                records.append(dict(section='__stub_helper',index=i,stream_offset=stream,branch_offset=target-address))
    return records


def compact_unwind_records(path, image, atoms):
    """Decode compressed unwind pages; bind function starts to map identities."""
    sec=next(s for s in image['sections'] if s['section']=='__unwind_info')
    raw=path.read_bytes()[sec['offset']:sec['offset']+sec['size']]
    used=bytearray(len(raw))
    def read(fmt,at):
        size=struct.calcsize(fmt)
        require(0<=at and at+size<=len(raw),'unwind record bounds')
        used[at:at+size]=b'\1'*size
        return struct.unpack_from(fmt,raw,at)
    version,co,cn,po,pn,io,ic=read('<7I',0);require(version==1 and ic>=2,'unwind header')
    common=list(read('<'+str(cn)+'I',co));personalities=list(read('<'+str(pn)+'I',po))
    def identity(value):
        found=[a for a in atoms if a['address']==value and a['section']=='__text' and a['size']]
        require(len(found)==1,'unwind function map ambiguity: '+hex(value));return found[0]['key']
    indexes=[read('<3I',io+12*i) for i in range(ic)];entries=[];lsdas=[]
    for i,(function,page,lsda) in enumerate(indexes[:-1]):
        limit=indexes[i+1][2];require(limit>=lsda and (limit-lsda)%8==0,'LSDA index bounds')
        for at in range(lsda,limit,8):
            f,l=read('<2I',at);lsdas.append([identity(f),l])
        kind=read('<I',page)[0]
        if kind==3:
            eo,en,encoff,encn=read('<4H',page+4);enc=common+list(read('<'+str(encn)+'I',page+encoff))
            for j in range(en):
                packed=read('<I',page+eo+4*j)[0];idx=packed>>24;require(idx<len(enc),'unwind encoding index')
                value=function+(packed&0xffffff);entries.append([identity(value),enc[idx]])
        elif kind==2:
            eo,en=read('<2H',page+4)
            for j in range(en):
                value,encoding=read('<2I',page+eo+8*j);entries.append([identity(value),encoding])
        else:raise AssertionError('unknown unwind page kind')
    # The sentinel ends unwind coverage, which can precede the end of text.
    text=next(s for s in image['sections'] if s['section']=='__text')
    require(text['address']<=indexes[-1][0]<=text['address']+text['size'],'unwind sentinel text extent')
    sentinel=identity(indexes[-1][0])
    require(all(u or b==0 for u,b in zip(used,raw)),'unexplained unwind bytes')
    functions=[e[0] for e in entries]+[sentinel]
    ranges=[[a,b] for a,b in zip(functions,functions[1:])]
    return dict(entries=entries,personalities=[mapped_identity(image,atoms,v) for v in personalities],
                lsdas=[[f,mapped_identity(image,atoms,v)] for f,v in lsdas],common_encodings=common,sentinel=sentinel,ranges=ranges)


def section_coverage(path,image,atoms,objects):
    """Exact atom/residual spans, with bounded literal and CIE representations."""
    data=path.read_bytes();ledger=[];literal_values=[]
    for object_path in objects:
        obj=raw_image(object_path);body=object_path.read_bytes()
        for s in obj['sections']:
            typ=s['flags']&255
            if typ in (3,4,14):
                width={3:4,4:8,14:16}[typ]
                require(s['size']%width==0,'input literal stride')
                literal_values.extend(body[at:at+width] for at in range(s['offset'],s['offset']+s['size'],width))
    nops=[bytes.fromhex(x) for x in ('90','6690','0f1f00','0f1f4000','0f1f440000','660f1f440000','0f1f8000000000','0f1f840000000000','660f1f840000000000','66660f1f840000000000','6666660f1f840000000000')]
    for sec in image['sections']:
        if sec['flags']&255 in (1,12,18):continue
        start=sec['offset'];stop=start+sec['size'];kind=sec['section']
        if kind=='__literals':
            at=start
            while at<stop:
                matches=[v for v in literal_values if at%len(v)==0 and at+len(v)<=stop and data[at:at+len(v)]==v]
                if matches:
                    value=max(matches,key=len);ledger.append([at,at+len(value),'input literal',value.hex()]);at+=len(value)
                else:
                    require(data[at]==0,'unexplained coalesced literal '+hex(at));ledger.append([at,at+1,'zero literal alignment']);at+=1
            continue
        if kind=='__cstring':
            require(data[stop-1]==0,'cstring section terminator');ledger.append([start,stop,'exact paired cstring body',sec['sha256']]);continue
        if kind=='__eh_frame':
            at=start
            while at<stop:
                require(at+4<=stop,'CIE header bounds');size=struct.unpack_from('<I',data,at)[0]
                require(size==20 and at+4+size<=stop,'CIE extent')
                require(data[at+4:at+24]==bytes.fromhex('00000000017a520001781001100c070890010000'),'unknown CIE or FDE')
                ledger.append([at,at+24,'CIE: version1 zR, pcrel signed pointer, no function reference']);at+=24
            continue
        if kind in ('__unwind_info','__stubs','__stub_helper','__got','__la_symbol_ptr','__interpose','__thread_vars'):
            ledger.append([start,stop,'typed '+kind]);continue
        spans=sorted((a['file_offset'],a['file_offset']+a['size'],a) for a in atoms if a['size'] and a['file_offset'] is not None and a['segment']==sec['segment'] and a['section']==kind)
        at=start
        for lo,hi,atom in spans+[(stop,stop,None)]:
            require(at<=lo<=hi<=stop,'section atom overlap/bounds')
            if at<lo:
                begin=at
                while at<lo:
                    if data[at]==0:at+=1;continue
                    nop=next((v for v in reversed(nops) if at+len(v)<=lo and data[at:at+len(v)]==v),None)
                    require(kind=='__text' and nop is not None,'unexplained section residual '+hex(at))
                    at+=len(nop)
                ledger.append([begin,lo,'zero/NOP alignment',data[begin:lo].hex()])
            if atom:ledger.append([lo,hi,'filesystem input contract' if atom['object']=='filesystem.o' else 'qualified atom',atom['key']])
            at=hi
    return ledger


FILESYSTEM_SOURCE='8dde88bbba54eb489b437cb6be5dd2e028b65ca0961e40b9a97e08a03f7f70cd'
FILESYSTEM_OBJECT='cdb2e2cdfa996deebdc81608ac8eb0e7b81ccc5c04b724cd273e5cdcfd12033a'
PUBLIC_HELPER='c0639e7f383a6f04caa1111d7aa5ce0b0fc66769e77c6ae1f44fe16cf73cdd61'
COMPLETE_PAIR={'libxsim_kernel.dylib':'1f9d559c2140580670f0a896fd14d33f128a12830982a74ca8eae75ba385ff3d',
               'libxsim_kernel_sim.dylib':'7f2e377bb69204491763cbc340899f355929dc4f0bb990afde6a0c0775b8754f'}


def retained_link_inputs(directory,pin,base_pin):
    """Authenticate historical input data without claiming today's code ran then.

    No historical compiler or Python entry point is executed by comparison.
    Its runtime execution seal therefore remains historical; a distinct current
    comparator execution seal qualifies today's code.
    """
    m=verify(directory,pin)
    require(m['schema']=='xsim-sealed-link-v2' and m['base_snapshot_sha256']==base_pin and m['baseline_policy']=='historical-basename-full-raw-pair-v1','retained link input policy')
    for name in m['libraries'].values():require(sha(directory/name)==m['files'][name],'retained library pin')
    require(m['helpers']['native/filesystem.c']==FILESYSTEM_SOURCE,'retained filesystem source')
    return m


def filesystem_contract(base,provider,work,commands_path,commands_pin,sealed_root,sealed_pin,base_pin):
    """Attest the intentional repair, rather than demanding old/new semantics."""
    require(sha(commands_path)==commands_pin,'production command receipt pin')
    commands=json.loads(commands_path.read_text())
    require(len(commands)==2 and all(r['exit_code']==0 for r in commands),'production compile/link results')
    seal=retained_link_inputs(sealed_root,sealed_pin,base_pin)
    source=work/'source/native/filesystem.c';obj=work/'build/objects/filesystem.o'
    require(sha(source)==sha(ROOT/'native/filesystem.c')==FILESYSTEM_SOURCE,'filesystem source pin')
    require(sha(obj)==FILESYSTEM_OBJECT,'filesystem object pin')
    require(sha(base/'libsystem_kernel.dylib')==sha(provider/'libsystem_kernel.dylib')==PUBLIC_HELPER,'public helper pin')
    image=MachO.open(provider/'libsystem_kernel.dylib');anchor=image.symbols['___linux_syscall']
    pairs=[('XSIM_VCHROOT_POINTER_DELTA','_vchroot_expand'),('XSIM_ATFD_POINTER_DELTA','_atfd'),
           ('XSIM_UNEXPAND_POINTER_DELTA','_vchroot_unexpand'),('XSIM_GETATTRLISTAT_POINTER_DELTA','_sys_getattrlistat'),('XSIM_ERRNO_POINTER_DELTA','_errno_linux_to_bsd')]
    expected=[seal['tools']['compiler']['path'],*sealed_compile_flags(sealed_root,seal),
              '--target=x86_64-apple-macos11.0','-std=c11','-ffreestanding','-fPIC','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector','-DXSIM_FILEPORT_BACKEND',
              *[f'-D{k}={image.symbols[v]-anchor}LL' for k,v in pairs],'-c',str(source),'-o',str(obj)]
    require(commands[0]['command']==expected,'production flags/helper ABI contract')
    receipt=json.loads((work/'build/adapter-build.json').read_text())
    require(commands[1]['command']==receipt['command'],'production link command')
    for n,h in COMPLETE_PAIR.items():require(sha(provider/n)==receipt['host_sha256' if n=='libxsim_kernel.dylib' else 'sim_sha256']==h,'candidate image pin')
    require(receipt['source_sha256']==FILESYSTEM_SOURCE and receipt['object_sha256']['filesystem.o']==FILESYSTEM_OBJECT,'production source/object receipt')
    return dict(source_sha256=FILESYSTEM_SOURCE,object_sha256=FILESYSTEM_OBJECT,helper_sha256=PUBLIC_HELPER,
                compile_command=expected,helper_deltas={k:image.symbols[v]-anchor for k,v in pairs},
                abi='x86_64 SysV helper ABI and pinned public getattrlist/getattrlistat routing; FILEPORT enabled, FILESYSTEM_IDENTITY absent',
                measured_tuple=dict(attrlist='050000000a00008800000000000000000000000000000000',options=0x29,capacity=1084),
                policy='returned DEVID clear; invalid slot zero; no fabricated device/FSID; independent packing fixtures check path/type/reference/padding/errors',
                xnu=['bsd/sys/attr.h:45-56','bsd/vfs/vfs_attrlist.c:552-578'])


def packing_contract():
    names=['native/filesystem.c','tests/test_fullpath_extended.py','tests/fullpath_extended_fixture.c',
           'tests/test_getattrlist_common.py','tests/getattrlist_common_fixture.c','tests/test_getattrlist_volume.py']
    before={n:sha(ROOT/n) for n in names}
    command=[sys.executable,'-m','unittest','discover','-s','tests','-p','test_fullpath_extended.py']
    receipts=[]
    for suite in ('fullpath_extended','getattrlist_common','getattrlist_volume'):
        cmd=command[:-1]+['test_'+suite+'.py'];start=time.monotonic()
        p=subprocess.run(cmd,cwd=ROOT,capture_output=True,text=True)
        receipts.append(dict(command=cmd,exit_code=p.returncode,stdout=p.stdout,stderr=p.stderr,elapsed_seconds=time.monotonic()-start))
        require(p.returncode==0,'packing contract suite '+suite)
    require(before=={n:sha(ROOT/n) for n in names},'packing source changed during tests')
    return dict(sources=before,commands=receipts)


def complete_comparison(config, run_packing=True):
    """All freeze prerequisites are recomputed from the actual retained inputs."""
    sources={n:sha(ROOT/n) for n in ('tools/build_getattrlist_resource_identifier.py','tests/test_getattrlist_resource_identifier_build.py')}
    base=Path(config['base']);provider=Path(config['provider']);pin=config['base_pin']
    manifest=verify(base,pin);verify(Path(config['rollback']),pin)
    sealed_inputs(Path(config['comparator_seal']),config['comparator_seal_pin'],pin)
    inventory={str(p.relative_to(provider)):sha(p) for p in sorted(provider.rglob('*')) if p.is_file()}
    require(hashlib.sha256(json.dumps(inventory,sort_keys=True).encode()).hexdigest()==config['candidate_inventory_pin'],'candidate inventory pin')
    for path,digest in config['seals'].items():verify(Path(path),digest)
    subdir=config['build_subdir'];artifact=base/subdir;work=provider/subdir
    require(artifact.resolve().is_relative_to(base.resolve()) and work.resolve().is_relative_to(provider.resolve()),'build subdirectory escape')
    baseline_path=Path(config['baseline_receipt']);require(sha(baseline_path)==config['baseline_pin'],'baseline receipt pin')
    baseline=json.loads(baseline_path.read_text());sealed=Path(baseline['sealed_root'])
    inputs=retained_link_inputs(sealed,baseline['sealed_pin'],pin)
    old=json.loads((artifact/'build/adapter-build.json').read_text())
    require(old['object_sha256']==inputs['object_sha256'] and old['command']==inputs['ordered_argv'],'baseline ordered input pins')
    command_path=Path(baseline['commands_path']);require(sha(command_path)==baseline['commands_sha256'],'baseline command pin')
    commands=json.loads(command_path.read_text());baseline_root=Path(baseline['baseline_root'])
    require(len(commands)==1 and commands[0]['exit_code']==0 and commands[0]['command']==sealed_command(old['command'],sealed,inputs,artifact,baseline_root/'libxsim_kernel.dylib'),'actual baseline link')
    for name in COMPLETE_PAIR:require((base/name).read_bytes()==(baseline_root/name).read_bytes(),'full raw baseline '+name)
    new=json.loads((work/'build/adapter-build.json').read_text())
    require(set(old['object_sha256'])==set(new['object_sha256']) and len(old['object_sha256'])==48,'AUX48 object inventory')
    for name,h in old['object_sha256'].items():
        require(sha(artifact/'build/objects'/name)==h,'baseline object pin '+name)
        require(sha(work/'build/objects'/name)==new['object_sha256'][name],'candidate object pin '+name)
    require([n for n,h in old['object_sha256'].items() if new['object_sha256'][n]!=h]==['filesystem.o'],'changed object set')
    contract=filesystem_contract(base,provider,work,Path(config['production_commands']),config['production_commands_pin'],
                                 Path(config['production_seal']),config['production_seal_pin'],pin)
    report=whole_image_comparison(base,provider,artifact,work,old,[Path(p) for p in config['maps']],config['map_receipt_pins'])
    # The cstring body is exact; incoming object references were audited above.
    left,right=[raw_image(r/'libxsim_kernel.dylib') for r in (base,provider)]
    require(next(s for s in left['sections'] if s['section']=='__cstring')['sha256']==next(s for s in right['sections'] if s['section']=='__cstring')['sha256'],'paired cstring bytes')
    report['filesystem_contract']=contract
    require(run_packing,'actual packing tests required')
    report['packing_contract']=packing_contract()
    report['base_snapshot_sha256']=pin;report['config']=config
    report['candidate_inventory']=inventory
    require(sources=={n:sha(ROOT/n) for n in sources},'comparator source changed during comparison')
    report['comparator_sources']=sources
    report['complete_pair_passed']=True
    report['unknown_spans']=[]
    require(inventory=={str(p.relative_to(provider)):sha(p) for p in sorted(provider.rglob('*')) if p.is_file()},'candidate changed during comparison')
    verify(base,pin);verify(Path(config['rollback']),pin)
    return report


def freeze_complete(output,config,comparison_path,comparison_pin):
    """Publish a complete composition only after fresh actual comparisons pass.

    The externally pinned receipt and its source/image/input pins are checked
    again; a failed preparation never leaves a published snapshot.json.
    """
    require(sha(comparison_path)==comparison_pin,'complete comparison receipt pin')
    previous=json.loads(comparison_path.read_text())
    require(previous.get('complete_pair_passed') is True and previous.get('unknown_spans')==[],'incomplete comparison receipt')
    require(previous.get('config')==config,'comparison configuration pin')
    source_names=('tools/build_getattrlist_resource_identifier.py','tests/test_getattrlist_resource_identifier_build.py')
    require(previous.get('comparator_sources')=={n:sha(ROOT/n) for n in source_names},'comparator source pins')
    fresh=complete_comparison(config)
    require(fresh['old_image']==previous['old_image'] and fresh['new_image']==previous['new_image'] and fresh['filesystem_contract']==previous['filesystem_contract'],'comparison input pins')
    output=output.resolve();require(output.is_relative_to(DATA) and not output.exists(),'complete freeze destination')
    stage=output.with_name(output.name+'.preparing');require(not stage.exists(),'freeze staging destination exists')
    base=Path(config['base']);provider=Path(config['provider']);subdir=config['build_subdir'];manifest=verify(base,config['base_pin'])
    allowed=set(COMPLETE_PAIR)|{subdir+'/'+n for n in ('source/native/filesystem.c','build/objects/filesystem.o','build/adapter-build.json')}
    require(allowed<=set(manifest['files']),'replacement inventory contract')
    try:
        shutil.copytree(base,stage)
        for p in [stage,*stage.rglob('*')]:p.chmod(0o755 if p.is_dir() else 0o644)
        (stage/'snapshot.json').unlink()
        for n in allowed:shutil.copyfile(provider/n,stage/n)
        inventory={str(p.relative_to(stage)):sha(p) for p in sorted(stage.rglob('*')) if p.is_file()}
        require(set(inventory)==set(manifest['files']),'complete inventory changed')
        require(all(inventory[n]==fresh['candidate_inventory'][n] for n in allowed),'replacement changed after comparison')
        require(all(h==manifest['files'][n] for n,h in inventory.items() if n not in allowed),'unrelated payload changed')
        manifest['files']=inventory;manifest['previous_sender']={'directory':str(base),'snapshot_sha256':config['base_pin']}
        manifest['kind']='Complete AUX48 truthful FULLPATH/PACK_INVAL repair; offline comparison only'
        manifest['complete_comparison']={'path':str(comparison_path),'sha256':comparison_pin,'sources':fresh['comparator_sources']}
        manifest['replacement_files']=sorted(allowed)
        manifest['repair_provenance']={n:dict(path=str(output/n),sha256=inventory[n]) for n in sorted(allowed)}
        manifest['inherited_provenance']=manifest.get('provenance',{})
        manifest['provenance']={n:dict(path=str(output/n if n in COMPLETE_PAIR else output/subdir/n),sha256=inventory[n if n in COMPLETE_PAIR else subdir+'/'+n])
                                for n in ('libxsim_kernel.dylib','libxsim_kernel_sim.dylib','source/native/filesystem.c','build/objects/filesystem.o','build/adapter-build.json')}
        manifest['provenance']['resource_identifier_build']=manifest['provenance']['build/adapter-build.json']
        (stage/'snapshot.json').write_text(json.dumps(manifest,indent=2)+'\n')
        for p in [stage,*stage.rglob('*')]:p.chmod(0o555 if p.is_dir() else 0o444)
        pin=sha(stage/'snapshot.json');verify(stage,pin)
        # Independently enumerate the new complete tree and re-read every payload.
        require(inventory=={str(p.relative_to(stage)):sha(p) for p in stage.rglob('*') if p.is_file() and p!=stage/'snapshot.json'},'independent inventory reread')
        verify(base,config['base_pin']);verify(Path(config['rollback']),config['base_pin'])
        stage.rename(output)
        verify(output,pin)
        return dict(provider=str(output),snapshot_sha256=pin,files=len(inventory),replacements=sorted(allowed),comparison_sha256=comparison_pin)
    except BaseException:
        if stage.exists():
            stage.chmod(0o755)
            if (stage/'snapshot.json').exists():(stage/'snapshot.json').unlink()
        raise


def compare_changed_pair(base_root, provider, artifact, work, old):
    """Conservative independent evidence, with unresolved proof obligations fatal.

    Addresses may move. Object relocations authorize only their exact byte fields;
    a field is never waived merely because an export has the same name.
    """
    report = {'schema':'xsim-independent-changed-pair-v1', 'pairs':{}, 'objects':{}, 'gaps':[], 'passed':False}
    def gap(message):
        report['gaps'].append(message)
    for name in ('libxsim_kernel.dylib','libxsim_kernel_sim.dylib'):
        left, right = raw_image(base_root/name), raw_image(provider/name)
        pair = {'old':left, 'new':right}
        report['pairs'][name] = pair
        if left['libraries'] != right['libraries']: gap(name+': changed install/dependency ordinal/version routes')
        def interface(image):
            return [(s['name'],s['kind'],s['desc']) for s in image['symbols'] if s['kind'] & 1]
        if interface(left) != interface(right): gap(name+': public/undefined nlist interface changed')
        # Fixed semantic load commands must be identical. Layout-bearing commands
        # require the dedicated section/fixup proof below, not a blanket exemption.
        layout = {0x19,2,0xb,0x22,0x80000022,0x26,0x29,0x1b}
        if [x for x in left['commands'] if x['kind'] not in layout] != [x for x in right['commands'] if x['kind'] not in layout]:
            gap(name+': fixed load commands changed')
        if [x['kind'] for x in left['commands']] != [x['kind'] for x in right['commands']]: gap(name+': command set/order changed')
        if [(s['segment'],s['section'],s['flags'],s['align']) for s in left['sections']] != [(s['segment'],s['section'],s['flags'],s['align']) for s in right['sections']]:
            gap(name+': section flags/order/alignment changed')
        # Raw streams are retained in full. Until a semantic stream decoder proves
        # each moved site/target, a changed stream is an explicit freeze refusal.
        for stream in ('rebase','bind','weak','lazy'):
            if stream not in left['dyld'] or stream not in right['dyld']: gap(name+': missing '+stream+' comparison')
            elif left['dyld'][stream] != right['dyld'][stream]: gap(name+': '+stream+' stream needs semantic site/target proof')
        if 'export' not in left['dyld'] or 'export' not in right['dyld']:
            gap(name+': missing export comparison')
        else:
            le,re=raw_exports(left),raw_exports(right)
            pair['exports']={'old':le,'new':re}
            if set(le)!=set(re):gap(name+': export set changed')
            for symbol,terminal in le.items():
                other=re.get(symbol,{})
                if {k:v for k,v in terminal.items() if k not in ('address','resolver')} != {k:v for k,v in other.items() if k not in ('address','resolver')}:
                    gap(name+': export flags/reexport route changed: '+symbol)
                for field in ('address','resolver'):
                    if field in terminal:
                        # Address agreement is established against both raw nlists,
                        # not export-name equivalence alone. Code proof is below.
                        old_matches=[x for x in left['symbols'] if x['name']==symbol and x['value']==terminal[field]]
                        new_matches=[x for x in right['symbols'] if x['name']==symbol and x['value']==other.get(field)]
                        if field=='resolver' or len(old_matches)!=1 or len(new_matches)!=1:
                            gap(name+': unproved export address route: '+symbol+'/'+field)
        for section in left['sections']:
            if section['flags'] & 255 in (6,7,8,16,17,18,19,20,21):
                other = next((s for s in right['sections'] if (s['segment'],s['section']) == (section['segment'],section['section'])), None)
                if other != section: gap(name+': pointer/interpose/TLS section requires relocated target proof: '+section['section'])
    left = report['pairs']['libxsim_kernel.dylib']['old']; right = report['pairs']['libxsim_kernel.dylib']['new']
    oldbytes=(base_root/'libxsim_kernel.dylib').read_bytes(); newbytes=(provider/'libxsim_kernel.dylib').read_bytes()
    def symbols(image):
        values={}
        for s in image['symbols']:
            if s['kind'] & 0xe == 0xe and not s['kind'] & 0xe0:
                values.setdefault(s['name'],[]).append(s)
        return values
    ls, rs = symbols(left), symbols(right)
    def linked_offset(image, value):
        for sec in image['sections']:
            if sec['address'] <= value < sec['address']+sec['size'] and sec['flags'] & 255 not in (1,12,18):
                return sec['offset']+value-sec['address']
        raise ValueError('unbacked linked address')
    for name,digest in old['object_sha256'].items():
        before, after = artifact/'build/objects'/name, work/'build/objects'/name
        record={'old_sha256':sha(before),'new_sha256':sha(after),'raw':raw_image(before),'checked_spans':0,'unresolved':[]}
        report['objects'][name]=record
        if name == 'filesystem.o':
            record['new_raw']=raw_image(after)
            continue
        if record['old_sha256'] != digest or record['new_sha256'] != digest: gap('unrelated object changed: '+name)
        obj=record['raw']; defined=[s for s in obj['symbols'] if s['kind'] & 0xe == 0xe and not s['kind'] & 0xe0]
        for index,sec in enumerate(obj['sections'],1):
            if sec['flags'] & 255 in (1,12,18): continue
            anchors=sorted((s for s in defined if s['section']==index),key=lambda s:s['value'])
            if sec['size'] and (not anchors or anchors[0]['value'] != sec['address']):
                record['unresolved'].append(sec['section']+': unanchored section bytes');continue
            for i,symbol in enumerate(anchors):
                start=symbol['value']-sec['address']; stop=(anchors[i+1]['value']-sec['address']) if i+1<len(anchors) else sec['size']
                if start==stop:continue
                a,b=ls.get(symbol['name'],[]),rs.get(symbol['name'],[])
                if len(a)!=1 or len(b)!=1:
                    record['unresolved'].append(symbol['name']+': absent/ambiguous linked anchor');continue
                try:
                    ao=linked_offset(left,a[0]['value']);bo=linked_offset(right,b[0]['value'])
                except ValueError:
                    record['unresolved'].append(symbol['name']+': unbacked anchor');continue
                x=oldbytes[ao:ao+stop-start];y=newbytes[bo:bo+stop-start]
                if x==y:
                    record['checked_spans']+=1;continue
                # Prove each changed relocation field against its original
                # external target and addend. GOT/TLV/subtractor/local-section
                # forms stay held until their distinct semantics are decoded.
                checked=bytearray(y);proofs=[]
                for reloc in sec['relocations']:
                    off=reloc['offset']-start;width=reloc['width']
                    if not (0<=off and off+width<=len(x)):continue
                    if x[off:off+width]==y[off:off+width]:continue
                    if not reloc['external'] or reloc['type'] not in (0,1,2,6,7,8):continue
                    if reloc['symbol']>=len(obj['symbols']):continue
                    target=obj['symbols'][reloc['symbol']]['name']
                    la,ra=ls.get(target,[]),rs.get(target,[])
                    if len(la)!=1 or len(ra)!=1:continue
                    bias={6:1,7:2,8:4}.get(reloc['type'],0)
                    ov=int.from_bytes(x[off:off+width],'little',signed=bool(reloc['pcrel']))
                    nv=int.from_bytes(y[off:off+width],'little',signed=bool(reloc['pcrel']))
                    ot=ov+(a[0]['value']+off+width+bias if reloc['pcrel'] else 0)
                    nt=nv+(b[0]['value']+off+width+bias if reloc['pcrel'] else 0)
                    original=(before.read_bytes())[sec['offset']+start+off:sec['offset']+start+off+width]
                    addend=int.from_bytes(original,'little',signed=bool(reloc['pcrel']))
                    if ot!=la[0]['value']+addend or nt!=ra[0]['value']+addend:continue
                    checked[off:off+width]=x[off:off+width]
                    proofs.append({'span':symbol['name'],'field':reloc,'target':target,'addend':addend,'old_target':ot,'new_target':nt})
                record.setdefault('relocation_proofs',[]).extend(proofs)
                if bytes(checked)==x:
                    record['checked_spans']+=1
                else:
                    record['unresolved'].append(symbol['name']+': linked bytes differ; relocation target proof required')
        if record['unresolved']: gap(name+': '+str(len(record['unresolved']))+' unresolved linked spans')
    # The fixed helper is a separately frozen member of the complete composition.
    for name in ('libsystem_kernel.dylib',):
        if not (base_root/name).exists() or not (provider/name).exists() or sha(base_root/name)!=sha(provider/name): gap('fixed helper changed/missing: '+name)
    report['protocol_generation'] = {'files':{}, 'basis':'Retained complete-provider inputs only; no protocol/table generation performed or new 86/87/88 semantic claim.'}
    for relative in ('retained-bridge/sources/input_protocol.h','retained-bridge/sources/protocol.h','receiving-proof/protocol-comparison.json'):
        if not (base_root/relative).exists() or not (provider/relative).exists():
            gap('protocol retained input missing: '+relative)
        else:
            report['protocol_generation']['files'][relative]={'old':sha(base_root/relative),'new':sha(provider/relative)}
            if sha(base_root/relative)!=sha(provider/relative):gap('protocol retained input changed: '+relative)
    # Changed filesystem code is not independently attested by its own compilation.
    gap('filesystem.o: changed code/relocation/helper-delta and unavailable-DEVID policy need independent semantic proof')
    report['passed'] = not report['gaps']
    return report


def build(out, base_root=BASE, pin=PIN, build_subdir='', sealed_root=None, sealed_pin=None, baseline_receipt=None, baseline_pin=None):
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
        if baseline_receipt is not None:
            require(baseline_pin and sha(baseline_receipt) == baseline_pin, 'baseline receipt pin')
            receipt = json.loads(Path(baseline_receipt).read_text())
            previous_seal = Path(receipt['sealed_root'])
            previous = verify(previous_seal, receipt['sealed_pin'])
            require(previous['ordered_argv'] == sealed['ordered_argv'] and previous['object_sha256'] == sealed['object_sha256'], 'baseline ordered inputs')
            for field in ('tools','libraries','direct','library_origins','compiler_config_policy','python_policy','baseline_policy'):
                require(previous[field] == sealed[field], ('baseline input policy',field))
            for name in previous['libraries'].values():
                require(previous['files'][name] == sealed['files'][name], 'baseline library bytes')
            for name in ('native/filesystem.c','tools/patch_darling_kernel.py','xsim/macho.py','xsim/__init__.py'):
                require(previous['helpers'][name] == sealed['helpers'][name], 'baseline helper bytes')
            baseline = Path(receipt['baseline_root'])
            require(sha(receipt['commands_path']) == receipt['commands_sha256'], 'baseline command receipt')
            commands = json.loads(Path(receipt['commands_path']).read_text())
            require(len(commands) == 1 and commands[0]['exit_code'] == 0, 'single successful baseline link')
            require(commands[0]['command'] == sealed_command(old['command'], previous_seal, previous, artifact, baseline/'libxsim_kernel.dylib'), 'baseline executed command')
            for name in ('libxsim_kernel.dylib','libxsim_kernel_sim.dylib'):
                require((baseline/name).read_bytes() == (base_root/name).read_bytes(), 'retained full raw baseline mismatch')
            require(Path(old['command'][old['command'].index('-o')+1]).name == 'libxsim_kernel.dylib', 'historical output basename')
            shutil.copytree(baseline, out/'baseline')
            (out/'baseline-resume.json').write_text(json.dumps({'receipt':str(baseline_receipt),'sha256':baseline_pin,'source_policy':'retained empirical baseline; new source continuation, no relink'},indent=2)+'\n')
        else:
            baseline = out / 'baseline' / 'libxsim_kernel.dylib'
            baseline.parent.mkdir()
            require(Path(old['command'][old['command'].index('-o') + 1]).name == baseline.name, 'historical output basename')
            run(sealed_command(old['command'], sealed_root, sealed, artifact, baseline))
            sim = baseline.with_name('libxsim_kernel_sim.dylib')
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
            if not comparison['libxsim_kernel.dylib']['equal']:
                raise AssertionError('baseline host mismatch')
            if not comparison['libxsim_kernel_sim.dylib']['equal']:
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
        if not base['host_sha256' if n == 'libxsim_kernel.dylib' else 'sim_sha256'] == sha(base_root / n):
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
        provenance['sealed_inputs'] = {'directory': str(sealed_root), 'snapshot_sha256': sealed_pin, 'baseline_host_sha256': sha(out / 'baseline/libxsim_kernel.dylib'), 'baseline_sim_sha256': sha(out / 'baseline/libxsim_kernel_sim.dylib'), 'environment': sealed['environment']}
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
    comparison = compare_changed_pair(base_root, provider, artifact, work, base)
    (out / 'changed-pair-comparison.json').write_text(json.dumps(comparison, indent=2) + '\n')
    sealed_inputs(sealed_root, sealed_pin, pin)
    verify(base_root, pin)
    if not comparison['passed']:
        (provider / 'snapshot.json').unlink()
        raise RuntimeError('candidate is NOT frozen: independent comparison has '+str(len(comparison['gaps']))+' unresolved proof obligations')
    (provider / 'snapshot.json').write_text(json.dumps(m, indent=2) + '\n')
    for path in [provider, *provider.rglob('*')]:
        path.chmod(0o555 if path.is_dir() else 0o444)
    verify(provider, sha(provider / 'snapshot.json'))
if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path)
    parser.add_argument('--base', type=Path, default=BASE)
    parser.add_argument('--pin', default=PIN)
    parser.add_argument('--build-subdir', default='')
    parser.add_argument('--sealed-root', type=Path)
    parser.add_argument('--sealed-pin')
    parser.add_argument('--baseline-receipt', type=Path)
    parser.add_argument('--baseline-pin')
    parser.add_argument('--inventory-only', action='store_true')
    parser.add_argument('--prepare-seal', action='store_true')
    parser.add_argument('--verify-seal', action='store_true')
    parser.add_argument('--corpus', type=Path)
    parser.add_argument('--corpus-pin')
    parser.add_argument('--closure', type=Path)
    parser.add_argument('--complete-config',type=Path)
    parser.add_argument('--freeze-complete',action='store_true')
    parser.add_argument('--comparison-receipt',type=Path)
    parser.add_argument('--comparison-pin')
    args = parser.parse_args()
    if args.complete_config:
        config=json.loads(args.complete_config.read_text())
        if args.freeze_complete:
            print(json.dumps(freeze_complete(args.output,config,args.comparison_receipt,args.comparison_pin),indent=2))
        else:
            require(args.output.resolve().is_relative_to(DATA) and not args.output.exists(),'comparison output destination')
            result=complete_comparison(config)
            args.output.write_text(json.dumps(result,indent=2)+'\n')
            print(json.dumps(dict(complete_pair_passed=result['complete_pair_passed'],comparison_sha256=sha(args.output),unknown_spans=result['unknown_spans'])))
        sys.exit(0)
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
    build(args.output, args.base, args.pin, args.build_subdir, args.sealed_root, args.sealed_pin, args.baseline_receipt, args.baseline_pin)
