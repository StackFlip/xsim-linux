"""Offline symbolization of icon crash captures; reads copies, writes JSON.

A frame's mapping gives the module path inside the container and its offset in
the (universal) file. The x86_64 slice's file offset and segment layout turn
that into the slice's VM address; the nearest preceding symbol-table entry
names it. Stripped executables keep only the VM address (decompile it). Needs
LIEF (the analysis venv); the arithmetic is separated for testing.
"""
import bisect
import json
from pathlib import Path
import sys

RUNTIME_MARK = '/RuntimeRoot/'


def vm_address(file_offset, slice_offset, segments):
    """segments: [(fileoff, filesize, vmaddr)] of the slice; None if outside."""
    inner = file_offset - slice_offset
    for fileoff, filesize, vmaddr in segments:
        if filesize and fileoff <= inner < fileoff + filesize:
            return vmaddr + inner - fileoff
    return None


def nearest(symbols, vm):
    """symbols: sorted [(value, name)]; returns (name, delta) or (None, None)."""
    i = bisect.bisect_right(symbols, (vm, '￿')) - 1
    if i < 0:
        return None, None
    return symbols[i][1], vm - symbols[i][0]


class Module:
    def __init__(self, path):
        import lief
        fat = lief.MachO.parse(str(path))
        binary = fat.take(lief.MachO.Header.CPU_TYPE.X86_64)
        self.slice_offset = binary.fat_offset if hasattr(binary, 'fat_offset') else 0
        self.segments = [(s.file_offset, s.file_size, s.virtual_address) for s in binary.segments]
        names = {}
        for symbol in binary.symbols:
            if symbol.value and symbol.name:
                names.setdefault(symbol.value, symbol.name)
        self.symbols = sorted(names.items())


def runtime_relative(path):
    return path.split(RUNTIME_MARK, 1)[1] if RUNTIME_MARK in path else None


def symbolize(capture, copies, modules=None):
    modules = {} if modules is None else modules
    rows = []
    for event in capture.get('events', []):
        frames = []
        for frame in event.get('frames', []):
            row = {'pc': hex(frame['pc'])} if 'pc' in frame else dict(frame)
            mapping = frame.get('mapping')
            if mapping:
                rel = runtime_relative(mapping['path'])
                row.update(module=rel or mapping['path'], file_offset=hex(mapping['file_offset']))
                local = Path(copies) / rel if rel else None
                if local and local.exists():
                    if rel not in modules:
                        modules[rel] = Module(local)
                    m = modules[rel]
                    vm = vm_address(mapping['file_offset'], m.slice_offset, m.segments)
                    row['vm'] = hex(vm) if vm is not None else None
                    if vm is not None:
                        name, delta = nearest(m.symbols, vm)
                        row.update(symbol=name, delta=hex(delta) if delta is not None else None)
            frames.append(row)
        rows.append(dict(kind=event['kind'], signal=event.get('signal'), frames=frames,
                         instructions=event.get('instructions')))
    return rows


if __name__ == '__main__':
    capture = json.loads(Path(sys.argv[1]).read_text())
    print(json.dumps(symbolize(capture, sys.argv[2]), indent=1))
