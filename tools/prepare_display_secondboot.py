"""Reflink migrated r8 data into r9 while retaining its owned prefix/providers."""
import hashlib
import json
import os
from pathlib import Path
import plistlib
from tools.display_data_snapshots import command
from tools.measure_display_render_present import relocate_replay

BASE = Path('/mnt/DATA/xsim-linux-cache')
OLD = BASE/'display-recorder-composition-20261109-r8'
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
