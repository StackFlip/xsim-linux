"""Reuse the frozen, measured SpringBoard getter observer without live operations.

Production rendering copies the exact previously qualified script. Synthetic
rendering changes only its JSON configuration, leaving its observer body intact.
The receiving owner supplies process guards, image census and the time bound.
"""
import argparse
import ast
import hashlib
import json
from pathlib import Path

FROZEN = Path('/mnt/DATA/xsim-linux-cache/bootstrap-v70-springboard-getters-diagnostic-v1')
SNAPSHOT_SHA256 = 'defcfc024c726e09a9ae1240aa02f1fdafb7d2df2ac380639294fdc8b95d0d0c'
SCRIPT_SHA256 = '88e82b8f86f1b7586bcb00b6083a445cc66e38a0d2105619eec865d91c3f5969'
SCRIPT_NAME = 'getter-capsule/capture2.gdb'


def frozen_script():
    manifest = (FROZEN / 'snapshot.json').read_bytes()
    if hashlib.sha256(manifest).hexdigest() != SNAPSHOT_SHA256:
        raise ValueError('frozen getter snapshot hash mismatch')
    data = (FROZEN / SCRIPT_NAME).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != SCRIPT_SHA256 or json.loads(manifest)['files'][SCRIPT_NAME] != digest:
        raise ValueError('frozen getter observer hash mismatch')
    return data


def configuration(data, name):
    line = next(line for line in data.decode().splitlines() if line.startswith(name + ' = json.loads('))
    return json.loads(ast.literal_eval(line.split('json.loads(', 1)[1][:-1]))


def render(path, image=None, sha256=None, original=None, sites=None,
           text_vm=0, fat_offset=16384):
    data = frozen_script()
    target = configuration(data, 'TARGET')
    if image is None:
        if any(value is not None for value in (sha256, original, sites)):
            raise ValueError('synthetic configuration requires an image')
        Path(path).write_bytes(data)
        return target
    if sha256 is None or original is None or sites is None:
        raise ValueError('synthetic configuration must be complete')
    actions = {
        name: [['image', image, vm, text_vm, fat_offset],
               ['frame-chain', 'selector-rsi', 'raw-object-rdi'] if name.endswith('_call')
               else ['frame-chain', 'raw-object-rax']]
        for name, vm in sites.items()
    }
    target.update(original_path=str(original), original_sha256=sha256,
                  map_suffix=image, text_vm=text_vm, fat_offset=fat_offset,
                  checked_mapped_images={image: dict(sha256=sha256, aliases=[str(original)])})
    replacements = {'SITES': actions, 'TARGET': target}
    lines = data.decode().splitlines(keepends=True)
    for i, line in enumerate(lines):
        for name, value in replacements.items():
            if line.startswith(name + ' = json.loads('):
                lines[i] = name + ' = json.loads(' + repr(json.dumps(value)) + ')\n'
    Path(path).write_text(''.join(lines))
    return target


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    render(parser.parse_args().output)
