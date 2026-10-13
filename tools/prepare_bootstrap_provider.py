#!/usr/bin/env python3
"""Freeze a checked server/provider bundle for the isolated bootstrap container."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time
ROOT=Path(__file__).resolve().parents[1]

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def host_launchd_payload(source, manifest):
    names = ('host-launchd', 'host-launchd-provenance.json')
    files = manifest['files']
    if not any(name in files or (source/name).exists() for name in names):
        return False
    if not all(name in files for name in names):
        raise ValueError('Host launchd requires frozen payload and provenance')
    for name in names:
        path = source/name
        if not path.is_file() or path.stat().st_mode & 0o222 or digest(path) != files[name]:
            raise ValueError('Invalid host launchd payload: '+name)
    info = json.loads((source/names[1]).read_text())
    if (info.get('source_commit') != 'e947f0d5a3c6bba27e3631d9bf0da2a9840e6894' or
        info.get('host_launchd_sha256') != files[names[0]] or
        info.get('capabilities', {}).get('importance_watch') is not False):
        raise ValueError('Host launchd capability/provenance mismatch')
    return True

def main(args):
    source=args.source_snapshot.resolve();output=args.output.resolve();build=args.server_build.resolve()
    prefix=Path(args.prefix)
    if not output.name.startswith('bootstrap-') or not args.prefix.startswith('/mnt/DATA/xsim-linux-cache/bootstrap-'):
        raise ValueError('Snapshot and prefix must have independent bootstrap ownership')
    if output.exists() and any(output.iterdir()):raise ValueError('Snapshot destination must be empty')
    if args.install and prefix.exists():raise ValueError('Installed bootstrap prefix must be new')
    previous=json.loads((source/'snapshot.json').read_text())
    has_host_launchd=host_launchd_payload(source,previous)
    provenance=json.loads((build/'build-provenance.json').read_text())
    if previous.get('runtime_apple_files_modified') is not False:raise ValueError('Original Apple files must remain unchanged')
    server=build/'server/darlingserver'
    if digest(server)!=provenance['binary_sha256']:raise ValueError('Server build hash mismatch')
    for name,expected in previous['files'].items():
        if digest(source/name)!=expected:raise ValueError('Frozen source hash mismatch: '+name)
    output.mkdir(parents=True,exist_ok=True)
    for name in previous['files']:
        chosen=server if name=='darlingserver' else build/'build-provenance.json' if name=='server-provenance.json' else source/name
        (output/name).parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(chosen,output/name)
        (output/name).chmod(0o555 if name in ('darlingserver','host-launchd') else 0o444)
    record={**previous,'source':str(source),'server_build':str(build),'files':{name:digest(output/name) for name in previous['files']},
            'container':'xsim-bootstrap','prefix':args.prefix,'combined_runtime_regression_verified':False,
            'tests_pending':['installed wait timer regression','original runtime lifecycle smoke'],
            'installed_runtime_evidence':None,'server_lifetime_evidence':None,'installed':False,'commands':[]}
    if args.install:
        commands=[['docker','stop','--timeout','10','xsim-bootstrap']]
        commands += [['docker','cp',str(output/name),'xsim-bootstrap:/usr/libexec/darling/usr/lib/system/'+name]
                     for name in ('libsystem_kernel.dylib','libsystem_pthread.dylib','libsystem_platform.dylib','libxsim_kernel.dylib')]
        if has_host_launchd:
            commands.append(['docker','cp',str(output/'host-launchd'),'xsim-bootstrap:/usr/libexec/darling/sbin/launchd'])
        commands += [['docker','cp',str(output/'dyld'),'xsim-bootstrap:/usr/libexec/darling/usr/lib/dyld'],
                     ['docker','cp',str(output/'darlingserver'),'xsim-bootstrap:/usr/bin/darlingserver'],
                     ['docker','start','xsim-bootstrap'],
                     ['docker','exec','-d','xsim-bootstrap','/mnt/DATA/xsim-linux-cache/apfs-fuse/build/apfs-fuse','/runtime-image.dmg','/ios-mount']]
        for command in commands:subprocess.run(command,check=True)
        record['commands']=commands
        for _ in range(100):
            mounted=subprocess.run(['docker','exec','xsim-bootstrap','test','-f','/ios-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/sbin/launchd_sim'])
            if not mounted.returncode:break
            time.sleep(.1)
        else:raise RuntimeError('Original read-only APFS mount did not become available')
        if has_host_launchd:
            actual=subprocess.check_output(['docker','exec','xsim-bootstrap','sha256sum','/usr/libexec/darling/sbin/launchd'],text=True).split()[0]
            if actual != previous['files']['host-launchd']:
                raise RuntimeError('Installed host launchd hash mismatch')
        record['installed']=True
    (output/'snapshot.json').write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps({'snapshot':str(output/'snapshot.json'),'server_sha256':record['files']['darlingserver'],'prefix':args.prefix,'installed':record['installed']},indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-snapshot',type=Path,required=True);parser.add_argument('--server-build',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);parser.add_argument('--prefix',required=True)
    parser.add_argument('--install',action='store_true');raise SystemExit(main(parser.parse_args()))
