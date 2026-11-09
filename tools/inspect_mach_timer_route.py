"""Inspect the frozen r7 client route offline; never load a Darwin process."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from xsim.macho import MachO

PARENT = Path('/mnt/DATA/xsim-linux-cache/kernel-pending-call-overwrite-20261109-r1/provider-final')
PIN = 'f6b20f0e0c21a7bb08a6dd22a3b27e768cd9d1e003a4115a740736d8d06a83fa'


def inspect(provider=PARENT):
    manifest_bytes = (provider / 'snapshot.json').read_bytes()
    if hashlib.sha256(manifest_bytes).hexdigest() != PIN:
        raise ValueError('unexpected parent snapshot')
    manifest = json.loads(manifest_bytes)
    path = provider / 'libsystem_kernel.dylib'
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != manifest['files'][path.name]:
        raise ValueError('client differs from snapshot')
    image = MachO(data)
    symbols = image.symbols
    entry = symbols['_mk_timer_arm_leeway']
    stub = data[image.file_offset(entry):image.file_offset(entry) + 11]
    if stub[0] != 0xb8 or stub[5] != 0xe8 or stub[10] != 0xc3:
        raise ValueError('unexpected trap stub encoding')
    trap = struct.unpack_from('<i', stub, 1)[0]
    dispatch = entry + 10 + struct.unpack_from('<i', stub, 6)[0]
    if trap != -95 or dispatch != symbols['__darling_mach_syscall']:
        raise ValueError('unexpected trap route')
    table = symbols['___mach_syscall_table']
    slots = {str(n): struct.unpack_from('<Q', data, image.file_offset(table + n * 8))[0]
             for n in range(91, 96)}
    return dict(snapshot_sha256=PIN, client_sha256=digest, entry=entry,
                trap=trap, dispatch=dispatch, table=table, slots=slots,
                failure_function=symbols['___unknown_mach_syscall'],
                leeway_reaches_server=bool(slots['95']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--provider', type=Path, default=PARENT)
    print(json.dumps(inspect(parser.parse_args().provider), indent=2))
