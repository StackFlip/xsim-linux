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
 address=align(max(s.address+s.size for s in image.segments));trampoline=address+0x1000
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
 segment=bytearray(4096+13);segment[:len(payload)]=payload;segment[4096:]=prologue+b'\xe9'+struct.pack('<i',entry+8-(trampoline+13))
 output=bytearray(data);output[offset:offset+8]=b'\xe9'+struct.pack('<i',address-(entry+5))+b'\x90'*3
 file_offset=align(len(data));command=struct.pack('<II16s4Q4I',0x19,72,b'__XSIM_FCNTL',address,align(len(segment)),file_offset,len(segment),5,5,0,0)
 output[end:end+72]=command;struct.pack_into('<II',output,16,image.command_count+1,image.command_size+72)
 output.extend(b'\0'*(file_offset-len(output)));output.extend(segment);MachO(bytes(output))
 destination.parent.mkdir(parents=True,exist_ok=True);destination.write_bytes(output)
 report=dict(original=str(original),original_sha256=BASE,patched_sha256=hashlib.sha256(output).hexdigest(),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),fcntl_address=entry,entry_address=address,trampoline_address=trampoline,payload_size=len(payload),procedure='tools/patch_darling_dyld.py checked eight-byte prologue and trampoline',apple_files_modified=False)
 destination.with_suffix('.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('original',type=Path);p.add_argument('destination',type=Path);p.add_argument('--build',type=Path,required=True);a=p.parse_args();patch(a.original,a.destination,a.build)
