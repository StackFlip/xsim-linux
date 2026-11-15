#!/usr/bin/env python3
"""Verify M1 kernel entry GOT jumps and exact table binding locations."""
import argparse,json,re,struct,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from xsim.macho import MachO

def check(image,rows,bindings):
    m=MachO.open(image);byaddr={}
    for line in bindings.splitlines():
        a=re.search(r'0x([0-9A-Fa-f]+)\s+pointer\s+\S+\s+(\S+)\s+(\S+)',line)
        if a:byaddr[int(a[1],16)]=(a[2],a[3])
    results=[]
    for r in rows:
        if 5<=r['row']<=16:continue
        if r['kind']=='redirect':
            address=m.symbols[r['entry']];off=m.file_offset(address);code=m.data[off:off+6]
            if code[:2]!=b'\xff\x25':raise ValueError(f"row {r['row']}: not GOT jump: {code.hex()}")
            slot=address+6+struct.unpack_from('<i',code,2)[0]
        else:
            table='___bsd_syscall_table' if r['kind']=='syscall table' else '___mach_syscall_table'
            n=re.search(r'\[(\d+)\]',r['entry']) or re.search(r'trap (\d+)',r['entry'])
            slot=m.symbols[table]+8*int(n[1])
        actual=byaddr.get(slot)
        if not actual or actual[1]!=r['symbol']:raise ValueError(f"row {r['row']}: expected {r['symbol']} at {slot:x}, got {actual}")
        results.append(dict(row=r['row'],slot=hex(slot),library=actual[0],symbol=actual[1],verified=True))
    return results

WEAK_ENTRIES = ('_kqueue_impl', '_kevent_impl', '_kevent64_impl',
                '_kqueue_close', '_kqueue_closed_fd', '_kqueue_dup',
                '_os_unfair_lock_lock', '_os_unfair_lock_unlock')

def check_weak_entries(symbol_listing):
    """Entry jumps alone do not preserve dyld weak-definition coalescing."""
    for name in WEAK_ENTRIES:
        matches = [line for line in symbol_listing.splitlines() if line.endswith(' '+name)]
        if len(matches) != 1 or 'weak external' not in matches[0]:
            raise ValueError(f'{name}: accepted provider requires a weak definition')


def check_libc_coalescing(listing):
    for name in WEAK_ENTRIES[:6]:
        if not any('strong' in line and line.split()[-1] == name for line in listing.splitlines()):
            raise ValueError(f'{name}: libc is missing its strong coalescing record; relink libc')

PTHREAD_IMPORTS = tuple('_xsim_pthread_workqueue_'+name for name in
                        ('supported','setup','addthreads','set_event_manager_priority'))
def check_pthread_imports(bindings):
    for symbol in PTHREAD_IMPORTS:
        if not any(line.split() and line.split()[-1]==symbol for line in bindings.splitlines()):
            raise ValueError(f'pthread source hook missing adapter import: {symbol}')


def check_spawn_aliases(symbols):
    """Raw spawn helper addresses in A entered its patched public hooks."""
    for name in ('fork','getgid','getuid','setgid','setuid'):
        public = symbols['_sys_'+name]
        if symbols['_xsim_raw_sys_'+name] != public:
            raise ValueError(name+': spawn helper bypasses public adapter hook')
        if symbols['_xsim_original_sys_'+name] == public:
            raise ValueError(name+': original continuation aliases public hook')


def main():
    p=argparse.ArgumentParser();p.add_argument('image',type=Path);p.add_argument('manifest',type=Path);p.add_argument('output',type=Path);p.add_argument('--libc',type=Path);p.add_argument('--pthread',type=Path);a=p.parse_args()
    if a.pthread:check_pthread_imports(subprocess.check_output(['llvm-objdump-19','--macho','--bind','--lazy-bind',str(a.pthread)],text=True))
    if a.libc:check_libc_coalescing(subprocess.check_output(['llvm-objdump-19','--macho','--weak-bind',str(a.libc)],text=True))
    check_weak_entries(subprocess.check_output(['llvm-nm-19','-m',str(a.image)],text=True))
    check_spawn_aliases(MachO.open(a.image).symbols)
    bindings=subprocess.check_output(['llvm-objdump-19','--macho','--bind',str(a.image)],text=True)
    a.output.with_suffix('.bind.txt').write_text(bindings)
    results=check(a.image,json.loads(a.manifest.read_text()),bindings)
    a.output.write_text(json.dumps(results,indent=2)+'\n');print(f'{len(results)}/87 verified')
if __name__=='__main__':main()
