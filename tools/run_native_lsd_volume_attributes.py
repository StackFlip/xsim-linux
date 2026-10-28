#!/usr/bin/env python3
"""Reversible aux-only paired volume provider measurement. Never enters bootstrap."""
import json
import os
from pathlib import Path
import plistlib
import shutil
import sys
import threading
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import run_native_lsd_resource_identifier as r
from tools.observe_native_volume_attributes import capture
D=r.DATA
OUT=D/'native-lsd-volume-attributes-20261028-r1'
BUILD=OUT/'build-attempt1'
BASE=D/'bootstrap-platform-return-20261028-r1/prepared'
STAGE=OUT/'prepared'
PREFIX=D/'va1p'
PIN='800519f41d4518ce59237187e47c9b6b52e1530a6235a98aef82e7d9630c5e9a'
PROVIDER_PIN='65425a4d23c7bcc2255bdfab0426b8f5ba32c003f27e59810b4915099df43f18'

def verify_candidate_provider(provider, expected):
    """Bind the candidate to the caller's expected snapshot, before lifecycle work."""
    if not expected:raise ValueError('expected candidate snapshot required')
    return r.verify(Path(provider),expected)

def relocate(value):
    if isinstance(value,str):return value.replace(str(BASE),str(STAGE)).replace(str(D/'bprp'),str(PREFIX))
    if isinstance(value,list):return [relocate(v) for v in value]
    if isinstance(value,dict):return {k:relocate(v) for k,v in value.items()}
    return value

def relocate_overlay(source, destination):
    changed=[]
    for original in source.rglob('*'):
        if not original.is_symlink():continue
        target=Path(os.path.normpath(str(original.parent/os.readlink(original))))
        link=destination/original.relative_to(source)
        before=os.readlink(link)
        after=os.path.relpath(target,link.parent)
        link.unlink();link.symlink_to(after)
        changed.append(dict(path=str(link),before=before,after=after))
    return changed


def prepare():
    assert not STAGE.exists() and not PREFIX.exists()
    STAGE.mkdir()
    r.run('clone-prefix',['cp','-a','--reflink=always',str(D/'ri1p'),str(PREFIX)])
    marker=PREFIX/'.init.pid'
    if marker.exists():marker.rename(PREFIX/'.init.pid.retained-copy')
    for name in ['configuration','device']:
        r.run('clone-'+name,['cp','-a','--reflink=always',str(BASE/name),str(STAGE/name)])
    # Reuse only aux's existing adapter overlay, with checked original links.
    r.run('clone-overlay',['cp','-a','--reflink=always',str(D/'native-lsd-resource-identifier-20261028-r1/overlay'),str(STAGE/'overlay')])
    r.save('overlay-relocation',relocate_overlay(D/'native-lsd-resource-identifier-20261028-r1/overlay',STAGE/'overlay'))
    for name,source in [('libxsim_kernel.dylib','libxsim_kernel_sim.dylib'),('libsystem_sim_kernel.dylib','libsystem_sim_kernel.dylib')]:
        target=STAGE/'overlay/usr/lib/system'/name
        target.unlink();shutil.copyfile(BUILD/'provider'/source,target)
    for p in (STAGE/'configuration').rglob('*.plist'):
        p.write_bytes(plistlib.dumps(relocate(plistlib.loads(p.read_bytes())),sort_keys=False))
    manifest=relocate(json.loads((BASE/'configuration/manifest.json').read_text()))
    (STAGE/'generated-staging.json').write_text(json.dumps(manifest))
    (STAGE/'provider').symlink_to(BUILD/'provider')


def mount_runtime():
    # getfsstat exposes the genuine host FUSE mount path. Bind that same object
    # in the candidate's live mount namespace for its selected getattrlist path.
    server=next(p for p in r.processes() if p['comm']=='darlingserver')
    source=D/'native-credentials-runtime-mount'
    target=PREFIX/str(source).lstrip('/')
    target.mkdir(parents=True,exist_ok=True)
    r.run('live-runtime-directory',['nsenter','-t',str(server['pid']),'-m','mkdir','-p',str(target)])
    r.run('live-runtime-bind',['nsenter','-t',str(server['pid']),'-m','mount','--bind',str(source),str(target)])
    r.run('live-runtime-readonly',['nsenter','-t',str(server['pid']),'-m','mount','-o','remount,bind,ro',str(target)])
    r.save('live-runtime',dict(server=server,source=str(source),target=str(target)))


def main():
    verify_candidate_provider(BUILD/'provider',PROVIDER_PIN)
    r.OUT=OUT/('attempt4' if '--attempt4' in sys.argv else 'attempt3' if '--attempt3' in sys.argv else 'attempt2' if '--attempt2' in sys.argv else 'attempt1');r.OUT.mkdir(parents=True,exist_ok=True)
    r.PREFIX=PREFIX;r.PREPARED=STAGE;r.FROZEN=BUILD;r.PIN=PIN;r.PREPARED_PROVIDER_PIN=PROVIDER_PIN
    if '--attempt3' in sys.argv or '--attempt4' in sys.argv:
        prior=json.loads((OUT/'attempt2/original-pins.json').read_text())
        r.DMG_PIN=prior['dmg_sha256']
        r.save('inherited-dmg-pin',dict(source=str(OUT/'attempt2/original-pins.json'),source_sha256=r.sha(OUT/'attempt2/original-pins.json'),dmg_sha256=r.DMG_PIN))
    r.CAPTURE=capture;r.AFTER_START=mount_runtime
    if '--repair-overlay' in sys.argv:
        r.save('overlay-relocation-correction',relocate_overlay(D/'native-lsd-resource-identifier-20261028-r1/overlay',STAGE/'overlay'));return 0
    if '--inner' in sys.argv:
        if not STAGE.exists():prepare()
        return r.inner()
    r.run('container-start',['docker','start','xsim-native-aux'])
    try:
        return r.run('measurement',['docker','exec','--user','root','xsim-native-aux',r.PYTHON,'-B',str(Path(__file__).resolve()),'--inner',*(['--attempt4'] if '--attempt4' in sys.argv else ['--attempt3'] if '--attempt3' in sys.argv else ['--attempt2'] if '--attempt2' in sys.argv else [])],800,False)
    finally:
        r.run('container-stop',['docker','stop','xsim-native-aux'],120,False)
        r.run('container-final',['docker','inspect','-f','{{.State.Status}}','xsim-native-aux'])
if __name__=='__main__':sys.exit(main())
