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

DISPLAY_BASE_SHA = '46f6160404cf871e976b520e00ff854059785526e8aba507e7b5f32dcc0a0b83'
DISPLAY_CLIENT_SHA = 'c09149d27772682f7e96f8e8d4e439acdc5010bdb1dec305b9137eb1dd9bb793'
# Exact preimages, shared by the independently pinned bootstrap/display bases.
OLD_REGIONS = tuple(bytes.fromhex(x) for x in (
    (
        '488b8590efffff8b40042500140200488b8d90efffff3b41040f841000000048c785a8efffffeaff'
        'ffffe94b030000488b8590efffff8b400883e000488b8d90efffff3b41080f841000000048c785a8'
        'efffffeaffffffe91e030000488b8590efffff8b400c83e000488b8d90efffff3b410c0f84100000'
        '0048c785a8efffffeaffffffe9f1020000488b8590efffff8b401083e000488b8d90efffff3b4110'
        '0f841000000048c785a8efffffeaffffffe9c4020000488b8590efffff8b401483e000488b8d90ef'
        'ffff3b41140f841000000048c785a8efffffeaffffffe997020000'
    ),
    (
        '488b45988b40042500140200488b4d983b41040f840d00000048c745a8eaffffffe9e5020000488b'
        '45988b400883e000488b4d983b41080f840d00000048c745a8eaffffffe9c1020000488b45988b40'
        '0c83e000488b4d983b410c0f840d00000048c745a8eaffffffe99d020000488b45988b401083e000'
        '488b4d983b41100f840d00000048c745a8eaffffffe979020000488b45988b401483e000488b4d98'
        '3b41140f840d00000048c745a8eaffffffe955020000'
    ),
))
NEW_REGIONS = tuple(bytes.fromhex(x) for x in (
    (
        '488b8d90efffff8b4104a9ff0038ae755d8b51080b510c0b51100b5114754fa9ffe9fdff753831d2'
        'a900020000740383c210a900040000740383c210a900100000740383c210a900000200740383c204'
        '48399580efffff7215e98500000048c785a8efffffd3ffffffe90c03000048c785a8efffffeaffff'
        'ffe9fc02000090909090909090909090909090909090909090909090909090909090909090909090'
        '90909090909090909090909090909090909090909090909090909090909090909090909090909090'
        '909090909090909090909090909090909090909090909090909090'
    ),
    (
        '488b4d988b4104a9ff0038ae75548b51080b510c0b51100b51147546a9ffe9fdff753231d2a90002'
        '0000740383c210a900040000740383c210a900100000740383c210a900000200740383c204483955'
        '88720feb6148c745a8d3ffffffe9a902000048c745a8eaffffffe99c020000909090909090909090'
        '90909090909090909090909090909090909090909090909090909090909090909090909090909090'
        '90909090909090909090909090909090909090909090'
    ),
))
BASES = {CLIENT_SHA: (REGIONS, OLD_REGIONS, NEW_REGIONS),
         DISPLAY_BASE_SHA: (tuple(REGIONS), tuple(OLD_REGIONS), tuple(NEW_REGIONS)),
         DISPLAY_CLIENT_SHA: (tuple(REGIONS), tuple(OLD_REGIONS), tuple(NEW_REGIONS))}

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
    pin = BASES.get(hashlib.sha256(data).hexdigest())
    if pin is None:
        raise ValueError('expected a pinned Darling client')
    image=MachO(data); out=bytearray(data)
    for args, old, new in zip(*pin):
        start,end,*_=args; off=image.file_offset(start)
        if data[off:off+end-start] != old:
            raise ValueError('unexpected setattrlist validation bytes')
        out[off:off+end-start]=new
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
