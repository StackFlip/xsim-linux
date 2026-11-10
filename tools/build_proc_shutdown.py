"""Offline shutdown candidate over 3c447d0b. No containers or installation."""
import json
import os
from pathlib import Path
import shlex
import shutil
import struct
import subprocess
import sys
import tarfile

from tools.build_filesystem_identity import sha, verify_snapshot
from tools.observe_native_getcwd import record
from tools.patch_darling_kernel import set_platform, uleb
from xsim.macho import MachO

ROOT = Path(__file__).resolve().parents[1]
DATA = Path('/mnt/DATA/xsim-linux-cache')
PARENT = DATA/'kernel-codesign-xnu-semantics-20261110-r2/provider'
PIN = '3c447d0b0990021609ec4e1a897777e4efd16a7860d36c2d87509e1e9c1adacd'
BASE = DATA/'perf-springboard-cpu-20261109-r1'
LATEST = DATA/'kernel-dataless-iopolicy-20261109-r1'
OUT = DATA/'kernel-sigterm-dirty-control-20261110-r1'
EVIDENCE = ROOT/'.cache/evidence/kernel-sigterm-dirty-control-20261110-r1'
LIBRARY = '/usr/lib/system/libxsim_process.dylib'
INPUTS = ['native/patches/darlingserver-sigterm-dirty-control.patch',
          'native/proc_dirty_state.h', 'native/process_signal.hpp',
          'native/process_signal_numbers.h', 'native/proc_terminate_task.h',
          'native/process_lifecycle.c', 'tools/build_proc_shutdown.py',
          'tests/test_proc_shutdown.py', 'tests/proc_shutdown_fixture.cpp',
          'tests/proc_lifecycle_client_fixture.c']


def run(label, command, cwd=None, timeout=180, **kwargs):
    original_label = label
    attempt = 1
    while (EVIDENCE/(label+'.json')).exists():
        attempt += 1
        label = original_label+'-%02d' % attempt
    old = Path.cwd()
    try:
        if cwd:
            os.chdir(cwd)
        # record's receipts include exact argv, exit, stdout/stderr and elapsed.
        if kwargs:
            raise ValueError('use explicit environment, not unrecorded run options')
        result = record(EVIDENCE, label, command, timeout=timeout)
    finally:
        os.chdir(old)
    result.check_returncode()
    return result


def bind_client(original, destination):
    """Two new bindings; retain every old table entry and non-target instruction."""
    m = MachO.open(original)
    data = bytearray(m.data)
    name = LIBRARY.encode()
    end_header = 32+m.command_size
    size = (24+len(name)+1+7)//8*8
    first = min(struct.unpack_from('<I',data,o+120)[0] for k,o,n in m.commands
                if k==0x19 and n>=152 and struct.unpack_from('<I',data,o+64)[0])
    if end_header+size>first or any(data[end_header:end_header+size]):
        raise ValueError('no load command padding')
    cmd = struct.pack('<6I',0xc,size,24,0,0x10000,0x10000)+name+b'\0'
    data[end_header:end_header+size] = cmd.ljust(size,b'\0')
    struct.pack_into('<II',data,16,m.command_count+1,m.command_size+size)
    ordinal = 1+sum(k in (0xc,0x80000018,0x8000001f,0x80000023) for k,_,_ in m.commands)
    segment = next(s for s in m.segments if s.name=='__XSIM_KERN')
    sc = next(o for k,o,_ in m.commands if k==0x19 and data[o+8:o+24].rstrip(b'\0')==b'__XSIM_KERN')
    section = sc+72
    slot = (struct.unpack_from('<Q',data,section+40)[0]+7)//8*8
    if slot+8>segment.file_size or any(data[segment.file_offset+slot:segment.file_offset+slot+8]):
        raise ValueError('no unused process-info binding slot')
    struct.pack_into('<Q',data,section+40,slot+8)
    info_address = segment.address+slot
    kill_address = m.symbols['___bsd_syscall_table']+37*8
    if struct.unpack_from('<Q',data,m.file_offset(kill_address))[0] != m.symbols['_sys_kill']:
        raise ValueError('kill slot already redirected')
    redirects = [('_sys_kill',kill_address,'554889e54883ec30'),
                 ('_sys_proc_info',info_address,'e98b7f0500909090')]
    for symbol,address,expected in redirects:
        entry=m.symbols[symbol]; offset=m.file_offset(entry)
        if data[offset:offset+8].hex()!=expected: raise ValueError('unexpected entry '+symbol)
        data[offset:offset+8]=b'\xff\x25'+struct.pack('<i',address-entry-6)+b'\x90\x90'
    di=next(o for k,o,_ in m.commands if k==0x80000022)
    offset,length=struct.unpack_from('<II',data,di+16)
    binds=bytes(data[offset:offset+length]).rstrip(b'\0')
    if not binds or binds[-1]!=0x90: raise ValueError('unsupported bind termination')
    for address,symbol in [(kill_address,'_xsim_process_kill'),(info_address,'_xsim_process_info')]:
        si=next(i for i,s in enumerate(m.segments) if s.address<=address<s.address+s.file_size)
        if ordinal>15 or si>15: raise ValueError('large binding ordinal')
        binds+=bytes([0x10|ordinal,0x40])+symbol.encode()+b'\0\x51\x60\0'
        binds+=bytes([0x70|si])+uleb(address-m.segments[si].address)+b'\x90'
    binds=(binds+b'\0');binds=binds.ljust((len(binds)+7)//8*8,b'\0')
    end=offset+length;growth=len(binds)-length;data[offset:end]=binds
    fields={2:(8,16),0xb:(32,40,48,56,64,72),0x80000022:(8,16,24,32,40),
            0x1d:(8,),0x1e:(8,),0x26:(8,),0x29:(8,),0x2b:(8,),0x2e:(8,),0x80000033:(8,),0x80000034:(8,)}
    for k,o,_ in m.commands:
        for field in fields.get(k,()):
            value=struct.unpack_from('<I',data,o+field)[0]
            if value>=end: struct.pack_into('<I',data,o+field,value+growth)
    struct.pack_into('<I',data,di+20,len(binds))
    link=next(s for s in m.segments if s.name=='__LINKEDIT')
    lc=next(o for k,o,_ in m.commands if k==0x19 and data[o+8:o+24].rstrip(b'\0')==b'__LINKEDIT')
    length=len(data)-link.file_offset
    struct.pack_into('<Q',data,lc+48,length);struct.pack_into('<Q',data,lc+32,(length+4095)//4096*4096)
    parsed=MachO(bytes(data))
    if parsed.symbols!=m.symbols: raise ValueError('symbols changed')
    allowed=set()
    for symbol,_,_ in redirects: allowed.update(range(m.file_offset(m.symbols[symbol]),m.file_offset(m.symbols[symbol])+8))
    for i in range(first,offset):
        if data[i]!=m.data[i] and i not in allowed: raise ValueError('unrelated code/data changed')
    destination.write_bytes(data)
    return dict(library=LIBRARY,info_slot=info_address,kill_slot=kill_address,
                old_proc_info_continuation=0xb2000,unchanged_non_target_code=True)


def build():
    parent=verify_snapshot(PARENT)
    if sha(PARENT/'snapshot.json')!=PIN: raise ValueError('parent changed')
    OUT.mkdir(exist_ok=True);EVIDENCE.mkdir(parents=True,exist_ok=True)
    # Re-link the exact predecessor before changing its source or build inputs.
    lines=run('server-commands',['ninja','-C',str(BASE/'build'),'-t','commands','server/darlingserver']).stdout.decode().splitlines()
    link=shlex.split(lines[-1])[2:-2]
    link[link.index('server/duct-tape/libdarlingserver_duct_tape.a')]=str(LATEST/'libdarlingserver_duct_tape.a')
    link[link.index('server/CMakeFiles/darlingserver.dir/src/call.cpp.o')]=str(LATEST/'call.cpp.o')
    link[link.index('-o')+1]=str(OUT/'server-baseline')
    run('server-baseline-link',link,cwd=BASE/'build')
    if sha(OUT/'server-baseline')!=parent['files']['darlingserver']: raise ValueError('baseline server mismatch')
    source=OUT/'source/darlingserver'
    if not source.exists():
        shutil.copytree(BASE/'source/darlingserver',source,symlinks=True)
        for name in ['duct-tape/src/task.c','duct-tape/src/thread.c','src/call.cpp',
                     'duct-tape/include/darlingserver/duct-tape.h',
                     'duct-tape/internal-include/darlingserver/duct-tape/task.h',
                     'duct-tape/internal-include/darlingserver/duct-tape/thread.h']:
            shutil.copyfile(LATEST/'source'/name,source/name)
        run('patch',['patch','--batch','--fuzz=0','-p1','-d',str(source),'-i',str(ROOT/INPUTS[0])])
    # Either fresh or already prepared: prove the patch describes exactly this tree.
    run('patch-reverse-check',['patch','--dry-run','--reverse','--batch','--fuzz=0','-p1','-d',str(source),'-i',str(ROOT/INPUTS[0])])
    for name in ['bootstrap_cmds','support']:
        if not (OUT/'source'/name).exists(): shutil.copytree(BASE/'source'/name,OUT/'source'/name,symlinks=True)
    shutil.copyfile(BASE/'source/main-verdict.hpp',OUT/'source/main-verdict.hpp')
    if not (OUT/'wrapper').exists(): shutil.copytree(BASE/'wrapper',OUT/'wrapper',symlinks=True)
    for name in ['proc_dirty_state.h','process_signal.hpp','process_signal_numbers.h','proc_terminate_task.h']:
        src,dest=ROOT/'native'/name,OUT/'wrapper/native'/name
        if not dest.exists() or src.read_bytes()!=dest.read_bytes(): shutil.copyfile(src,dest)
    host_tools=DATA/'kernel-springboard-csidentity-20261109-r1/host-tools'
    os.environ['PATH']=str(host_tools/'usr/bin')+os.pathsep+os.environ['PATH']
    os.environ['BISON_PKGDATADIR']=str(host_tools/'usr/share/bison')
    configure=['cmake','-S',str(OUT/'wrapper/native/darlingserver'),'-B',str(OUT/'build'),'-G','Ninja',
               '-DCMAKE_BUILD_TYPE=Debug','-DCMAKE_C_COMPILER=clang-18','-DCMAKE_CXX_COMPILER=clang++-18',
               '-DDARLING_SERVER_SOURCE='+str(source),'-DBOOTSTRAP_CMDS_SOURCE='+str(OUT/'source/bootstrap_cmds'),
               '-DDARLING_SUPPORT_SOURCE='+str(OUT/'source/support'),'-DXSIM_DORMANT_SERVER_COMPONENTS=OFF',
               '-DXSIM_STARTUP_LOADER_SHA256=c14abf16b844692ddb1f63d5ce4fd9367fbbddaafff40b22b54d02a03aff4106',
               '-DXSIM_MAIN_VERDICT_HEADER='+str(OUT/'source/main-verdict.hpp')]
    run('configure',configure)
    run('server-build',['cmake','--build',str(OUT/'build'),'--target','darlingserver','--parallel','2'],timeout=1200)
    shutil.copyfile(OUT/'build/server/darlingserver',OUT/'darlingserver')
    m=MachO.open(PARENT/'libsystem_kernel.dylib')
    # Retain the predecessor's complete non-dirty raw proc_info path, including
    # its proc_terminate trampoline, without recursively reentering our entry.
    o=m.file_offset(0xb2000)
    if m.data[o:o+5]!=bytes.fromhex('83ff07750e'): raise ValueError('old proc_info continuation changed')
    run('client-compile',['clang-19','--target=x86_64-apple-macos11.0','-std=c11','-O2','-ffreestanding','-fPIC',
                         '-Wall','-Wextra','-Werror','-fno-stack-protector',
                         '-DXSIM_PROC_INFO_CONTINUATION='+str(0xb2000-m.symbols['___linux_syscall'])+'LL',
                         '-DXSIM_ERRNO_DELTA='+str(m.symbols['_errno_linux_to_bsd']-m.symbols['___linux_syscall'])+'LL',
                         '-c',str(ROOT/'native/process_lifecycle.c'),'-o',str(OUT/'process_lifecycle.o')])
    run('client-link',['ld64.lld','-dylib','-arch','x86_64','-platform_version','macos','11.0','11.0',
                       '-install_name',LIBRARY,'-L'+str(PARENT),'-lsystem_kernel',
                       '-L/home/sal/dev/xsim-linux/.cache/darling-root/usr/libexec/darling/usr/lib/system',
                       '-ldyld','-o',str(OUT/'libxsim_process.dylib'),str(OUT/'process_lifecycle.o')])
    shutil.copyfile(OUT/'libxsim_process.dylib',OUT/'libxsim_process_sim.dylib');set_platform(OUT/'libxsim_process_sim.dylib',7)
    binding=bind_client(PARENT/'libsystem_kernel.dylib',OUT/'libsystem_kernel.dylib')
    (OUT/'build-receipt.json').write_text(json.dumps(dict(parent=str(PARENT),parent_sha256=PIN,
        server_baseline_equal=True,binding=binding,configure=configure,container_changes=False,live_run=False,
        source_sha256={n:sha(ROOT/n) for n in INPUTS},
        environment={k:os.environ[k] for k in ['PATH','BISON_PKGDATADIR']}),indent=2)+'\n')


def freeze():
    parent=verify_snapshot(PARENT)
    if sha(PARENT/'snapshot.json')!=PIN: raise ValueError('parent changed')
    receipt=json.loads((OUT/'build-receipt.json').read_text())
    if receipt['source_sha256']!={n:sha(ROOT/n) for n in INPUTS}:
        raise ValueError('source changed since the final build')
    provider=OUT/'provider';provider.mkdir()
    changed=['darlingserver','libsystem_kernel.dylib','libxsim_process.dylib','libxsim_process_sim.dylib']
    for name in parent['files']:
        dest=provider/name;dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(OUT/name if name in changed else PARENT/name,dest)
    for name in changed[2:]: shutil.copyfile(OUT/name,provider/name)
    for name in INPUTS:
        dest=provider/'shutdown-source'/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,dest)
    shutil.copyfile(OUT/'build-receipt.json',provider/'shutdown-build-receipt.json')
    with tarfile.open(provider/'shutdown-server-source.tar.gz','w:gz') as archive:
        archive.add(OUT/'source',arcname='source');archive.add(OUT/'wrapper',arcname='wrapper')
    handoff=json.loads((provider/'handoff.json').read_text())
    handoff.update(kind='Signal generation and process dirty control; offline candidate',
                   predecessor_snapshot_sha256=PIN,qualified_for_receiving=False)
    handoff['host_install_mapping']['libxsim_process.dylib']='/usr/libexec/darling/usr/lib/system/libxsim_process.dylib'
    handoff['overlay_install_mapping']['libxsim_process_sim.dylib']='usr/lib/system/libxsim_process.dylib'
    handoff['host_install_mapping'].update(parent.get('install_additional_host_files',{}))
    handoff['overlay_install_mapping'].update(parent.get('install_additional_overlay_files',{}))
    handoff['limits'] += ['No live Apple run or installation.',
        'Positive registered PID sends have generation-time knotes; group/broadcast and external Linux sends retain handler-time publication.',
        'Dirty flags are stored; no jetsam/idle-aging scheduler is implemented. Sandboxed targets and suspended termination without a policy backend return ENOTSUP.']
    handoff['provider_sha256']={n:sha(provider/n) for n in handoff['host_install_mapping'].keys()|handoff['overlay_install_mapping'].keys()}
    (provider/'handoff.json').write_text(json.dumps(handoff,indent=2)+'\n')
    manifest=dict(parent_snapshot_sha256=PIN,model_id='gpt-6.1-sol',runtime_changed=changed,
                  live_run=False,runtime_apple_files_modified=False,
                  kind='Signal generation and dirty control; offline candidate',installed=False,
                  qualification='10 focused synthetic tests; no original Apple process run',
                  install_additional_host_files={**parent.get('install_additional_host_files',{}),
                      'libxsim_process.dylib':handoff['host_install_mapping']['libxsim_process.dylib']},
                  install_additional_overlay_files={**parent.get('install_additional_overlay_files',{}),
                      'libxsim_process_sim.dylib':handoff['overlay_install_mapping']['libxsim_process_sim.dylib']},
                  source_base_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                  source_sha256=receipt['source_sha256'],
                  files={str(p.relative_to(provider)):sha(p) for p in sorted(provider.rglob('*')) if p.is_file()})
    (provider/'snapshot.json').write_text(json.dumps(manifest,indent=2)+'\n')
    for p in [*provider.rglob('*'),provider]: p.chmod(0o555 if p.is_dir() else 0o444)
    verify_snapshot(provider)
    receipt=dict(path=str(provider),sha256=sha(provider/'snapshot.json'),files=len(manifest['files']))
    (EVIDENCE/'freeze.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt))


if __name__=='__main__':
    {'build':build,'freeze':freeze}[sys.argv[1]]()
