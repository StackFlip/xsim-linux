"""Prepare symmetric, fresh display boot trees; provider is the sole input."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import io
import sys
from tools.display_data_snapshots import command
from tools.prepare_display_secondboot import relocate_generated, fix_overlay_root
from tools.measure_display_render_present import relocate_replay

BASE = Path('/mnt/DATA/xsim-linux-cache')
PAIR = BASE/'clean-m1b-boot-20261115-r2'
SOURCE = BASE/'clean-m1b-control-20261115-r1'
OLD_PREFIX = BASE/'display-combined-r27-prefix'
DATA = BASE/'display-settings-progress-20261110-r28-a/data-snapshots/shutdown'
CONTROL = BASE/'kernel-combined-20261110-r2/provider'

def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def mappings(provider):
    handoff = provider/'handoff.json'
    if handoff.exists():
        data = json.loads(handoff.read_text())
        if 'host_install_mapping' in data:
            return data['host_install_mapping'], data['overlay_install_mapping']
    report = json.loads((SOURCE/'installed-report.json').read_text())
    host, overlay = {}, {}
    for name, row in report['files'].items():
        target = row['installed_path']
        if '/overlay/' in target:
            overlay[name] = target.split('/overlay/', 1)[1]
        else:
            host[name] = target
    return host, overlay

def inventory(root):
    rows = {}
    for p in sorted(root.rglob('*')):
        key = str(p.relative_to(root))
        if p.is_symlink():
            rows[key] = dict(link=os.readlink(p))
        elif p.is_file():
            rows[key] = dict(sha256=sha(p), size=p.stat().st_size)
        elif p.is_dir():
            rows[key] = dict(directory=True)
    return rows

def prepare(provider):
    provider = Path(provider).resolve()
    # Stable mapping gives both preparations exactly the same path depth.
    root = PAIR/('a' if provider == CONTROL else 'b')
    if root.exists():
        raise FileExistsError(root)
    root.mkdir(parents=True)
    os.chown(root,1000,1000)
    prefix = root/'prefix'
    manifest = json.loads((provider/'snapshot.json').read_text())
    for name, expected in manifest['files'].items():
        if isinstance(expected, dict): expected = expected['sha256']
        assert sha(provider/name) == expected, name
        assert not (provider/name).stat().st_mode & 0o222, name
    for name in ('device', 'ui-device'):
        command(root, 'clone-'+name, ['cp','-a','--reflink=always',DATA/name,root/name])
    for name in ('overlay','configuration','ui-configuration'):
        command(root, 'clone-'+name, ['cp','-a','--reflink=always',SOURCE/name,root/name])
        for p in (root/name).rglob('*'):
            if p.is_symlink():
                original = SOURCE/p.relative_to(root)
                target = os.readlink(original)
                if not os.path.isabs(target): target = os.path.normpath(str(original.parent/target))
                target = target.replace(str(SOURCE),str(root))
                p.unlink()
                p.symlink_to(target if name == 'overlay' else os.path.relpath(target,p.parent))
    relocate_generated(root,SOURCE)
    fix_overlay_root(root)
    for name in ('configuration','ui-configuration'):
        for p in (root/name).rglob('*'):
            if not p.is_symlink() and p.is_file() and p.suffix in ('.json','.plist','.sh'):
                p.write_bytes(p.read_bytes().replace(str(OLD_PREFIX).encode(),str(prefix).encode()))
        p = root/name/'manifest.json'
        value = json.loads(p.read_text())
        value['generated_files'] = {n:sha(p.parent/n) for n in value['generated_files']}
        p.write_text(json.dumps(value,indent=2))
    command(root,'clone-prefix',['cp','-a','--reflink=always',OLD_PREFIX,prefix])
    for name in ('.init.pid','.darlingserver.sock'):
        (prefix/name).unlink(missing_ok=True)
    # Remove inherited diagnostics, never device data or Apple images.
    for p in (prefix/'private/var').rglob('*.log'):
        if not p.is_symlink() and p.is_file(): p.write_bytes(b'')
    report = relocate_replay(json.loads((SOURCE/'installed-report.json').read_text()),[(SOURCE,root),(OLD_PREFIX,prefix)])
    report['files'] = {}
    report['coherent_source_snapshot'] = str(provider/'snapshot.json')
    host, overlay = mappings(provider)
    for mapping, is_overlay in ((host,False),(overlay,True)):
        for name, target in mapping.items():
            dest = root/'overlay'/target if is_overlay else Path(target)
            command(root,'install-'+name,['cp','--remove-destination',provider/name,dest])
            if name in ('darlingserver','dyld','host-launchd','mldr'): dest.chmod(0o555)
            assert sha(dest) == sha(provider/name)
            report['files'][name] = dict(source=str(provider/name),snapshot=str(provider/name),installed_path=str(dest),sha256=sha(dest))
    # Preserve the stock libc in A even after a B lifetime has installed its libc.
    stock = PAIR/'stock-libsystem_c.dylib'
    libc = Path('/usr/libexec/darling/usr/lib/system/libsystem_c.dylib')
    if not stock.exists():
        deb = Path('/home/sal/dev/xsim-linux/.cache/downloads/darling-debs/debs_20260609/darling-core_0.1.20260609~noble_amd64.deb')
        archive = subprocess.check_output(['dpkg-deb','--fsys-tarfile',str(deb)])
        with tarfile.open(fileobj=io.BytesIO(archive)) as package:
            stock.write_bytes(package.extractfile('./usr/libexec/darling/usr/lib/system/libsystem_c.dylib').read())
    if 'libsystem_c.dylib' not in host: shutil.copy2(stock,libc)
    (root/'installed-report.json').write_text(json.dumps(report,indent=2))
    for name in ('receiving.json','composition.json'):
        value = relocate_replay(json.loads((SOURCE/name).read_text()),[(SOURCE,root),(OLD_PREFIX,prefix)])
        value.update(provider_sha256=sha(provider/'snapshot.json'),prefix=str(prefix),data_source=str(DATA))
        (root/name).write_text(json.dumps(value,indent=2))
    for name in ('logs','ui-logs'): (root/name).mkdir()
    (root/'server-log-level').write_text('warning\n')
    # Direct host registrar and fixed-depth Darling bind both resolve these.
    for p in (root/'overlay').rglob('*'):
        if p.is_symlink():
            target = os.readlink(p)
            if not target.startswith('/Volumes/SystemRoot'): target = '/Volumes/SystemRoot'+target
            p.unlink();p.symlink_to(target)
    for p in root.iterdir():
        if p.is_file() and not p.is_symlink(): os.chown(p,1000,1000)
    print(root)

def activate(root):
    """Restore this tree's host provider before the lifecycle entry audit."""
    root = Path(root)
    report = json.loads((root/'installed-report.json').read_text())
    for name, row in report['files'].items():
        if row['installed_path'].startswith('/usr/'):
            command(root,'activate-'+name,['cp','--remove-destination',row['snapshot'],row['installed_path']])
            if name in ('darlingserver','dyld','host-launchd','mldr'):
                Path(row['installed_path']).chmod(0o555)
    if 'libsystem_c.dylib' not in report['files']:
        command(root,'activate-stock-libc',['cp','--remove-destination',PAIR/'stock-libsystem_c.dylib','/usr/libexec/darling/usr/lib/system/libsystem_c.dylib'])

if __name__ == '__main__':
    if sys.argv[1] == '--activate': activate(sys.argv[2])
    else: prepare(sys.argv[1])
