#!/usr/bin/env python3
"""Reexport the native MIG adapter from a checked copy of Darling's kernel dylib."""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from xsim.macho import MachO

LIBRARY="/usr/lib/system/libxsim_kernel.dylib"
TRAPS=("_mach_eventlink_signal","_mach_eventlink_wait_until",
       "_mach_eventlink_signal_wait_until")
WORK_INTERVAL_FUNCTIONS=tuple("_work_interval_instance_"+name for name in
                             ("alloc","clear","free","set_start","set_deadline",
                              "set_finish","start","update","finish"))


def uleb(value):
    output=bytearray()
    while True:
        byte=value&127
        value>>=7
        output.append(byte|(128 if value else 0))
        if not value:
            return bytes(output)


def set_platform(path, platform):
    """Tag our Mach ABI adapter for its host or simulator loader context."""
    image=MachO.open(path)
    platform_commands={0x24,0x25,0x2f,0x30,0x32}
    commands=[image.data[offset:offset+size] for kind,offset,size in image.commands
              if kind not in platform_commands]
    data=bytearray(image.data)
    content=b"".join(commands)+struct.pack("<6I",0x32,24,platform,0x0d0000,0x0d0000,0)
    if len(content)>image.command_size and any(data[32+image.command_size:32+len(content)]):
        raise ValueError("no empty header space for the platform command")
    data[32:32+max(image.command_size,len(content))]=content.ljust(max(image.command_size,len(content)),b"\0")
    struct.pack_into("<II",data,16,len(commands)+1,len(content))
    MachO(bytes(data))
    path.write_bytes(data)


def patch(original, destination, with_work_interval=False):
    if original.resolve()==destination.resolve():
        raise ValueError("destination must differ from the original")
    image=MachO.open(original)
    redirects=TRAPS+(WORK_INTERVAL_FUNCTIONS if with_work_interval else ())
    if struct.unpack_from("<I", image.data, 12)[0]!=6:
        raise ValueError("expected a dynamic library")
    for kind, offset, size in image.commands:
        if kind in (0xc, 0x8000001f):
            name_offset=struct.unpack_from("<I", image.data, offset+8)[0]
            if image.data[offset+name_offset:offset+size].split(b"\0",1)[0]==LIBRARY.encode():
                raise ValueError("input already loads the adapter")
    size=(24+len(LIBRARY)+1+7)//8*8
    end=32+image.command_size
    first_section=min(struct.unpack_from("<I",image.data,offset+72+48)[0]
                      for kind,offset,command_size in image.commands
                      if kind==0x19 and command_size>=152 and
                      struct.unpack_from("<I",image.data,offset+64)[0])
    if end+size+152>first_section or any(image.data[end:end+size+152]):
        raise ValueError("no safe load-command padding")
    if any(segment.name=="__XSIM_KERN" for segment in image.segments):
        raise ValueError("input already redirects event-link traps")
    command=struct.pack("<6I",0x8000001f,size,24,0,0,0x10000)+LIBRARY.encode()+b"\0"
    output=bytearray(image.data)
    output[end:end+size]=command.ljust(size,b"\0")
    info=next(offset for kind,offset,_ in image.commands if kind==0x80000022)
    bind_offset,bind_size=struct.unpack_from("<II",image.data,info+16)
    if bind_offset>len(image.data) or bind_size>len(image.data)-bind_offset:
        raise ValueError("binding data outside file")
    binds=image.data[bind_offset:bind_offset+bind_size].rstrip(b"\0")
    if not binds or binds[-1]!=0x90:
        raise ValueError("unsupported binding stream termination")
    dependencies=sum(kind in (0xc,0x80000018,0x8000001f,0x80000023)
                     for kind,_,_ in image.commands)
    ordinal=dependencies+1
    segment_index=len(image.segments)-1 # place adapter data before __LINKEDIT
    if ordinal>15 or segment_index>15:
        raise ValueError("adapter binding requires a small library and segment ordinal")
    for index,symbol in enumerate(redirects):
        binds+=bytes([0x10|ordinal,0x40])+symbol.encode()+b"\0"
        binds+=b"\x51\x60\0"+bytes([0x70|segment_index])+uleb(index*8)+b"\x90"
    binds+=b"\0"
    binds=binds.ljust((len(binds)+7)//8*8,b"\0")
    bind_end=bind_offset+bind_size
    growth=len(binds)-bind_size
    output[bind_offset:bind_end]=binds
    offset_fields={2:(8,16),0xb:(32,40,48,56,64,72),
                   0x80000022:(8,16,24,32,40),
                   0x1d:(8,),0x1e:(8,),0x26:(8,),0x29:(8,),0x2b:(8,),0x2e:(8,),
                   0x80000033:(8,),0x80000034:(8,)}
    for kind,offset,_ in image.commands:
        for field in offset_fields.get(kind,()):
            value=struct.unpack_from("<I",output,offset+field)[0]
            if value>=bind_end:
                struct.pack_into("<I",output,offset+field,value+growth)
    struct.pack_into("<I",output,info+20,len(binds))
    linkedit=next(segment for segment in image.segments if segment.name=="__LINKEDIT")
    link_command=next(offset for kind,offset,_ in image.commands
                      if kind==0x19 and image.data[offset+8:offset+24].split(b"\0",1)[0]==b"__LINKEDIT")
    new_link_size=len(output)-linkedit.file_offset
    if max(s.address+s.size for s in image.segments)!=linkedit.address+linkedit.size:
        raise ValueError("linkedit must be the final virtual memory segment")
    link_span=(new_link_size+4095)//4096*4096
    struct.pack_into("<Q",output,link_command+32,link_span)
    struct.pack_into("<Q",output,link_command+48,new_link_size)
    address=linkedit.address
    struct.pack_into("<Q",output,link_command+24,address+4096)
    # Reuse the checked page of file padding before __LINKEDIT. Keeping
    # __LINKEDIT last in both file and memory is required by Darling's dyld.
    file_offset=linkedit.file_offset-4096
    if file_offset<max(s.file_offset+s.file_size for s in image.segments
                       if s.name!="__LINKEDIT") or any(image.data[file_offset:linkedit.file_offset]):
        raise ValueError("no empty file page before linkedit")
    for index,symbol in enumerate(redirects):
        function=image.symbols[symbol]
        offset=image.file_offset(function)
        expected=bytes.fromhex("554889e5")
        if output[offset:offset+4]!=expected:
            raise ValueError(f"unsupported {symbol} prologue; refusing to patch")
        output[offset:offset+8]=b"\xff\x25"+struct.pack("<i",address+index*8-function-6)+b"\x90\x90"
    segment=struct.pack("<II16s4Q4I",0x19,152,b"__XSIM_KERN",address,4096,
                        file_offset,4096,3,3,1,0)
    segment+=struct.pack("<16s16s2Q8I",b"__data",b"__XSIM_KERN",address,len(redirects)*8,
                         file_offset,3,0,0,0,0,0,0)
    updated_linkedit=bytes(output[link_command:link_command+72])
    commands=[]
    for _,offset,command_size in image.commands:
        commands.append(segment if offset==link_command else bytes(output[offset:offset+command_size]))
    commands.extend((command.ljust(size,b"\0"),updated_linkedit))
    content=b"".join(commands)
    output[32:32+len(content)]=content
    struct.pack_into("<II",output,16,len(commands),len(content))
    flags=struct.unpack_from("<I",output,24)[0]
    struct.pack_into("<I",output,24,flags&~0x100000) # MH_NO_REEXPORTED_DYLIBS
    MachO(bytes(output))
    destination.parent.mkdir(parents=True,exist_ok=True)
    destination.write_bytes(output)
    destination.chmod(0o755)
    report={"original":str(original.resolve()),
            "original_sha256":hashlib.sha256(original.read_bytes()).hexdigest(),
            "patched_sha256":hashlib.sha256(output).hexdigest(),
            "reexport":LIBRARY,"architecture":"x86_64",
            "redirected_functions":list(redirects)}
    destination.with_suffix(".json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original",type=Path)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--with-work-interval",action="store_true")
    args=parser.parse_args()
    patch(args.original,args.destination,args.with_work_interval)
