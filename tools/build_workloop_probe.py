#!/usr/bin/env python3
"""Build public platform7 workloop and Mach timer probes without modifying Apple images."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from xsim.macho import MachO


def build(runtime,destination,poll=False,auxiliary=False,timer=False):
    destination.mkdir(parents=True,exist_ok=True)
    poll=poll or auxiliary
    source=ROOT/('native/mach_timer_probe.c' if timer else 'native/workloop_poll_probe.c' if poll else 'native/workloop_probe.c')
    stem='mach_timer_probe_sim' if timer else 'workloop_aux_probe_sim' if auxiliary else 'workloop_poll_probe_sim' if poll else 'workloop_probe_sim'
    libc_path=runtime/'usr/lib/system/libsystem_c.dylib'
    original=libc_path.read_bytes();libc=MachO(original)
    command=next(offset for kind,offset,_ in libc.commands if kind==0x1b)
    uuid=libc.data[command+8:command+24]
    obj=destination/(stem+'.o');executable=destination/stem
    commands=[['clang-19','--target=x86_64-apple-ios26.5-simulator','-ffreestanding','-std=c11','-O2',
               '-Wall','-Wextra','-Werror','-fno-stack-protector','-DXSIM_WORKLOOP_INSTALLED','-DXSIM_WORKLOOP_SIMULATOR',
               '-DXSIM_APPLE_LIBC_UUID='+','.join(hex(x) for x in uuid),'-c',str(source),'-o',str(obj)]]
    if auxiliary:commands[0].insert(1,'-DXSIM_WORKLOOP_AUXILIARY')
    subprocess.run(commands[0],check=True)
    nm=['llvm-nm-19','--undefined-only','--just-symbol-name',str(obj)]
    undefined=subprocess.check_output(nm,text=True).splitlines()
    tbd=destination/(stem+'-link-interface.tbd')
    tbd.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\ninstall-name: /usr/lib/libSystem.B.dylib\nexports:\n  - targets: [ x86_64-ios-simulator ]\n    symbols: [ '+', '.join(undefined)+' ]\n...\n')
    commands.append(['ld64.lld','-arch','x86_64','-platform_version','ios-simulator','26.5','26.5',str(tbd),str(obj),'-o',str(executable)])
    subprocess.run(commands[-1],check=True)
    report={'executable':str(executable.resolve()),'sha256':hashlib.sha256(executable.read_bytes()).hexdigest(),
            'platform':7,'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'apple_libc_uuid':uuid.hex(),
            'apple_libc_sha256':hashlib.sha256(original).hexdigest(),'commands':commands,'symbol_inventory_command':nm,
            'interfaces':('build-only canonical System declarations; public mk_timer and Mach calls' if timer else 'build-only canonical System declarations; public pthread_workqueue_setup/kevent_id; explicit actual adapter diagnostics via dlsym'),
            'runtime_execution_verified':False}
    (destination/(stem+'.json')).write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2));return executable


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime-root',type=Path,required=True)
    parser.add_argument('--output',type=Path,default=ROOT/'.cache/native-workloop')
    parser.add_argument('--poll',action='store_true',help='Build the real bound-servicer Mach data/poll probe')
    parser.add_argument('--auxiliary',action='store_true',help='Check real linear auxiliary bytes and ext[3] through bound-servicer Mach polls')
    parser.add_argument('--timer',action='store_true',help='Build the genuine preallocated Mach timer lifecycle probe')
    args=parser.parse_args()
    if args.timer and (args.poll or args.auxiliary):parser.error('--timer cannot be combined with workloop variants')
    build(args.runtime_root,args.output,args.poll,args.auxiliary,args.timer)
