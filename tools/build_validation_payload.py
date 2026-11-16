"""Freeze the runtime validators into the build output without changing their bytes."""
import json
from pathlib import Path
import shutil
from tools.build_xsim import sha

VALIDATORS = {
    'springboard': ('/mnt/DATA/xsim-linux-cache/kernel-springboard-csidentity-20261109-r1/toolchain', 'e4ebfaa9d0c147a580fbd32d3bee52208cffd59897a748d84ad53849b9a5d86d'),
    'lsd': ('/mnt/DATA/xsim-linux-cache/evidence/native-lsd-embedded-info-verifier-20261024-r1/toolchain-v2', '69d8458f78577f9c07d72ea2e12afc92f1708489395062cfd8f53a2ed7d605fc'),
}


def freeze(source, destination, expected):
    source, destination = Path(source), Path(destination)
    if sha(source/'snapshot.json') != expected:
        raise ValueError('validator manifest changed')
    manifest = json.loads((source/'snapshot.json').read_text())
    for name, digest in manifest['files'].items():
        p=Path(name)
        if p.is_absolute() or '..' in p.parts:
            raise ValueError('unsafe validator path')
        if sha(source/name) != digest:
            raise ValueError('validator file changed: '+name)
    destination.mkdir(parents=True)
    for name in [*manifest['files'], 'snapshot.json']:
        target=destination/name;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source/name,target)
        target.chmod(0o555 if (source/name).stat().st_mode & 0o111 else 0o444)
    for directory in [*destination.rglob('*'), destination]:
        if directory.is_dir():
            directory.chmod(0o555)
    return dict(source=str(source),target=str(destination),snapshot_sha256=expected,files=len(manifest['files']))


def build(output):
    root=Path(output)/'validators';root.mkdir()
    rows=[freeze(source,root/name,pin) for name,(source,pin) in VALIDATORS.items()]
    (root/'bindings.json').write_text(json.dumps(rows,indent=2))
    return rows


def bind_commands(output):
    rows=json.loads((Path(output)/'validators/bindings.json').read_text())
    expected={source:pin for source,pin in VALIDATORS.values()}
    commands=[]
    for row in rows:
        if expected.get(row['source'])!=row['snapshot_sha256'] or sha(Path(row['target'])/'snapshot.json')!=row['snapshot_sha256']:
            raise ValueError('validator binding changed')
        commands += [['mount','--no-canonicalize','--bind',row['target'],row['source']],['mount','--no-canonicalize','-o','remount,bind,ro',row['source']]]
    return commands
