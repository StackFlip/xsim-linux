"""Fail-closed mincore range delta for our frozen Darling client (not Apple)."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from xsim.macho import MachO
from tools.build_filesystem_identity import verify_snapshot
ROOT = Path(__file__).resolve().parents[1]
BASE = Path('/mnt/DATA/xsim-linux-cache/kernel-thread-info-flavor-20261108-r1/provider')
PIN = '1f87be2eaecbadf58ca7d66718fd43327582026241502390398e1519d4f92d11'
START, END = 0x5ce20, 0x5ce80
OLD = bytes.fromhex('554889e54883ec3048897df8488975f0488955e8488b7df8488b75f0488b55e831c04189c14c89c94d89c8c704241b000000e8eb10ffff8945e4837de4000f8d0b0000008b7de4e8c4dafeff8945e4486345e44883c4305dc30f1f8000000000')
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def replacement():
    with tempfile.TemporaryDirectory() as d:
        d=Path(d)
        subprocess.run(['cc','-c',str(ROOT/'native/mincore_range.S'),'-o',str(d/'p.o')],check=True,capture_output=True)
        subprocess.run(['ld','--section-start=.text='+hex(START),'--defsym=_linux_syscall=0x4df42','--defsym=_errno_linux_to_bsd=0x4a930','-e','_xsim_mincore_range',str(d/'p.o'),'-o',str(d/'p')],check=True,capture_output=True)
        subprocess.run(['objcopy','-O','binary','-j','.text',str(d/'p'),str(d/'bin')],check=True,capture_output=True)
        data=(d/'bin').read_bytes()
        if len(data)>END-START: raise ValueError('replacement exceeds function')
        return data.ljust(END-START,b'\x90')
def build(output):
    verify_snapshot(BASE)
    if sha(BASE/'snapshot.json')!=PIN: raise ValueError('base pin mismatch')
    data=(BASE/'libsystem_kernel.dylib').read_bytes(); image=MachO(data)
    if image.symbols['_sys_mincore']!=START or image.symbols['_linux_syscall']!=0x4df42 or image.symbols['_errno_linux_to_bsd']!=0x4a930: raise ValueError('symbol mismatch')
    off=image.file_offset(START)
    if data[off:off+len(OLD)]!=OLD: raise ValueError('mincore preimage mismatch')
    new=replacement(); data=data[:off]+new+data[off+len(new):]
    output=Path(output);output.mkdir()
    for name in json.loads((BASE/'snapshot.json').read_text())['files']:
        shutil.copy2(BASE/name,output/name)
    client=output/'libsystem_kernel.dylib';client.chmod(0o644);client.write_bytes(data)
    (output/'mincore-provenance.json').write_text(json.dumps(dict(source_snapshot_sha256=PIN,source_sha256=sha(ROOT/'native/mincore_range.S'),old=OLD.hex(),new=new.hex(),scope='Range normalization only; existing residency bits and unmapped ENOMEM retained',attribution='Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>'),indent=2)+'\n')
    files={p.name:sha(p) for p in output.iterdir()}
    (output/'snapshot.json').write_text(json.dumps(dict(files=files,source_snapshot_sha256=PIN,runtime_apple_files_modified=False),indent=2)+'\n')
    for p in output.iterdir():p.chmod(0o444)
    output.chmod(0o555);verify_snapshot(output)
    print(sha(output/'snapshot.json'))
if __name__=='__main__':
    import sys
    build(sys.argv[1])
