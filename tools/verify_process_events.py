#!/usr/bin/env python3
"""Record actual installed process-event diagnostics on one owned server."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

from verify_native_aux_acceptance import installed_hashes,server_pid,SIMULATOR_ENVIRONMENT,DATA_ENVIRONMENT

ROOT=Path(__file__).resolve().parents[1]

def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def main(args):
    snapshot=args.snapshot.resolve();files=json.loads(snapshot.read_text())['files']
    installed=installed_hashes(args.container);before=server_pid(args.container,args.prefix)
    actual={Path(path).name:value for path,value in installed.items()}
    actual['libxsim_kernel_sim.dylib']=digest(Path(args.overlay)/'usr/lib/system/libxsim_kernel.dylib')
    actual['libsystem_sim_kernel.dylib']=digest(Path(args.overlay)/'usr/lib/system/libsystem_sim_kernel.dylib')
    if any(files.get(name)!=value for name,value in actual.items()):raise RuntimeError('Installed candidate bytes differ')
    args.output.mkdir(parents=True,exist_ok=True)
    provider={'container':args.container,'prefix':args.prefix,'overlay':args.overlay,'installed':installed,
              'provider_snapshot':str(snapshot),'provider_snapshot_sha256':digest(snapshot)}
    runtime=ROOT/'.cache/large/runtime26-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'
    provider['original_apple_images_sha256']={name:digest(runtime/name) for name in ('usr/lib/dyld_sim','usr/lib/system/libsystem_c.dylib','usr/lib/system/libdispatch.dylib')}
    summary={'provider':provider,'server_pid_before':before,'gates':{},'simulator_boot_verified':False}
    for platform in args.platform or ('mac','sim'):
        for mode in args.mode or ('engine','named','dispatch'):
            name=f'{platform}-{mode}';program=(args.probe_dir or snapshot.parent).resolve()/f'process-event-{platform}'
            environment=[]
            if platform=='sim':
                overlay='/Volumes/SystemRoot'+args.overlay;data='/Volumes/SystemRoot'+args.data
                environment=['env',*[key+'='+overlay for key in SIMULATOR_ENVIRONMENT],
                    *[key+'='+data for key in DATA_ENVIRONMENT],'TMPDIR='+data+'/tmp/']
            command=['docker','exec','--user','root','--env','DPREFIX='+args.prefix,args.container,
                'timeout','--kill-after=5',str(args.timeout),'darling','shell',*environment,
                '/Volumes/SystemRoot'+str(program),mode]
            start=time.monotonic()
            stdout_path=args.output/(name+'.stdout');stderr_path=args.output/(name+'.stderr')
            with stdout_path.open('w') as stdout,stderr_path.open('w') as stderr:
                result=subprocess.run(command,stdout=stdout,stderr=stderr,text=True,timeout=args.timeout+20)
            captured=stdout_path.read_text();errors=stderr_path.read_text()
            record={'command':command,'exit_code':result.returncode,'stdout':captured,'stderr':errors,
                'elapsed_seconds':time.monotonic()-start,'program_sha256':digest(program),'provider':provider,
                'server_pid_after':server_pid(args.container,args.prefix)}
            record['passed']=result.returncode==0 and 'actual_exec_event=1 actual_exit_event=1 actual_wait_status37=1 child_cleanup=1' in captured
            (args.output/(name+'.json')).write_text(json.dumps(record,indent=2)+'\n')
            summary['gates'][name]={'passed':record['passed'],'exit_code':result.returncode,'elapsed_seconds':record['elapsed_seconds']}
            (args.output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
            print(json.dumps({'gate':name,**summary['gates'][name]}),flush=True)
    summary['server_pid_after']=server_pid(args.container,args.prefix)
    summary['passed']=all(value['passed'] for value in summary['gates'].values()) and before==summary['server_pid_after']
    (args.output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    return 0 if summary['passed'] else 1

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--container',default='xsim-native-aux')
    parser.add_argument('--prefix',required=True)
    parser.add_argument('--overlay',required=True)
    parser.add_argument('--data',default='/mnt/DATA/xsim-linux-cache/native-aux-data')
    parser.add_argument('--snapshot',type=Path,required=True)
    parser.add_argument('--probe-dir',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--platform',choices=('mac','sim'),action='append')
    parser.add_argument('--mode',choices=('engine','named','dispatch'),action='append')
    parser.add_argument('--timeout',type=int,default=180)
    raise SystemExit(main(parser.parse_args()))
