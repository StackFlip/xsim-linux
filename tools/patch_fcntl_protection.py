#!/usr/bin/env python3
"""Add commands 63/64 to our pinned Darling kernel, retaining every other path.

Uses the checked-prologue/trampoline procedure of patch_darling_dyld.py.
The input is project-built Darling code, never an Apple runtime image.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from xsim.macho import MachO
from tools.patch_darling_dyld import align
BASE='276cff0b77a404baab222659e9c2f9b48e580c97544c0fd3240f59abc54cc52d'
def patch(original,destination,build):
 data=original.read_bytes()
 if hashlib.sha256(data).hexdigest()!=BASE:raise ValueError('requires frozen v84 Darling kernel input')
 image=MachO(data);entry=image.symbols['_sys_fcntl_nocancel'];offset=image.file_offset(entry)
 prologue=bytes.fromhex('554889e54883ec60')
 if data[offset:offset+8]!=prologue:raise ValueError('unexpected fcntl prologue')
 end=32+image.command_size
 if end+72>4096 or any(data[end:end+72]):raise ValueError('no checked load-command padding')
 # Keep __LINKEDIT last in both load-command and mapping order. Insert the
 # executable pages before it and move its file-offset metadata together.
 linkedit=next(s for s in image.segments if s.name=='__LINKEDIT')
 address=linkedit.address;trampoline=address+0x1000
 if address%4096 or linkedit.file_offset%4096:raise ValueError('unaligned __LINKEDIT')
 link_command=next(o for k,o,s in image.commands if k==0x19 and data[o+8:o+24].rstrip(b'\0')==b'__LINKEDIT')
 if link_command+72!=end:raise ValueError('__LINKEDIT must be the final load command')
 build.mkdir(parents=True,exist_ok=True)
 source=build/'fcntl_protection.c';source.write_bytes((ROOT/'native/fcntl_protection.c').read_bytes())
 flags=['-O2','-std=c11','-Wall','-Wextra','-Werror','-fPIC','-ffreestanding','-fno-builtin','-fno-stack-protector','-fno-asynchronous-unwind-tables','-fno-unwind-tables','-fvisibility=hidden','-mno-red-zone']
 subprocess.run(['cc',*flags,f'-DXSIM_ENTRY_ADDRESS={address}ULL',f'-DXSIM_TRAMPOLINE_ADDRESS={trampoline}ULL','-c',str(source),'-o',str(build/'payload.o')],check=True)
 script=build/'payload.ld';script.write_text(f'SECTIONS {{ . = {address}; .text : {{ *(.text.xsim.entry) *(.text*) }} .rodata : {{ *(.rodata*) }} /DISCARD/ : {{ *(.comment) *(.note*) *(.eh_frame*) }} }}\n')
 subprocess.run(['ld','--no-undefined','-nostdlib','-T',str(script),'-e','xsim_fcntl_protection','-o',str(build/'payload.elf'),str(build/'payload.o')],check=True)
 subprocess.run(['objcopy','-O','binary',str(build/'payload.elf'),str(build/'payload.bin')],check=True)
 payload=(build/'payload.bin').read_bytes();assert len(payload)<4096
 symbols=subprocess.check_output(['nm','-n',str(build/'payload.elf')],text=True)
 assert next(int(l.split()[0],16) for l in symbols.splitlines() if l.split()[-1]=='xsim_fcntl_protection')==address
 # dyld rejects executable segments whose file and VM sizes differ. Back
 # both pages with file bytes, including the padding after the trampoline.
 segment=bytearray(align(4096+13));segment[:len(payload)]=payload;segment[4096:4096+13]=prologue+b'\xe9'+struct.pack('<i',entry+8-(trampoline+13))
 output=bytearray(data);output[offset:offset+8]=b'\xe9'+struct.pack('<i',address-(entry+5))+b'\x90'*3
 file_offset=linkedit.file_offset;command=struct.pack('<II16s4Q4I',0x19,72,b'__XSIM_FCNTL',address,len(segment),file_offset,len(segment),5,5,0,0)
 for kind,off,size in image.commands:
  fields=({0x80000022:(8,16,24,32,40),0x22:(8,16,24,32,40),0x2:(8,16),0xb:(32,40,48,56,64,72),0x1e:(8,),0x26:(8,),0x29:(8,)}).get(kind,())
  for field in fields:
   value=struct.unpack_from('<I',output,off+field)[0]
   if value:
    if not file_offset<=value<len(data):raise ValueError('unexpected non-linkedit file offset')
    struct.pack_into('<I',output,off+field,value+len(segment))
 struct.pack_into('<Q',output,link_command+24,linkedit.address+len(segment))
 struct.pack_into('<Q',output,link_command+40,file_offset+len(segment))
 output[link_command+72:link_command+144]=output[link_command:link_command+72]
 output[link_command:link_command+72]=command
 struct.pack_into('<II',output,16,image.command_count+1,image.command_size+72)
 output[file_offset:file_offset]=segment;MachO(bytes(output))
 destination.parent.mkdir(parents=True,exist_ok=True);destination.write_bytes(output)
 report=dict(original=str(original),original_sha256=BASE,patched_sha256=hashlib.sha256(output).hexdigest(),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),fcntl_address=entry,entry_address=address,trampoline_address=trampoline,payload_size=len(payload),segment_vm_size=len(segment),segment_file_size=len(segment),segment_file_offset=file_offset,procedure='tools/patch_darling_dyld.py checked eight-byte prologue and trampoline; page-aligned fully file-backed executable segment',apple_files_modified=False)
 destination.with_suffix('.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('original',type=Path);p.add_argument('destination',type=Path);p.add_argument('--build',type=Path,required=True);a=p.parse_args();patch(a.original,a.destination,a.build)
