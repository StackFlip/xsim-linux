"""Run authored host probes in a newly owned, private container and prefix."""
import json
import os
import subprocess
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import workloop_wait_round as r, cache_disk_gate
from tools import run_image_cache_lifetime as common

def run(variant,attempt=""):
    run_label=variant+attempt
    common.EVIDENCE=r.EVIDENCE
    root=r.OUT/('component-'+run_label);reuse=root.exists();root.mkdir(exist_ok=True)
    bundle=r.CONTROL if variant=='control' else r.OUT/variant/'bundle'
    name=os.environ.get('XSIM_COMPONENT_PREFIX','xsim-workloop-r8-component-')+run_label
    def command(label,c,**kw):return common.command('component-'+run_label+('-oversize' if os.environ.get('XSIM_OVERSIZE_ONLY') else '')+'-'+label,c,**kw)
    cache_disk_gate.gate(r.EVIDENCE/'disk-gates.jsonl','component-'+variant)
    command('floor',[sys.executable,'tools/disk_floor.py'])
    spec=json.loads(subprocess.check_output(['docker','inspect','xsim-display']))[0]
    args=['docker','create','--name',name,'--cap-add','SYS_ADMIN','--cap-add','SYS_PTRACE','--device','/dev/fuse','--security-opt','seccomp=unconfined','--security-opt','apparmor=unconfined']
    for m in spec['Mounts']:args+=['--mount','type=bind,source='+m['Source']+',target='+m['Destination']+('' if m['RW'] else ',readonly')]
    if not reuse:command('create',args+['--workdir','/workspace','xsim-v1:base-r1'])
    command('start',['docker','start',name])
    try:
        provider=bundle/'provider';manifest=json.loads((provider/'snapshot.json').read_text())
        for f in manifest['files']:
            if f.endswith('_sim.dylib') or f=='libsystem_sim_kernel.dylib':continue
            target='/usr/bin/darlingserver' if f=='darlingserver' else '/usr/libexec/darling/usr/libexec/darling/mldr' if f=='mldr' else '/usr/libexec/darling/sbin/launchd' if f=='host-launchd' else '/usr/libexec/darling/usr/lib/dyld' if f=='dyld' else '/usr/libexec/darling/usr/lib/system/'+f
            command('install-'+f,['docker','cp',str(provider/f),name+':'+target])
            command('mode-'+f,['docker','exec','--user','root',name,'chmod','555' if f in ('darlingserver','mldr','dyld','host-launchd') else '444',target])
        prefix=root/'prefix'
        command('startup',['docker','exec','-e','DPREFIX='+str(prefix),name,'timeout','--kill-after=2','6','darling','shell','/usr/bin/true'],check=False)
        raw=command('server-pids',['docker','exec',name,'pgrep','-x','darlingserver'])
        rows=command('server-states',['docker','exec',name,'ps','-eo','pid,stat,comm']).stdout.splitlines()
        live=[r.split()[0] for r in rows if len(r.split())==3 and r.split()[2]=='darlingserver' and not r.split()[1].startswith('Z')]
        if len(live)!=1:raise RuntimeError('expected one live private server: '+repr(live))
        pid=live[0]
        if not pid.isdigit():raise RuntimeError('expected one private server')
        command('launcher-build',['cc',str(r.ROOT/'tools/source_probe_launcher.c'),'-o',str(root/'launcher')])
        for probe_spec in (tuple(os.environ['XSIM_COMPONENT_PROBES'].split(',')) if os.environ.get('XSIM_COMPONENT_PROBES') else ('workloop_oversize',) if os.environ.get('XSIM_OVERSIZE_ONLY') else ('workloop','workloop_latency')):
            probe,*probe_args=probe_spec.split(':')
            command(probe_spec.replace(':','-'),['docker','exec','--user','root',name,'timeout','--kill-after=3','30','nsenter','-t',pid,'-m',str(root/'launcher'),'env','__mldr_sockpath='+str(prefix/'.darlingserver.sock'),'__mldr_DYLD_ROOT_PATH=/usr/libexec/darling','/usr/libexec/darling/usr/libexec/darling/mldr','/usr/libexec/darling/usr/libexec/darling/vchroot',str(prefix),'/usr/bin/env','/Volumes/SystemRoot'+str(r.OUT/'probes'/probe),'/usr/lib/system/libxsim_kernel_base.dylib',*probe_args])
    finally:command('stop',['docker','stop','-t','10',name],check=False)
if __name__=='__main__':run(sys.argv[1],sys.argv[2] if len(sys.argv)>2 else '')
