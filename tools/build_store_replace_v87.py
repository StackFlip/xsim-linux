"""Reproduce v86, rebuild its filesystem object and bind Darwin syscall488."""
import json
from pathlib import Path
import shutil
import struct

from tools.build_filesystem_identity import ROOT, sha, verify_snapshot
from tools.build_catalog_bulk_v86 import without_uuid
from tools.observe_native_getcwd import record
from tools.patch_darling_kernel import LIBRARY, set_platform, uleb
from xsim.macho import MachO

CACHE=Path('/mnt/DATA/xsim-linux-cache')
BASE=CACHE/'native-catalog-bulk-v86/snapshot'
PIN='bbbbf3c254f1434ad6d8a83c8820df76eb3e1c4139a7ae25304a61d6521c305c'
WORK=CACHE/'native-store-replace-v87'


def bind_rename(original,destination,number=488,target="_xsim_sys_renameatx_np",base=BASE):
    """Add one dyld binding to an empty slot in the pinned authored client."""
    if original.resolve()==destination.resolve():raise ValueError('separate output required')
    if sha(original)!=sha(base/'libsystem_kernel.dylib'):raise ValueError('unexpected host client')
    m=MachO.open(original);data=bytearray(m.data)
    address=m.symbols['___bsd_syscall_table']+number*8
    if struct.unpack_from('<Q',data,m.file_offset(address))[0]:raise ValueError('syscall488 is not empty')
    segment=next(i for i,s in enumerate(m.segments) if s.address<=address<s.address+s.file_size)
    ordinal=0;adapter=None
    for kind,offset,size in m.commands:
        if kind in (0xc,0x80000018,0x8000001f,0x80000023):
            ordinal+=1;n=struct.unpack_from('<I',data,offset+8)[0]
            if data[offset+n:offset+size].split(b'\0',1)[0]==LIBRARY.encode():adapter=ordinal
    if adapter is None or adapter>15 or segment>15:raise ValueError('missing small adapter ordinal')
    info=next(o for k,o,_ in m.commands if k==0x80000022)
    offset,size=struct.unpack_from('<II',data,info+16)
    binds=bytes(data[offset:offset+size]).rstrip(b'\0')
    if not binds or binds[-1]!=0x90:raise ValueError('unsupported bind termination')
    added=bytes([0x10|adapter,0x40])+target.encode()+b'\0\x51\x60\0'
    added+=bytes([0x70|segment])+uleb(address-m.segments[segment].address)+b'\x90'
    binds+=added+b'\0';binds=binds.ljust((len(binds)+7)//8*8,b'\0')
    end=offset+size;growth=len(binds)-size;data[offset:end]=binds
    fields={2:(8,16),0xb:(32,40,48,56,64,72),0x80000022:(8,16,24,32,40),
            0x1d:(8,),0x1e:(8,),0x26:(8,),0x29:(8,),0x2b:(8,),0x2e:(8,),0x80000033:(8,),0x80000034:(8,)}
    for kind,o,_ in m.commands:
        for field in fields.get(kind,()):
            value=struct.unpack_from('<I',data,o+field)[0]
            if value>=end:struct.pack_into('<I',data,o+field,value+growth)
    struct.pack_into('<I',data,info+20,len(binds))
    link=next(s for s in m.segments if s.name=='__LINKEDIT')
    command=next(o for k,o,_ in m.commands if k==0x19 and data[o+8:o+24].rstrip(b'\0')==b'__LINKEDIT')
    size=len(data)-link.file_offset
    struct.pack_into('<Q',data,command+48,size);struct.pack_into('<Q',data,command+32,(size+4095)//4096*4096)
    result=MachO(bytes(data))
    # No code, existing slot, symbol address, or earlier binding may change.
    if result.symbols!=m.symbols:raise ValueError('symbol addresses changed')
    if result.data[m.file_offset(address):m.file_offset(address)+8]!=bytes(8):raise ValueError('slot bytes changed')
    destination.write_bytes(data)
    return dict(number=number,address=address,target=target,adapter_ordinal=adapter,
                added_bind_hex=added.hex(),original_sha256=sha(original),patched_sha256=sha(destination))


def build():
    if sha(BASE/'snapshot.json')!=PIN:raise ValueError('v86 input changed')
    verify_snapshot(BASE)
    output=WORK/'adapter-build';shutil.copytree(BASE/'catalog-build',output)
    for p in [output,*output.rglob('*')]:p.chmod(0o755 if p.is_dir() else 0o644)
    prior=json.loads((output/'catalog-build.json').read_text())
    old=str(Path(prior['commands'][0][-1]).parent)
    commands=[[arg.replace(old,str(output)) for arg in c] for c in prior['commands']]
    expected={str(p.relative_to(output)):sha(p) for p in output.rglob('*.o') if p.name!='filesystem.o'}
    def link(label):
        set_platform(output/'libxsim_kernel_base_sim.dylib',1)
        for i,c in enumerate(commands[1:]):record(output,label+'-link-'+str(i),c).check_returncode()
        set_platform(output/'libxsim_kernel_sim.dylib',7);set_platform(output/'libxsim_kernel_base_sim.dylib',7)
    record(output,'v86-baseline-compile',commands[0]).check_returncode()
    if sha(output/'filesystem.o')!=prior['filesystem_object_sha256']:raise ValueError('v86 object differs')
    link('v86-baseline')
    for name in ('libxsim_kernel.dylib','libxsim_kernel_sim.dylib'):
        if without_uuid(output/name)!=without_uuid(BASE/name):raise ValueError('v86 link differs: '+name)
        shutil.copyfile(output/name,output/('v86-baseline-'+name))
    shutil.copyfile(ROOT/'native/filesystem.c',output/'source/filesystem.c')
    record(output,'v87-compile',commands[0]).check_returncode();link('v87')
    if expected!={str(p.relative_to(output)):sha(p) for p in output.rglob('*.o') if p.name!='filesystem.o'}:raise ValueError('unrelated object changed')
    binding=bind_rename(BASE/'libsystem_kernel.dylib',output/'libsystem_kernel.dylib')
    receipt=dict(predecessor_snapshot=str(BASE),predecessor_snapshot_sha256=PIN,
                 baseline_object_reproduced=True,baseline_link_equal_except_uuid=True,
                 unchanged_objects=expected,commands=commands,source_sha256=sha(output/'source/filesystem.c'),
                 filesystem_object_sha256=sha(output/'filesystem.o'),rename_binding=binding,
                 changed_roles=['libxsim_kernel.dylib','libxsim_kernel_sim.dylib','libsystem_kernel.dylib'])
    (output/'store-build.json').write_text(json.dumps(receipt,indent=2)+'\n')
    return receipt


if __name__=='__main__':print(json.dumps(build(),indent=2))
