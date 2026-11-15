"""Read-only x86_64 Mach-O binding inventory and provider differential.

Run with the analysis venv (LIEF). Resolution is static two-level/re-export
resolution, not a claim about runtime weak coalescing or interposition order.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

ROLES = ['libsystem_kernel.dylib', 'libsystem_platform.dylib', 'libsystem_pthread.dylib',
         'libsystem_sim_kernel.dylib'] + ['libxsim_' + n + '_sim.dylib' for n in
         ('kernel', 'kernel_base', 'process', 'mk_timer', 'remap')]


def ordinal_name(ordinal, dependencies):
    if ordinal > 0:
        if ordinal > len(dependencies):
            raise ValueError('library ordinal outside dependency list')
        return dependencies[ordinal - 1]['name']
    return {0: '<self>', -1: '<main>', -2: '<flat>', -3: '<weak>'}.get(ordinal, '<special:%d>' % ordinal)


def inspect(path):
    import lief
    fat = lief.MachO.parse(str(path))
    binary = next(b for b in fat if b.header.cpu_type == lief.MachO.Header.CPU_TYPE.X86_64)
    dependencies = [dict(name=c.name, kind=str(c.command)) for c in binary.libraries
                    if 'ID_DYLIB' not in str(c.command)]
    exports = {}
    if binary.has_dyld_info:
        for e in binary.dyld_info.exports:
            if e.has_symbol:
                exports[e.symbol.name] = dict(flags=e.flags, weak=bool(e.flags & 4),
                    reexport=bool(e.flags & 8), alias=e.alias.name if e.alias else None,
                    library=e.alias_library.name if e.alias_library else None)
    bindings = []
    for b in binary.bindings:
        bindings.append(dict(address=b.address, symbol=b.symbol.name if b.has_symbol else None,
            ordinal=b.library_ordinal, library=ordinal_name(b.library_ordinal, dependencies),
            kind=str(b.binding_class) if hasattr(b, 'binding_class') else str(type(b)),
            weak_import=b.weak_import, addend=b.addend))
    interposes = []
    for section in binary.sections:
        if section.name != '__interpose':
            continue
        data = bytes(section.content)
        by_address = {b['address']: b for b in bindings}
        symbols = {s.value: s.name for s in binary.symbols if s.value}
        for offset in range(0, len(data), 16):
            pair = struct.unpack_from('<QQ', data, offset)
            interposes.append([by_address.get(section.virtual_address + offset + i*8,
                dict(local_symbol=symbols.get(value), address=value)) for i, value in enumerate(pair)])
    return dict(path=str(path), sha256=hashlib.file_digest(path.open('rb'), 'sha256').hexdigest(),
                dependencies=dependencies, exports=exports, bindings=bindings, interposes=interposes)


def resolve(images, library, symbol, seen=()):
    key = (library, symbol)
    if key in seen:
        return '<cycle>'
    image = images.get(library)
    if image is None:
        return '<external:' + library + '>'
    export = image['exports'].get(symbol)
    if export and not export['reexport']:
        return library
    if export and export['library']:
        return resolve(images, export['library'], export['alias'] or symbol, seen + (key,))
    for dependency in image['dependencies']:
        if 'REEXPORT' in dependency['kind']:
            result = resolve(images, dependency['name'], symbol, seen + (key,))
            if not result.startswith('<'):
                return result
    return '<unresolved>'


def inventory(provider, apple):
    images = {}
    for role in ROLES:
        name = role.replace('_sim.dylib', '.dylib') if role.startswith('libxsim_') else role
        images['/usr/lib/system/' + name] = inspect(provider / role)
    originals = {}
    for name, path in apple.items():
        originals[name] = inspect(path)
    # The original shim has a private install name in the adapter's dependencies.
    for image in list(images.values()):
        for dep in image['dependencies']:
            if '/Volumes/SystemRoot/' in dep['name'] and 'sim_kernel' in dep['name']:
                images[dep['name']] = originals['original-sim-kernel']
    for name, image in list(images.items()) + list(originals.items()):
        for b in image['bindings']:
            b['provider'] = resolve(images, name if b['library'] == '<self>' else b['library'], b['symbol'])
        image['export_providers'] = {s: resolve(images, name, s) for s in image['exports']}
    return dict(images=images, originals=originals)


def difference(a, b, prefix=''):
    if isinstance(a, dict) and isinstance(b, dict):
        rows = []
        for key in sorted(a.keys() | b.keys()):
            if key in ('path', 'sha256', 'address', 'ordinal'):
                continue
            rows.extend(difference(a.get(key), b.get(key), prefix + '/' + key))
        return rows
    if a == b:
        return []
    return [dict(field=prefix, control=a, candidate=b)]


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('control', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--apple-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    apple = {'launchd_sim': args.apple_root / 'sbin/launchd_sim',
             'original-sim-kernel': args.apple_root / 'usr/lib/system/libsystem_sim_kernel.dylib'}
    a, b = [inventory(p, apple) for p in (args.control, args.candidate)]
    args.output.write_text(json.dumps(dict(control=a, candidate=b, differences=difference(a, b),
        limitations='Static two-level resolution; external Apple libraries and dynamic weak/interpose coalescing remain explicitly unresolved.'), indent=2) + '\n')

if __name__ == '__main__':
    main()
