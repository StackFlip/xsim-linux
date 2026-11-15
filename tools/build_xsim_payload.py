"""Compose frozen host payload metadata from the new build's artifacts."""
import json
import os
import shutil
from pathlib import Path
from tools.build_xsim import sha


def compose(root):
    root = Path(root)
    from tools.build_validation_payload import build
    build(root)
    display = root/'display'
    import subprocess
    source=Path('/mnt/DATA/xsim-linux-cache/apfs-fuse')
    pin=subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()
    if pin!='66b86bd525e8cb90f9012543be89b1f092b75cf3':raise ValueError('apfs-fuse pin changed')
    if subprocess.check_output(['git','-C',str(source),'status','--porcelain','--ignore-submodules=none']):raise ValueError('dirty apfs-fuse source')
    dest=root/'apfs-source';dest.mkdir()
    paths=subprocess.check_output(['git','-C',str(source),'ls-files','--recurse-submodules','-z']).split(b'\0')
    for name in paths:
        if not name:continue
        name=os.fsdecode(name);target=dest/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source/name,target)
    (root/'apfs-source-pin.json').write_text(json.dumps(dict(commit=pin,submodules=subprocess.check_output(['git','-C',str(source),'submodule','status'],text=True))))
    shutil.copytree(Path(__file__).resolve().parents[1]/'tools',root/'controller/tools',ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copytree(Path(__file__).resolve().parents[1]/'xsim',root/'controller/xsim',ignore=shutil.ignore_patterns('__pycache__'))
    # The host kit layout is kept for the controller's existing service contract.
    kit = root/'host-kit'; bridge=kit/'bridge'; bridge.mkdir(parents=True)
    for p in display.iterdir():
        if p.is_file(): shutil.copy2(p, bridge/p.name)
    for sub in ('wire','shmem','host-init'):
        for p in (display/sub).glob('*.dylib'): shutil.copy2(p,bridge/p.name)
    shutil.copy2(root/'viewer/xsim-display',bridge/'xsim-display')
    shutil.copytree(display/'IOSurface.framework',bridge/'IOSurface.framework',symlinks=True)
    # Explicit current contract; no historical capsules opened at runtime.
    guest='/Volumes/SystemRoot'+str(bridge)
    injections={
        'iosurface-remote-server':['XsimUlock','XsimXPCShmem','XsimXPCStringWire'],
        'sfb-listener':['XsimLog','XsimWeakMap','XsimFence','XsimUlock'],
        'indigo-input-bridge':['XsimUlock'],
    }
    args={
        'iosurface-remote-server':['--service','com.apple.IOSurface.Remote'],
        'sfb-listener':['com.apple.CoreSimulator.SimFramebufferServer','<darwin frame socket>','--runtime','--width','1170','--height','2532','--apple-library','/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/apple-system26/Library/Developer/PrivateFrameworks/CoreSimulator.framework/Versions/A/Frameworks/SimFramebuffer.framework/Versions/A/SimFramebuffer','--trace-origin','1'],
        'indigo-input-bridge':['<darwin input socket>'],
    }
    markers={'iosurface-remote-server':'IOSurface.Remote ready','sfb-listener':'presentation listener ready','indigo-input-bridge':'registration listener ready'}
    rows=[]
    for name in args:
        env={'XSIM_HOST_BOOTSTRAP_CONTEXT':'inherited','DYLD_FORCE_FLAT_NAMESPACE':'1','DYLD_FRAMEWORK_PATH':guest,'DYLD_INSERT_LIBRARIES':':'.join(guest+'/'+n+'.dylib' for n in injections[name])}
        if name=='iosurface-remote-server':env['XSIM_HOST_XPC_STRING_WIRE']='1'
        if name=='sfb-listener':env['SIMULATOR_FRAMEBUFFER_FRAMEWORK']='1'
        rows.append(dict(name=name,environment=env,arguments=[guest+'/'+name,*args[name]],ready_marker=markers[name]))
    (bridge/'ui-bridge-manifest.json').write_text(json.dumps(dict(host_processes_in_order=rows),indent=2))
    (display/'host-mode-configuration.json').write_text(json.dumps(dict(width=1170,height=2532,preferred_ui_scale=3,refresh_available=True,refresh_centihz=14388,pixel_format='BGRA',colorspace=1,hdr=0,model_identifier='iPhone18,5',device_profile='/mnt/DATA/xsim-linux-cache/apple-system26/Library/Developer/CoreSimulator/Profiles/DeviceTypes/iPhone 17e.simdevicetype/Contents/Resources/profile.plist',device_profile_sha256='d7aca161450fa32d03e60a827eb06d4804c80609f33499c60749b02cc2ef5fd8',refresh_source='QScreen::refreshRate',refresh_hz=143.88173525506338)))
    (display/'addon.json').write_text(json.dumps({'host_environment':{'iosurface-remote-server':{'DYLD_LIBRARY_PATH':'<installed-bridge>'}}}))
    helpers=root/'helpers';helpers.mkdir()
    for name in ('bootstrap-host-rendezvous','bootstrap-numeric-exec','bootstrap-runtime-launch'):
        shutil.copy2(display/name,helpers/name)
    for directory in (kit,display,helpers):
        files={str(p.relative_to(directory)):sha(p) for p in directory.rglob('*') if p.is_file() and p.name!='snapshot.json'}
        (directory/'snapshot.json').write_text(json.dumps(dict(files=files),indent=2))
        for p in directory.rglob('*'):
            if p.is_file() and not p.is_symlink():p.chmod(0o555 if p.stat().st_mode&0o111 else 0o444)
        if directory==helpers:directory.chmod(0o555)


if __name__=='__main__':
    import sys
    compose(sys.argv[1])
