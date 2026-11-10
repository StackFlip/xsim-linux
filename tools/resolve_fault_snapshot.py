"""Resolve captured PCs through proc mappings and original Mach-O segments."""
import bisect
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

HOST = Path('/mnt/DATA/xsim-linux-cache/host-runtime-mount')


def macho_layout(path):
    with open(path, 'rb') as f:
        head = f.read(8)
        base = 0
        if head[:4] == b'\xca\xfe\xba\xbe':
            count = struct.unpack('>I', head[4:])[0]
            for _ in range(count):
                cpu, subtype, offset, size, align = struct.unpack('>IIIII', f.read(20))
                if cpu == 0x1000007:
                    base = offset
                    break
            else:
                raise ValueError('no x86_64 slice')
        f.seek(base)
        h = f.read(32)
        if h[:4] != b'\xcf\xfa\xed\xfe':
            raise ValueError('not Mach-O 64')
        count = struct.unpack_from('<I', h, 16)[0]
        segments = []
        for _ in range(count):
            pos = f.tell()
            cmd, size = struct.unpack('<II', f.read(8))
            if cmd == 0x19:
                name, vm, vs, off, fs = struct.unpack('<16sQQQQ', f.read(48))
                segments.append(dict(name=name.rstrip(b'\0').decode(), vm=vm, size=vs,
                                     offset=base+off, file_size=fs))
            f.seek(pos+size)
        return base, segments


def mapped_pc(pc, maps):
    for line in maps.splitlines():
        parts = line.split(maxsplit=5)
        lo, hi = [int(x, 16) for x in parts[0].split('-')]
        if lo <= pc < hi:
            return dict(pc=hex(pc), mapping=line, module=parts[5] if len(parts)>5 else '[anonymous]',
                        mapping_offset=hex(pc-lo), file_offset=hex(int(parts[2],16)+pc-lo))
    return dict(pc=hex(pc), module='[unmapped]')


def local_path(module):
    for prefix in ('/ios-mount-root/', '/ios-mount/'):
        if module.startswith(prefix):
            return HOST/module[len(prefix):]
    return Path(module)


def resolve(snapshot):
    cache = {}
    def one(pc):
        row = mapped_pc(pc, snapshot['maps'])
        module = row['module']
        if 'file_offset' not in row:
            return row
        if module not in cache:
            path = local_path(module)
            try:
                base, segments = macho_layout(path)
                nm = subprocess.run(['llvm-nm', '--arch=x86_64', '-n', str(path)],capture_output=True,text=True)
                symbols = []
                for line in nm.stdout.splitlines():
                    m = re.match(r'^([0-9a-fA-F]+)\s+[tT]\s+(.*)$', line)
                    if m: symbols.append((int(m[1],16),m[2]))
                symbols.sort()
                cache[module] = dict(path=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                                     fat_offset=base, segments=segments, symbols=symbols,
                                     nm_command=nm.args, nm_exit=nm.returncode)
            except (OSError, ValueError) as error:
                cache[module] = dict(error=str(error))
        meta = cache[module]
        off = int(row['file_offset'],16)
        for seg in meta.get('segments',[]):
            if seg['offset'] <= off < seg['offset']+seg['file_size']:
                vm = seg['vm']+off-seg['offset']
                row.update(vm=hex(vm),segment=seg['name'],original_sha256=meta['sha256'])
                symbols=meta['symbols']; i=bisect.bisect_right(symbols,(vm,chr(0x10ffff)))-1
                if i>=0:row.update(nearest_symbol=symbols[i][1],symbol_offset=hex(vm-symbols[i][0]))
                break
        return row
    rows = []
    for thread in snapshot['threads']:
        pcs = [('rip', thread['register_values']['rip'])]
        pcs += [('frame-pointer-return', f['returned']) for f in thread['frames']]
        pcs += [('gdb-frame', int(m,16)) for m in re.findall(r'^#\d+\s+(0x[0-9a-f]+)',thread['backtrace'],re.M)]
        rows.append(dict(ptid=thread['ptid'],frames=[dict(source=s,**one(pc)) for s,pc in pcs]))
    return dict(fault=one(snapshot['fault_pc']),fault_address=hex(snapshot['fault_address']),threads=rows,
                images={k:{a:b for a,b in v.items() if a!='symbols'} for k,v in cache.items()},
                limitation='Nearest symbols are candidates; frame-pointer chains and GDB unwinding may end at adapters.')


if __name__ == '__main__':
    print(json.dumps(resolve(json.loads(Path(sys.argv[1]).read_text())),indent=2))
