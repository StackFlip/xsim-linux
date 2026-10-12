#!/usr/bin/env python3
"""Check original iOS main/fork/exec and event polling in one isolated server."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

from verify_native_bank_lifetime import server_pid,settled

ROOT=Path(__file__).resolve().parents[1]
TRUNCATE_SHA='207563e70d76fe8ffc70265c61f0ce9e400888df4e0c6cbff945552cbd446f54'


def main(args):
    output=args.output;output.mkdir(parents=True,exist_ok=True)
    data=args.data_dir.resolve();data.mkdir(parents=True,exist_ok=True);(data/'tmp').mkdir(exist_ok=True)
    darwin_data='/Volumes/SystemRoot'+str(data)
    environment={'DYLD_ROOT_PATH':args.runtime_root,'IPHONE_SIMULATOR_ROOT':args.runtime_root,'SIMULATOR_ROOT':args.runtime_root,
                 'HOME':darwin_data,'CFFIXED_USER_HOME':darwin_data,'SIMULATOR_SHARED_RESOURCES_DIRECTORY':darwin_data,
                 'IPHONE_SHARED_RESOURCES_DIRECTORY':darwin_data,'TMPDIR':darwin_data+'/tmp/'}
    base=['docker','exec','--env','DPREFIX='+args.prefix,args.container,'timeout','--kill-after=5','90','darling','shell','env',
          *[key+'='+value for key,value in environment.items()]]
    record={'container':args.container,'prefix':args.prefix,'environment':environment,'gui_boot_verified':False,'passed':False,'checks':{}}
    try:
        pid=server_pid(args.container,args.prefix);record['server_pid']=pid
        snapshot=json.loads(args.snapshot.read_text());record['snapshot']=str(args.snapshot.resolve());record['snapshot_files']=snapshot['files']
        original=args.linux_runtime_root/'usr/bin/truncate';actual=hashlib.sha256(original.read_bytes()).hexdigest()
        if actual!=TRUNCATE_SHA:raise RuntimeError('Original supplied truncate hash changed')
        target=data/'truncate-lifecycle-smoke.bin';target.write_bytes(b'xsim lifecycle test')
        initial=target.stat().st_size
        programs={'truncate':[args.runtime_root+'/usr/bin/truncate','-s','4097',darwin_data+'/'+target.name],
                  'audit_fork_exec':['/Volumes/SystemRoot/workspace/.cache/native-audit-generation/audit_generation_probe_sim'],
                  'workloop_baseline':['/Volumes/SystemRoot/workspace/.cache/native-workloop/workloop_probe_sim',args.runtime_root+'/usr/lib/system/libxsim_kernel.dylib'],
                  'workloop_poll':['/Volumes/SystemRoot/workspace/.cache/native-workloop/workloop_poll_probe_sim',args.runtime_root+'/usr/lib/system/libxsim_kernel.dylib']}
        for name,arguments in programs.items():
            command=[*base,*arguments];start=time.monotonic();result=subprocess.run(command,capture_output=True,text=True,timeout=100)
            check={'command':command,'exit_code':result.returncode,'elapsed_seconds':time.monotonic()-start,'stdout':result.stdout,'stderr':result.stderr}
            if name=='truncate':check.update(original_sha256=actual,original_apple_binary_modified=False,initial_file_size=initial,resulting_file_size=target.stat().st_size)
            (output/(name+'.json')).write_text(json.dumps(check,indent=2)+'\n');record['checks'][name]=check
            if result.returncode or (name=='truncate' and target.stat().st_size!=4097):raise RuntimeError('Original runtime check failed: '+name)
            if server_pid(args.container,args.prefix)!=pid:raise RuntimeError('Server restarted during '+name)
        record['final_voucher_counters']=settled(args.container,pid)
        record['final_server_pid']=server_pid(args.container,args.prefix)
        record['passed']=record['final_server_pid']==pid
    except Exception as error:
        record['error']=str(error)
    (output/'verification.json').write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps({'passed':record['passed'],'error':record.get('error'),'server_pid':record.get('server_pid'),'checks':{k:v['exit_code'] for k,v in record['checks'].items()},'evidence':str(output/'verification.json')},indent=2))
    return 0 if record['passed'] else 1


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--container',required=True);parser.add_argument('--prefix',required=True)
    parser.add_argument('--runtime-root',required=True)
    parser.add_argument('--linux-runtime-root',type=Path,required=True)
    parser.add_argument('--data-dir',type=Path,default=ROOT/'.cache/large/device26-bootstrap-isolated/data')
    parser.add_argument('--snapshot',type=Path,default=ROOT/'.cache/large/bootstrap-bank-final-provider-snapshot/snapshot.json')
    parser.add_argument('--output',type=Path,default=ROOT/'.cache/evidence/bootstrap-runtime-lifecycle-smoke')
    raise SystemExit(main(parser.parse_args()))
