#!/usr/bin/env python3
"""Offline symbolication of retained display fault frames; never attach or run images."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from xsim.macho import MachO


def slice_offset(data):
    if data[:4] != b"\xca\xfe\xba\xbe":
        return 0
    for i in range(struct.unpack_from(">I", data, 4)[0]):
        cpu, _, offset, _, _ = struct.unpack_from(">5I", data, 8 + i * 20)
        if cpu == 0x01000007:
            return offset
    raise ValueError("missing x86_64 slice")


def resolve(data, file_offset, return_address=True):
    image = MachO(data)
    offset = file_offset - slice_offset(data)
    for seg in image.segments:
        if seg.file_offset <= offset < seg.file_offset + seg.file_size:
            address = seg.address + offset - seg.file_offset
            break
    else:
        raise ValueError("file offset is not in an image segment")
    # Return PCs are at the next instruction, possibly exactly at the next symbol.
    lookup = address - int(return_address)
    candidates = [(value, name) for name, value in image.symbols.items() if value <= lookup]
    value, name = max(candidates) if candidates else (None, None)
    return dict(file_offset=hex(file_offset), slice_offset=hex(slice_offset(data)),
                address=hex(address), symbol=name,
                symbol_address=hex(value) if value is not None else None,
                displacement=hex(address-value) if value is not None else None,
                bytes=data[file_offset:file_offset+16].hex())


def main():
    started = time.monotonic()
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('--summary', type=Path, required=True)
    parser.add_argument('--identity', type=Path, required=True)
    parser.add_argument('--runtime', type=Path, required=True)
    parser.add_argument('--provider', type=Path, required=True)
    args = parser.parse_args()
    fault = json.loads(args.summary.read_text())['fault']
    identity = json.loads(args.identity.read_text())
    manifest_path = args.provider / 'snapshot.json'
    manifest = json.loads(manifest_path.read_text())['files']
    rows = []
    images = {}
    for index, row in enumerate([dict(ret=fault['pc'])] + fault['chain']):
        pc = row['ret']
        if not pc:
            rows.append(dict(index=index, pc='0x0', unresolved='null return address'))
            continue
        mapping = next(line.split(maxsplit=5) for line in identity['maps'].splitlines()
                       if int(line.split()[0].split('-')[0],16) <= pc <
                       int(line.split()[0].split('-')[1],16))
        mapped_path = mapping[5]
        offset = pc-int(mapping[0].split('-')[0],16)+int(mapping[2],16)
        if mapped_path.startswith('/ios-mount-root/'):
            local = args.runtime / mapped_path.split('/RuntimeRoot/',1)[1]
        else:
            local = args.provider / Path(mapped_path).name
        data = local.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if local.parent == args.provider:
            pin = manifest[local.name]
            expected = pin['sha256'] if isinstance(pin, dict) else pin
            if digest != expected:
                raise ValueError('provider bytes differ from frozen manifest')
        key = str(local)
        images[key] = dict(sha256=digest,
                           x86_64_sha256=hashlib.sha256(MachO(data).data).hexdigest(),
                           mapped_path=mapped_path)
        if row.get('file_offset') is not None and offset != row['file_offset']:
            raise ValueError('retained frame offset differs from retained maps')
        rows.append(dict(index=index, pc=hex(pc), image=key,
                         **resolve(data, offset, index != 0)))
    print(json.dumps(dict(command=[sys.executable, *sys.argv], exit_code=0,
                         elapsed_seconds=time.monotonic()-started,
                         provider_snapshot_sha256=hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
                         input_sha256={str(p): hashlib.sha256(p.read_bytes()).hexdigest()
                                       for p in [args.summary, args.identity]},
                         fault_time=fault['unix_time'], images=images, frames=rows),indent=2))


if __name__ == '__main__':
    main()
