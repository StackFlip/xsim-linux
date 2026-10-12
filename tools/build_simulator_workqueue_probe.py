#!/usr/bin/env python3
"""Link a genuine platform-7 worker/event probe through canonical Apple IDs."""
from pathlib import Path
import hashlib,json,struct,subprocess,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from xsim.macho import MachO

def build(destination):
    runtime=ROOT/'.cache/large/runtime26-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'
    libc=MachO.open(runtime/'usr/lib/system/libsystem_c.dylib')
    command=next(offset for kind,offset,_ in libc.commands if kind==0x1b)
    uuid=libc.data[command+8:command+24]
    source=ROOT/'native/workqueue_probe.c';object=destination/'workqueue_probe_sim.o'
    subprocess.run(['clang-19','--target=x86_64-apple-ios26.5-simulator','-ffreestanding','-std=c11','-O2',
       '-Wall','-Wextra','-Werror','-fno-stack-protector','-DXSIM_WORKQUEUE_INSTALLED','-DXSIM_WORKQUEUE_SIMULATOR',
       '-DXSIM_APPLE_LIBC_UUID='+','.join(hex(x) for x in uuid),'-c',str(source),'-o',str(object)],check=True)
    undefined=subprocess.check_output(['llvm-nm-19','--undefined-only','--just-symbol-name',str(object)],text=True).splitlines()
    tbd=destination/'workqueue-system-link-interface.tbd'
    tbd.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\ninstall-name: /usr/lib/libSystem.B.dylib\nexports:\n  - targets: [ x86_64-ios-simulator ]\n    symbols: [ '+', '.join(undefined)+' ]\n...\n')
    executable=destination/'workqueue_probe_sim'
    subprocess.run(['ld64.lld','-arch','x86_64','-platform_version','ios-simulator','26.5','26.5',str(tbd),str(object),'-o',str(executable)],check=True)
    report={'executable':str(executable.resolve()),'sha256':hashlib.sha256(executable.read_bytes()).hexdigest(),
            'platform':7,'apple_libc_uuid':uuid.hex(),'interfaces':'build-only declarations, canonical real runtime providers'}
    (destination/'workqueue_probe_sim.json').write_text(json.dumps(report,indent=2)+'\n')
    return executable
def build_simple(source,destination,name,extra=()):
    object=destination/(name+'.o');executable=destination/name
    subprocess.run(['clang-19','--target=x86_64-apple-ios26.5-simulator','-ffreestanding','-std=c11','-O2',
       '-Wall','-Wextra','-Werror','-fno-stack-protector',*extra,'-c',str(source),'-o',str(object)],check=True)
    symbols=subprocess.check_output(['llvm-nm-19','--undefined-only','--just-symbol-name',str(object)],text=True).splitlines()
    tbd=destination/(name+'-system.tbd')
    tbd.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\ninstall-name: /usr/lib/libSystem.B.dylib\nexports:\n  - targets: [ x86_64-ios-simulator ]\n    symbols: [ '+', '.join(symbols)+' ]\n...\n')
    subprocess.run(['ld64.lld','-arch','x86_64','-platform_version','ios-simulator','26.5','26.5',str(tbd),str(object),'-o',str(executable)],check=True)
    return executable
if __name__=='__main__':build(ROOT/'.cache/native-kernel')
