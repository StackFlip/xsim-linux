"""Reflink migrated r8 data into r9 while retaining its owned prefix/providers."""
import hashlib
import json
import os
from pathlib import Path
import plistlib
from tools.display_data_snapshots import command
from tools.measure_display_render_present import relocate_replay

BASE = Path('/mnt/DATA/xsim-linux-cache')
OLD = Path(os.environ.get('XSIM_SECOND_BOOT_SOURCE', str(BASE/'display-recorder-composition-20261109-r8')))
ROOT = Path(os.environ.get('XSIM_RENDER_OUTPUT', str(BASE/'display-recorder-composition-20261109-r9')))
PREFIX = BASE/'display-recorder-r8-prefix'


def relocate_generated(root, old):
    replacements = [(old, root)]
    for name in ('configuration', 'ui-configuration', 'overlay'):
        for p in (root/name).rglob('*'):
            if p.is_symlink():
                target = os.readlink(p)
                updated = target.replace(str(old), str(root))
                if target != updated:
                    p.unlink()
                    p.symlink_to(updated)
            elif p.is_file() and name != 'overlay':
                if p.suffix == '.plist':
                    p.write_bytes(plistlib.dumps(relocate_replay(plistlib.loads(p.read_bytes()), replacements), sort_keys=False))
                elif p.suffix == '.json':
                    p.write_text(json.dumps(relocate_replay(json.loads(p.read_text()), replacements), indent=2)+'\n')
                elif p.suffix == '.sh':
                    p.write_text(p.read_text().replace(str(old), str(root)))
    for name in ('configuration', 'ui-configuration'):
        p = root/name/'manifest.json'
        m = json.loads(p.read_text())
        m['generated_files'] = {n: hashlib.sha256((p.parent/n).read_bytes()).hexdigest() for n in m['generated_files']}
        p.write_text(json.dumps(m, indent=2)+'\n')


def data_inventory(root, old):
    rows = {}
    persisted = []
    for p in sorted(root.rglob('*')):
        name = str(p.relative_to(root))
        if p.is_symlink():
            value = os.readlink(p)
            rows[name] = {'link': value}
            if str(old) in value: persisted.append(name)
        elif p.is_file():
            raw = p.read_bytes()
            rows[name] = {'sha256': hashlib.sha256(raw).hexdigest(), 'size': len(raw)}
            if str(old).encode() in raw: persisted.append(name)
    return dict(files=rows, persisted_old_paths=persisted)


FIXED_OVERLAY = BASE/'display-recorder-composition-20261109-r8/overlay'


def fix_overlay_root(root):
    """Use one stable runtime root, preserving saved Apple data byte for byte."""
    root = Path(root)
    for dirname in ('configuration', 'ui-configuration'):
        directory = root/dirname
        for p in directory.rglob('*'):
            if p.is_symlink() or not p.is_file():
                continue
            # Only authored configuration is rewritten, never overlay or data.
            if p.suffix == '.plist':
                def replace(value):
                    if isinstance(value, dict): return {k: replace(v) for k,v in value.items()}
                    if isinstance(value, list): return [replace(v) for v in value]
                    if isinstance(value, str): return value.replace(str(root/'overlay'), str(FIXED_OVERLAY))
                    return value
                p.write_bytes(plistlib.dumps(replace(plistlib.loads(p.read_bytes())), sort_keys=False))
            elif p.suffix in ('.json', '.sh'):
                p.write_text(p.read_text().replace(str(root/'overlay'), str(FIXED_OVERLAY)))
        path = directory/'manifest.json'
        manifest = json.loads(path.read_text())
        manifest.pop('persisted_applications_target', None)
        manifest['fixed_overlay'] = dict(source=str(root/'overlay'), target=str(FIXED_OVERLAY))
        manifest['generated_files'] = {n: hashlib.sha256((directory/n).read_bytes()).hexdigest() for n in manifest['generated_files']}
        path.write_text(json.dumps(manifest, indent=2)+'\n')


def main():
    ROOT.mkdir(exist_ok=True)
    def run(name, args):
        return command(ROOT, name, ['docker','exec','--user','root','xsim-display',*map(str,args)])
    run('preparation-census', ['python3','-c', 'from tools.run_display_host_services import receiver_inventory;import json;print(json.dumps(receiver_inventory()))'])
    for name in ('device','ui-device'):
        run('clone-'+name, ['cp','-a','--reflink=always',OLD/'data-snapshots/shutdown'/name,ROOT/name])
    for name in ('overlay','configuration','ui-configuration'):
        run('clone-'+name, ['cp','-a','--reflink=always',OLD/name,ROOT/name])
    run('relocate-generated', ['python3','-c','from tools.prepare_display_secondboot import relocate_generated;from pathlib import Path;import sys;relocate_generated(*map(Path,sys.argv[1:]))',ROOT,OLD])
    run('fixed-root', ['python3','-c','from tools.prepare_display_secondboot import fix_overlay_root;import sys;fix_overlay_root(sys.argv[1])',ROOT])
    for name in ('composition.json','receiving.json','installed-report.json'):
        data=relocate_replay(json.loads((OLD/name).read_text()),[(OLD,ROOT)])
        if name=='composition.json':data.update(prior=str(OLD),provider_set_changed=False,data_source=str(OLD/'data-snapshots/shutdown'))
        (ROOT/name).write_text(json.dumps(data,indent=2)+'\n')
    # Restore precisely the r8 provider set after its documented cleanup.
    report=json.loads((ROOT/'installed-report.json').read_text())
    for name,row in report['files'].items():
        run('install-'+name,['cp','--remove-destination',row['snapshot'],row['installed_path']])
        if name in ('darlingserver','dyld','host-launchd','mldr'):run('mode-'+name,['chmod','755',row['installed_path']])
    run('data-inventory',['python3','-c','from tools.prepare_display_secondboot import data_inventory;from pathlib import Path;import json,sys;print(json.dumps(data_inventory(Path(sys.argv[1]),Path(sys.argv[2]))))', ROOT/'device',OLD])
    for name in ('logs','ui-logs'): (ROOT/name).mkdir()
    (ROOT/'server-log-level').write_text('warning\n')

if __name__=='__main__':main()
