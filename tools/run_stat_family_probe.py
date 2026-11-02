"""Install a sealed stat family composition in the kernel owner's new prefix."""
import json
from pathlib import Path
import shutil
from tools import observe_native_getcwd as probe
from tools.build_filesystem_identity import sha, verify_snapshot

CACHE=Path('/mnt/DATA/xsim-linux-cache')
SNAPSHOT=CACHE/'native-stat-family-device-v1/snapshot'
PREFIX=CACHE/'native-stat-family-device-v1-prefix'
OVERLAY=CACHE/'ios26-stat-family-device-v1-overlay'
OLD_PREFIX=CACHE/'native-sandbox-v54-r1-prefix'
OLD_OVERLAY=CACHE/'ios26-sandbox-v54-r1-overlay'
CWD='/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/bootstrap-mixed-fullpath-repair-receiving-20261030-r12/prepared/device/data'


def mappings(snapshot, overlay):
    receipt=json.loads((snapshot/'installation-receipt.json').read_text())
    return [(name,path) for name,path in receipt['host_install_mapping'].items()]+[(name,str(overlay/path)) for name,path in receipt['overlay_install_mapping'].items()]


def main():
    output=CACHE/'native-kernel-stat-family-device-20261102-r2'
    output.mkdir(exist_ok=True)
    verify_snapshot(SNAPSHOT)
    assert not PREFIX.exists() and not OVERLAY.exists()
    docker=['docker','exec','--user','root','xsim-native']
    def run(name,command,timeout=180):
        r=probe.record(output,name,command,timeout);r.check_returncode();return r
    run('disk-floor-install',['python3','tools/disk_floor.py'])
    run('stop-owned',[*docker,'env','DPREFIX='+str(OLD_PREFIX),'timeout','25','darling','shutdown'])
    shutil.copytree(OLD_OVERLAY,OVERLAY,symlinks=True)
    for n,(name,path) in enumerate(mappings(SNAPSHOT,OVERLAY)):
        run('install-'+str(n),[*docker,'install','-m','755',str(SNAPSHOT/name),path])
    # Validate every installed role before starting the new owned namespace.
    readback=run('installed-hashes',[*docker,'sha256sum',*[path for _,path in mappings(SNAPSHOT,OVERLAY)]])
    for (name,_),line in zip(mappings(SNAPSHOT,OVERLAY),readback.stdout.decode().splitlines()):
        assert line.split()[0]==sha(SNAPSHOT/name),name
    run('disk-floor-start',['python3','tools/disk_floor.py'])
    run('start-owned',[*docker,'env','DPREFIX='+str(PREFIX),'timeout','--kill-after=3','90','darling','shell','/usr/bin/true'],100)
    ps=run('server-identity',[*docker,'ps','-eo','pid=,stat=,args='])
    pids=[line.split()[0] for line in ps.stdout.decode().splitlines() if 'darlingserver '+str(PREFIX)+' ' in line and not line.split()[1].startswith('Z')]
    assert len(pids)==1
    probe.PREFIX=PREFIX;probe.OVERLAY=OVERLAY
    probe.build(output)
    (output/'runtime-pins.json').write_text(json.dumps(dict(dmg_sha256=probe.DMG_SHA,snapshot_sha256=sha(SNAPSHOT/'snapshot.json')),indent=2)+'\n')
    return probe.launch_ready(output,CWD,pids[0])

if __name__=='__main__':raise SystemExit(main())
