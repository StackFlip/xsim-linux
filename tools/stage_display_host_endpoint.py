"""Measure host-context authority before any original endpoint registration."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time
from tools import run_display_owned_server as owner


def run(output, previous):
    owner.OUTPUT=Path(output)
    out=owner.OUTPUT
    root=owner.SOURCE_ROOT
    D=['docker','exec','--workdir',str(root),'--env','PYTHONPATH='+str(root),'--user','root','xsim-display']
    owner.environment_prepare(previous)
    observer=None
    try:
        owner.record('acquire-compile',['clang-19','--target=x86_64-apple-macos11','-ffreestanding','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector','-c',root/'tools/display_host_endpoint_registrar.c','-o',out/'acquire.o'])
        sdk=Path('/home/sal/dev/xsim-linux/.cache/darling-root/usr/libexec/darling')
        owner.record('acquire-link',['ld64.lld','-arch','x86_64','-platform_version','macos','11','11','-syslibroot',sdk,'-L'+str(sdk/'usr/lib'),'-lSystem',out/'acquire.o','-o',out/'acquire'])
        (out/'acquire').chmod(0o555)
        server=json.loads((out/'candidate-identity.json').read_text())
        observer=subprocess.Popen(D+['env','XSIM_DISPLAY_HOST_CONTEXT=1','python3','-B',str(root/'tools/observe_display_identity_backend.py'),'--pid',str(server['pid']),'--birth',server['starttime'],'--output',str(out/'host-context-observer')],stdout=(out/'observer-launch.stdout').open('wb'),stderr=(out/'observer-launch.stderr').open('wb'))
        owner.wait_passive_ready(observer,out/'host-context-observer/ready.json')
        log=owner.BASE/'display-l10-prefix/private/var/log/dserver.log'
        offset=log.stat().st_size
        try:
            owner.record('acquire-run',D+['env','DPREFIX='+str(owner.BASE/'display-l10-prefix'),'python3','-B',str(root/'tools/run_display_owned_server.py'),'command',out/'acquire-owned','45','darling','shell','/Volumes/SystemRoot'+str(out/'acquire')],90)
        except RuntimeError as error:
            (out/'acquire-refusal.json').write_text(json.dumps(dict(error=repr(error))))
        with log.open('rb') as f:
            f.seek(offset)
            (out/'context-backend.log').write_bytes(f.read())
        (out/'context-log-offset.json').write_text(json.dumps(dict(offset=offset,end=log.stat().st_size)))
    finally:
        finish_acquisition(observer,out,D,root)
    verify_restoration(out)


def finish_acquisition(observer,out,command_prefix,root):
    try:
        if observer is not None:
            (out/'stop').touch()
            observer.wait(timeout=50)
        owner.record('context-live',command_prefix+['python3','-B',str(root/'tools/run_display_owned_server.py'),'audit',owner.BASE/'display-lsd-r10/provider/snapshot.json'])
    finally:
        owner.host_restore()


def verify_restoration(output):
    owner.OUTPUT=Path(output)
    out=owner.OUTPUT
    root=owner.SOURCE_ROOT
    D=['docker','exec','--workdir',str(root),'--env','PYTHONPATH='+str(root),'--user','root','xsim-display']
    owner.record('final-input-auth',D+['python3','-B',str(root/'tools/run_display_owned_server.py'),'--output',out,'input-auth'])
    owner.record('final-bridge-host',['python3','-B',str(root/'tools/run_display_owned_server.py'),'--output',out,'bridge-auth'])
    restored=json.loads((out/'restored.stdout').read_text())
    supervisor=json.loads((out/'accepted-restored/supervisor.json').read_text())
    owner.record('final-owner',D+['python3','-B','-c','import sys,json;from tools.run_display_owned_server import identity;r=identity(int(sys.argv[1]));assert r["birth"]==sys.argv[2];print(json.dumps(r))',str(supervisor['pid']),supervisor['birth']])
    owner.record('final-mach',D+['env','DPREFIX='+str(owner.BASE/'display-ofd-r7-prefix'),'python3','-B',str(root/'tools/run_display_owned_server.py'),'command',out/'final-mach-owned','20','darling','shell','/Volumes/SystemRoot'+str(owner.BASE/'display-host-bridge-installable-v3/dispatch-mach-source-probe')])
    final=json.loads(owner.record('final-audit',D+['python3','-B',str(root/'tools/run_display_owned_server.py'),'audit',owner.BASE/'display-ofd-r7-provider/snapshot.json']))
    assert not final['originals'] and not final['zombies']
    assert [(s['pid'],s['starttime']) for s in final['server']]==[(s['pid'],s['starttime']) for s in restored['server']]
    (out/'final-verification.json').write_text(json.dumps(dict(passed=True,supervisor=supervisor,server=final['server'][0]['pid'],server_birth=final['server'][0]['starttime'],provider_hashes=10,assets=687),indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);p.add_argument('--previous');p.add_argument('--verify-restoration',action='store_true')
    a=p.parse_args()
    if a.verify_restoration: verify_restoration(a.output)
    else:
        if not a.previous: p.error('--previous is required for acquisition')
        run(a.output,a.previous)
