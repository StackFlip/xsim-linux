"""Prepare second-boot display data and receive the frozen named-create provider."""
import hashlib
import json
import os
from pathlib import Path
from tools import prepare_display_secondboot as base
from tools.display_data_snapshots import command
from tools.measure_display_render_present import relocate_replay

PROVIDER=Path(os.environ.get('XSIM_DISPLAY_KERNEL_PROVIDER', str(base.BASE/'kernel-memory-entry-named-create-20261109-r1/provider-final')))
PIN=os.environ.get('XSIM_DISPLAY_KERNEL_PIN', '705d45a9030c32c9f6412170a0d3ff746fd38766d91bf2f6b06c26d5cf48b783')


def update_report(report, root, prefix, manifest):
    report=relocate_replay(report, [(base.PREFIX,prefix)])
    report['coherent_source_snapshot']=str(PROVIDER/'snapshot.json')
    for name in ('libxsim_process.dylib', 'libxsim_process_sim.dylib', 'libxsim_remap.dylib', 'libxsim_remap_sim.dylib'):
        if name in manifest['files']:
            target = str(root/'overlay/usr/lib/system'/name.replace('_sim.dylib', '.dylib')) if name.endswith('_sim.dylib') else '/usr/libexec/darling/usr/lib/system/'+name
            report['files'][name] = dict(installed_path=target)
    for name,row in report['files'].items():
        row.update(source=str(PROVIDER/name),snapshot=str(PROVIDER/name),sha256=manifest['files'][name])
    return report


def main():
    root=base.ROOT;prefix=Path(os.environ['XSIM_RENDER_PREFIX'])
    assert prefix!=base.PREFIX
    reuse=os.environ.get('XSIM_REUSE_NAMED_PREFIX') == '1'
    assert prefix.is_dir() if reuse else not prefix.exists()
    root.mkdir(exist_ok=True)
    def run(name,args):return command(root,name,['docker','exec','--user','root','xsim-display',*map(str,args)])
    run('cold-census',['python3','-c',"from tools.run_display_host_services import receiver_inventory;import json;r=receiver_inventory();print(json.dumps(r));assert not r;import subprocess;assert subprocess.run(['pgrep','-f','^darlingserver |^/usr/libexec/darling/usr/bin/mldr']).returncode==1"])
    raw=(PROVIDER/'snapshot.json').read_bytes();assert hashlib.sha256(raw).hexdigest()==PIN
    m=json.loads(raw)
    for name,digest in m['files'].items():
        p=PROVIDER/name
        assert hashlib.sha256(p.read_bytes()).hexdigest()==digest,name
        assert p.stat().st_mode & 0o222 == 0,name
    (root/'provider-verified.json').write_text(json.dumps(dict(sha256=PIN,files=len(m['files']))))
    base.main()
    if not reuse:run('clone-prefix',['cp','-a','--reflink=always',base.PREFIX,prefix])
    run('clear-prefix-runtime',['python3','-c',"from pathlib import Path;import sys;p=Path(sys.argv[1]);[(x.unlink()) for x in p.iterdir() if x.name.startswith('.init.pid') or x.name=='.darlingserver.sock']",prefix])
    run('finish-preparation',['env','XSIM_DISPLAY_KERNEL_PROVIDER='+str(PROVIDER),'XSIM_DISPLAY_KERNEL_PIN='+PIN,'python3','-m','tools.prepare_display_named_queue','finish',root,prefix])

def finish(root,prefix):
    root,prefix=Path(root),Path(prefix)
    m=json.loads((PROVIDER/'snapshot.json').read_text())
    # Relocate generated plist/JSON/scripts only, preserving SIMULATOR_ROOT spelling.
    for dirname in ('configuration','ui-configuration'):
        for p in (root/dirname).rglob('*'):
            if p.is_symlink() or not p.is_file():continue
            if p.suffix=='.json':p.write_text(json.dumps(relocate_replay(json.loads(p.read_text()),[(base.PREFIX,prefix)]),indent=2)+'\n')
            elif p.suffix=='.plist':
                import plistlib
                p.write_bytes(plistlib.dumps(relocate_replay(plistlib.loads(p.read_bytes()),[(base.PREFIX,prefix)]),sort_keys=False))
            elif p.suffix=='.sh':p.write_text(p.read_text().replace(str(base.PREFIX),str(prefix)))
        p=root/dirname/'manifest.json';v=json.loads(p.read_text());v['generated_files']={n:hashlib.sha256((p.parent/n).read_bytes()).hexdigest() for n in v['generated_files']};p.write_text(json.dumps(v,indent=2)+'\n')
    report=update_report(json.loads((root/'installed-report.json').read_text()),root,prefix,m)
    for name,row in report['files'].items():
        command(root,'receive-'+name,['cp','--remove-destination',row['snapshot'],row['installed_path']])
        if name in ('darlingserver','dyld','host-launchd','mldr'):command(root,'mode-new-'+name,['chmod','555',row['installed_path']])
    (root/'installed-report.json').write_text(json.dumps(report,indent=2)+'\n')
    receiving=json.loads((root/'receiving.json').read_text());receiving.update(prefix=str(prefix),provider_sha256=PIN,installed={n:r['sha256'] for n,r in report['files'].items()});(root/'receiving.json').write_text(json.dumps(receiving,indent=2)+'\n')
    p=root/'composition.json';v=relocate_replay(json.loads(p.read_text()),[(base.PREFIX,prefix)]);v.update(provider_set_changed=True,prefix=str(prefix));v['pins']['kernel']=dict(path=str(PROVIDER),sha256=PIN);p.write_text(json.dumps(v,indent=2)+'\n')

if __name__=='__main__':
    import sys
    if len(sys.argv)>1:finish(*sys.argv[2:])
    else:main()
