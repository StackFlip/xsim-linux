"""Build an exact, fail-closed listxattr delta on the frozen Darling client.

This is our open-source compatibility client, never an Apple runtime image.
Only the two path-load instructions change; rebuilding today's unrelated
Darling source would also change xattr translation and other syscall behavior.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

from xsim.macho import MachO

CLIENT_SHA = '9a1c51161cf92a0ff1a6aa5639c49862d3c4f8b81a3ce897a359ac6169595c5a'
SITES = (0x68137, 0x6816e)
OLD = bytes.fromhex('48 8b bd e0 ef ff ff')  # mov -0x1020(%rbp), %rdi
NEW = bytes.fromhex('48 8d bd f0 ef ff ff')  # lea -0x1010(%rbp), %rdi


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def client_delta(data):
    if hashlib.sha256(data).hexdigest() != CLIENT_SHA:
        raise ValueError('expected the frozen non-Apple Darling client')
    image = MachO(data)
    if image.symbols['_sys_listxattr'] != 0x68080:
        raise ValueError('unexpected listxattr entry')
    result = bytearray(data)
    for address in SITES:
        offset = image.file_offset(address)
        if data[offset:offset + len(OLD)] != OLD:
            raise ValueError('unexpected path reload')
        result[offset:offset + len(NEW)] = NEW
    return bytes(result)


def build(source, output):
    source, output = Path(source).resolve(), Path(output).resolve()
    manifest = json.loads((source / 'snapshot.json').read_text())
    for name, digest in manifest['files'].items():
        if sha(source / name) != digest:
            raise ValueError('source snapshot mismatch: ' + name)
    data = client_delta((source / 'libsystem_kernel.dylib').read_bytes())
    output.mkdir(parents=True, exist_ok=False)
    for name in manifest['files']:
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, target)
        target.chmod(0o555 if (source / name).stat().st_mode & 0o111 else 0o444)
    client = output / 'libsystem_kernel.dylib'
    client.chmod(0o644)
    client.write_bytes(data)
    client.chmod(0o444)
    provenance = dict(source=str(source), source_snapshot_sha256=sha(source / 'snapshot.json'),
                      old_client_sha256=CLIENT_SHA, new_client_sha256=sha(client),
                      instructions=[dict(address=hex(a), old=OLD.hex(), new=NEW.hex()) for a in SITES],
                      scope='Only two loads in our Darling compatibility client; no Apple files changed',
                      attribution='Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>')
    (output / 'listxattr-provenance.json').write_text(json.dumps(provenance, indent=2) + '\n')
    (output / 'listxattr-provenance.json').chmod(0o444)
    files = {str(p.relative_to(output)): sha(p) for p in sorted(output.rglob('*')) if p.is_file()}
    (output / 'snapshot.json').write_text(json.dumps(dict(kind='listxattr expanded-path delta', files=files,
                                                       runtime_apple_files_modified=False), indent=2) + '\n')
    (output / 'snapshot.json').chmod(0o444)
    for p in sorted(output.rglob('*'), reverse=True):
        if p.is_dir():
            p.chmod(0o555)
    output.chmod(0o555)
    return provenance


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.source, args.output), indent=2))
