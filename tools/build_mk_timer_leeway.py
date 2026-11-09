"""Offline trap-95 build and freeze on the authenticated pending-call provider."""
from pathlib import Path
import json
import os
import shutil
import struct
import subprocess
import sys
import time
from tools.build_filesystem_identity import ROOT, sha, verify_snapshot, protocol_table
from tools.build_semaphore_wait_result_v90_server import inventory
from tools.patch_darling_kernel import uleb, set_platform
from xsim.macho import MachO

DATA = Path('/mnt/DATA/xsim-linux-cache')
BASE = DATA / 'kernel-pending-call-overwrite-20261109-r1'
WORK = DATA / 'kernel-mk-timer-arm-leeway-20261109-r1'
PARENT = BASE / 'provider-final'
PIN = 'f6b20f0e0c21a7bb08a6dd22a3b27e768cd9d1e003a4115a740736d8d06a83fa'
EVIDENCE = ROOT / '.cache/evidence/kernel-mk-timer-arm-leeway-20261109-r1'
LIBRARY = '/usr/lib/system/libxsim_mk_timer.dylib'


def run(label, command, **kwargs):
    start = time.monotonic()
    result = subprocess.run(command, capture_output=True, text=True, **kwargs)
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    (EVIDENCE / (label + '.stdout')).write_text(result.stdout)
    (EVIDENCE / (label + '.stderr')).write_text(result.stderr)
    (EVIDENCE / (label + '.json')).write_text(json.dumps(dict(command=command,
        exit_code=result.returncode, elapsed_seconds=time.monotonic()-start), indent=2)+'\n')
    result.check_returncode()
    return result


def bind_client(original, destination):
    """Append one library binding to empty Mach slot 95; keep all code unchanged."""
    if sha(original) != json.loads((PARENT/'snapshot.json').read_text())['files']['libsystem_kernel.dylib']:
        raise ValueError('unexpected parent client')
    m = MachO.open(original)
    data = bytearray(m.data)
    address = m.symbols['___mach_syscall_table'] + 95*8
    if data[m.file_offset(address):m.file_offset(address)+8] != bytes(8):
        raise ValueError('trap95 already populated')
    end_header = 32 + m.command_size
    name = LIBRARY.encode()
    size = (24 + len(name) + 1 + 7)//8*8
    first_section = min(struct.unpack_from('<I', data, o+72+48)[0]
                        for k,o,n in m.commands if k==0x19 and n>=152 and struct.unpack_from('<I', data,o+64)[0])
    if end_header+size>first_section or any(data[end_header:end_header+size]):
        raise ValueError('no load command padding')
    cmd = struct.pack('<6I',0xc,size,24,0,0x10000,0x10000)+name+b'\0'
    data[end_header:end_header+size] = cmd.ljust(size,b'\0')
    struct.pack_into('<II',data,16,m.command_count+1,m.command_size+size)
    ordinal = 1 + sum(k in (0xc,0x80000018,0x8000001f,0x80000023) for k,_,_ in m.commands)
    segment = next(i for i,s in enumerate(m.segments) if s.address<=address<s.address+s.file_size)
    if ordinal>15 or segment>15: raise ValueError('large binding ordinal unsupported')
    info=next(o for k,o,_ in m.commands if k==0x80000022)
    offset,length=struct.unpack_from('<II',data,info+16)
    binds=bytes(data[offset:offset+length]).rstrip(b'\0')
    if not binds or binds[-1]!=0x90: raise ValueError('unsupported bind termination')
    added=bytes([0x10|ordinal,0x40])+b'_xsim_mk_timer_arm_leeway\0\x51\x60\0'
    added+=bytes([0x70|segment])+uleb(address-m.segments[segment].address)+b'\x90'
    binds=(binds+added+b'\0');binds=binds.ljust((len(binds)+7)//8*8,b'\0')
    end=offset+length;growth=len(binds)-length;data[offset:end]=binds
    fields={2:(8,16),0xb:(32,40,48,56,64,72),0x80000022:(8,16,24,32,40),
            0x1d:(8,),0x1e:(8,),0x26:(8,),0x29:(8,),0x2b:(8,),0x2e:(8,),0x80000033:(8,),0x80000034:(8,)}
    for k,o,_ in m.commands:
        for field in fields.get(k,()):
            val=struct.unpack_from('<I',data,o+field)[0]
            if val>=end:struct.pack_into('<I',data,o+field,val+growth)
    struct.pack_into('<I',data,info+20,len(binds))
    link=next(s for s in m.segments if s.name=='__LINKEDIT')
    lc=next(o for k,o,_ in m.commands if k==0x19 and data[o+8:o+24].rstrip(b'\0')==b'__LINKEDIT')
    length=len(data)-link.file_offset
    struct.pack_into('<Q',data,lc+48,length);struct.pack_into('<Q',data,lc+32,(length+4095)//4096*4096)
    new=MachO(bytes(data))
    assert new.symbols==m.symbols
    for s in m.segments:
        if s.name not in ('__LINKEDIT','__TEXT'):
            assert new.data[s.file_offset:s.file_offset+s.file_size]==m.data[s.file_offset:s.file_offset+s.file_size]
    # Mach-O headers live in __TEXT; every byte after the first section stays identical.
    assert new.data[first_section:offset]==m.data[first_section:offset]
    destination.write_bytes(data)
    return dict(address=address,ordinal=ordinal,library=LIBRARY,target='_xsim_mk_timer_arm_leeway',added_bind_hex=added.hex())


def prepare():
    verify_snapshot(PARENT)
    assert sha(PARENT/'snapshot.json')==PIN
    manifest=json.loads((PARENT/'build-provenance.json').read_text())
    before=inventory(BASE/'source')
    assert before==manifest['pending_call_source_after']
    WORK.mkdir(exist_ok=True)
    if (WORK/'source').exists(): raise ValueError('source already exists')
    for name in ('source','wrapper'):
        run('copy-'+name,['cp','-a','--reflink=auto',str(BASE/name),str(WORK/name)])
    run('patch',['patch','--batch','--fuzz=0','-p1','-d',str(WORK/'source/darlingserver'),'-i',str(ROOT/'native/patches/darlingserver-mk-timer-arm-leeway.patch')])
    old=protocol_table(BASE/'source/darlingserver/scripts/generate-rpc-wrappers.py',WORK/'old-protocol')
    new=protocol_table(WORK/'source/darlingserver/scripts/generate-rpc-wrappers.py',WORK/'protocol')
    assert {k:v for k,v in new.items() if k in old}==old
    assert set(new)-set(old)=={'mk_timer_arm_leeway'}
    assert new['mk_timer_arm_leeway']==old['filesystem_identity']+1
    (WORK/'protocol-check.json').write_text(json.dumps(dict(old=old,new=new),indent=2)+'\n')


def build_server():
    manifest=json.loads((PARENT/'build-provenance.json').read_text())
    after=inventory(WORK/'source')
    before=manifest['pending_call_source_after']
    assert set(before)==set(after)
    assert [k for k in before if before[k]!=after[k]]==['darlingserver/scripts/generate-rpc-wrappers.py']
    command=[arg.replace(str(BASE),str(WORK)) for arg in manifest['pending_call_configure']]
    env=dict(os.environ,PATH=str(DATA/'kernel-springboard-csidentity-20261109-r1/host-tools/usr/bin')+os.pathsep+os.environ['PATH'],BISON_PKGDATADIR=str(DATA/'kernel-springboard-csidentity-20261109-r1/host-tools/usr/share/bison'))
    run('configure',command,env=env)
    run('build-server',['cmake','--build',str(WORK/'build'),'--target','darlingserver','--parallel','4'],env=env)
    manifest.update(timer_parent_sha256=PIN,timer_source_after=after,timer_configure=command,
                    binary=str(WORK/'build/server/darlingserver'),binary_sha256=sha(WORK/'build/server/darlingserver'))
    (WORK/'build/build-provenance.json').write_text(json.dumps(manifest,indent=2)+'\n')


def build_client():
    d=WORK/'client';d.mkdir(exist_ok=True)
    image=MachO.open(PARENT/'libsystem_kernel.dylib')
    full=(WORK/'protocol/rpc.c').read_text()
    prefix=full[:full.index('int dserver_rpc_explicit_checkin(')]
    body=full[full.index('int dserver_rpc_explicit_mk_timer_arm_leeway('):]
    (d/'rpc.c').write_text(prefix+body)
    shutil.copy2(ROOT/'native/mk_timer_arm_leeway.c',d/'entry.c')
    tree=ROOT/'.cache/evidence/workqueue-source/header-tree'
    include=tree/'Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk/usr/include'
    definitions=include/'darling/emulation/linux_premigration/resources/dserver-rpc-defs.h'
    flags=['--target=x86_64-apple-macos11.0','-std=gnu11','-O2','-fPIC','-fno-stack-protector','-nostdinc','-D_DARWIN_C_SOURCE','-DDARLING','-Wno-nullability-completeness','-Wno-expansion-to-defined','-Wno-macro-redefined','-Wno-availability','-Wno-error=int-conversion',
        '-I'+str(WORK/'protocol'),'-I'+str(include),'-I'+str(tree/'src/external/xnu'),
        '-I'+str(WORK/'source/darlingserver/include'),
        '-I'+str(ROOT/'.cache/large/native-mldr-lifecycle-reproducible/source/elfcalls'),
        '-I'+str(ROOT/'.cache/large/native-watchports-v22-server-build/src/startup'),
        '-isystem',subprocess.check_output(['clang-19','-print-resource-dir'],text=True).strip()+'/include',
        '-DXSIM_LIBKERNEL_FUNCTIONS_DELTA='+str(image.symbols['__libkernel_functions']-image.symbols['___linux_syscall'])]
    helpers={};objects=[]
    for stem in ('rpc','entry'):
        src=d/(stem+'.c');obj=d/(stem+'.o');extra=['-include',str(definitions)] if stem=='rpc' else []
        run('client-'+stem+'-initial',['clang-19',*flags,*extra,'-c',str(src),'-o',str(obj)])
        names=[line.split()[-1] for line in subprocess.check_output(['llvm-nm-19','--undefined-only',str(obj)],text=True).splitlines() if line.strip()]
        aliases={}
        for name in names:
            if name=='___linux_syscall' or name=='_dserver_rpc_mk_timer_arm_leeway':continue
            if name not in image.symbols:raise ValueError('unresolved helper '+name)
            aliases[name[1:]]='xsim_timer_raw_'+name[1:]
            helpers[aliases[name[1:]]]=image.symbols[name]-image.symbols['___linux_syscall']
        run('client-'+stem+'-preprocess',['clang-19',*flags,*extra,*['-D'+k+'='+v for k,v in aliases.items()],'-E',str(src),'-o',str(d/(stem+'.i'))])
        run('client-'+stem+'-compile',['clang-19','--target=x86_64-apple-macos11.0','-O2','-fPIC','-fno-stack-protector','-Wno-error=int-conversion','-x','cpp-output','-c',str(d/(stem+'.i')),'-o',str(obj)])
        objects.append(str(obj))
    asm=d/'helpers.S'
    asm.write_text('.text\n'+''.join(f'.globl _{n}\n.private_extern _{n}\n_{n}:\n movq ___linux_syscall@GOTPCREL(%rip), %r11\n addq ${delta}, %r11\n jmp *%r11\n' for n,delta in sorted(helpers.items())))
    run('client-helpers',['clang-19','--target=x86_64-apple-macos11.0','-c',str(asm),'-o',str(d/'helpers.o')]);objects.append(str(d/'helpers.o'))
    run('client-link',['ld64.lld','-dylib','-arch','x86_64','-platform_version','macos','11.0','11.0','-install_name',LIBRARY,'-L'+str(PARENT),'-lsystem_kernel','-o',str(d/'libxsim_mk_timer.dylib'),*objects])
    shutil.copy2(d/'libxsim_mk_timer.dylib',d/'libxsim_mk_timer_sim.dylib')
    set_platform(d/'libxsim_mk_timer_sim.dylib',7)
    binding=bind_client(PARENT/'libsystem_kernel.dylib',d/'libsystem_kernel.dylib')
    (d/'client-provenance.json').write_text(json.dumps(dict(binding=binding,helpers=helpers,files={p.name:sha(p) for p in d.iterdir() if p.is_file()}),indent=2)+'\n')


def freeze():
    verify_snapshot(PARENT);assert sha(PARENT/'snapshot.json')==PIN
    out=WORK/'provider-final';out.mkdir()
    replacements={'darlingserver':WORK/'build/server/darlingserver','build-provenance.json':WORK/'build/build-provenance.json','libsystem_kernel.dylib':WORK/'client/libsystem_kernel.dylib'}
    for name in json.loads((PARENT/'snapshot.json').read_text())['files']:
        dest=out/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(replacements.get(name,PARENT/name),dest)
    for src in (WORK/'client/libxsim_mk_timer.dylib',WORK/'client/libxsim_mk_timer_sim.dylib',WORK/'client/client-provenance.json',WORK/'protocol-check.json',ROOT/'native/patches/darlingserver-mk-timer-arm-leeway.patch',ROOT/'native/mk_timer_arm_leeway.c',Path(__file__),ROOT/'tests/test_mk_timer_leeway.py',ROOT/'tests/fixtures/mk_timer_host.c'):
        shutil.copy2(src,out/src.name)
    for name in ('client','protocol'):
        shutil.copytree(WORK/name,out/('mk-timer-'+name))
    manifest=dict(parent_snapshot_sha256=PIN,source_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),model_id='gpt-6.1-sol',runtime_apple_files_modified=False,runtime_changed=['darlingserver','libsystem_kernel.dylib','libxsim_mk_timer.dylib','libxsim_mk_timer_sim.dylib'],
        install_additional_host_files={'libxsim_mk_timer.dylib':'/usr/libexec/darling/usr/lib/system/libxsim_mk_timer.dylib'},
        install_additional_overlay_files={'libxsim_mk_timer_sim.dylib':'usr/lib/system/libxsim_mk_timer.dylib'},
        verifier_canonical_path=str(DATA/'kernel-springboard-csidentity-20261109-r1/toolchain'),
        files={str(p.relative_to(out)):sha(p) for p in sorted(out.rglob('*')) if p.is_file()})
    (out/'snapshot.json').write_text(json.dumps(manifest,indent=2)+'\n')
    for p in [*out.rglob('*'),out]:p.chmod(p.stat().st_mode&~0o222)
    verify_snapshot(out)
    print(json.dumps(dict(snapshot=str(out),sha256=sha(out/'snapshot.json'))))


if __name__=='__main__':
    {'prepare':prepare,'server':build_server,'client':build_client,'freeze':freeze}[sys.argv[1]]()
