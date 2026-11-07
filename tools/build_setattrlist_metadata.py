"""Narrow frozen Darling delta: advisory birthtime and truthful unsupported metadata.

XNU bsd/vfs/kpi_vfs.c:3136-3140,3210-3339 ignores unsupported
nonsecurity attributes; :3117-3122 rejects unavailable extended security.
No Apple file is an input or output.
"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from xsim.macho import MachO

CLIENT_SHA = '85882aba9e592206de012c9466299e508d00411cae118e9954556bca11427d50'
REGIONS = ((0x68500,0x685e3,-0x1070,-0x1058,-0x1080,0x6887a),
           (0x6738e,0x67444,-0x68,-0x58,-0x78,0x67699))

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def region(start,end,attr,result,size,epilogue):
    # Preserve the existing supported operations and their order. Validate
    # every bitmap before handling advisory birthtime. Never report security
    # or other unsupported metadata as stored.
    assembly=f''' .text
.org {start}
mov {attr}(%rbp), %rcx
mov 4(%rcx), %eax
test $0xae3800ff, %eax
jnz invalid
mov 8(%rcx), %edx
or 12(%rcx), %edx
or 16(%rcx), %edx
or 20(%rcx), %edx
jnz invalid
test $0xfffde9ff, %eax
jnz unsupported
xor %edx, %edx
test $0x200, %eax
jz 1f
add $16, %edx
1: test $0x400, %eax
jz 2f
add $16, %edx
2: test $0x1000, %eax
jz 3f
add $16, %edx
3: test $0x20000, %eax
jz 4f
add $4, %edx
4: cmp %rdx, {size}(%rbp)
jb invalid
jmp done
unsupported: movq $-45, {result}(%rbp)
jmp finish
invalid: movq $-22, {result}(%rbp)
jmp finish
.org {end},0x90
done:
.org {epilogue},0x90
finish:
'''
    with tempfile.TemporaryDirectory() as d:
        p=Path(d); (p/'p.s').write_text(assembly)
        subprocess.run(['cc','-c',str(p/'p.s'),'-o',str(p/'p.o')],check=True,capture_output=True)
        subprocess.run(['objcopy','-O','binary','-j','.text',str(p/'p.o'),str(p/'p.bin')],check=True,capture_output=True)
        return (p/'p.bin').read_bytes()[start:end]

def client_delta(data):
    if hashlib.sha256(data).hexdigest()!=CLIENT_SHA:
        raise ValueError('expected frozen b02c3621 Darling client')
    image=MachO(data); out=bytearray(data)
    for args in REGIONS:
        start,end,*_=args; off=image.file_offset(start)
        out[off:off+end-start]=region(*args)
    return bytes(out)

def build(source,output):
    source,output=Path(source),Path(output)
    manifest=json.loads((source/'snapshot.json').read_text())
    for name,digest in manifest['files'].items():
        if sha(source/name)!=digest: raise ValueError('source mismatch: '+name)
    data=client_delta((source/'libsystem_kernel.dylib').read_bytes())
    output.mkdir(parents=True,exist_ok=False)
    for name in manifest['files']:
        target=output/name; target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source/name,target)
        target.chmod(0o555 if (source/name).stat().st_mode&0o111 else 0o444)
    target=output/'libsystem_kernel.dylib'; target.chmod(0o644); target.write_bytes(data); target.chmod(0o444)
    files={str(p.relative_to(output)):sha(p) for p in sorted(output.rglob('*')) if p.is_file()}
    (output/'snapshot.json').write_text(json.dumps(dict(kind='setattrlist metadata delta',files=files,source_snapshot_sha256=sha(source/'snapshot.json'),runtime_apple_files_modified=False),indent=2)+'\n')
    (output/'snapshot.json').chmod(0o444)
    for p in sorted(output.rglob('*'),reverse=True):
        if p.is_dir():p.chmod(0o555)
    output.chmod(0o555)
    return sha(output/'snapshot.json')

if __name__=='__main__':
    import sys
    print(build(*sys.argv[1:]))
