"""Detached display-owned repeated-presentation component measurement."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from tools import measure_display_mapdb as lifecycle
from tools import run_display_owned_server as owner
from tools import run_display_host_services as services
from tools.run_display_savedreply import admitted

BASE = Path('/mnt/DATA/xsim-linux-cache')
ROOT = BASE / 'display-sfb-lookup-20261108-r1'
EVIDENCE = Path('.cache/evidence/display-sfb-lookup-20261108-r1')
BUILD = ROOT / 'build'
PRIOR = BASE / 'display-springboard-savedreply-20261108-r1'
PREFIX = BASE / 'display-savedreply-prefix'


def build():
    BUILD.mkdir(parents=True, exist_ok=True)
    # Toolchain input is outside the hook's exported source tree.
    sysroot = Path(os.environ.get('XSIM_DARWIN_SYSROOT',
        '/home/sal/dev/xsim-linux/.cache/darling-root/usr/libexec/darling')).resolve()
    commands = []
    for source in ('tools/sfb_lookup_listener.c', 'tools/sfb_lookup_client.c',
                   'native/display/iosurface_export.c', 'native/display/bootstrap_legacy.c',
                   'native/display/bootstrap_host.c'):
        commands.append(['clang-19', '--target=x86_64-apple-macos11', '-ffreestanding', '-O2', '-Wall', '-Wextra', '-Werror', '-fno-stack-protector', '-fblocks', '-I', 'native/display', '-c', source, '-o', str(BUILD / (Path(source).stem+'.o'))])
    link = ['ld64.lld', '-arch', 'x86_64', '-platform_version', 'macos', '11', '11', '-syslibroot', str(sysroot), '-L'+str(sysroot/'usr/lib'), '-F'+str(sysroot/'System/Library/Frameworks'), '-lSystem', '-framework', 'Foundation', '-framework', 'CoreFoundation', str(services.PADDING_ADDON/'XsimIOSurface.dylib'), '-rpath', services.guest(services.PADDING_ADDON)]
    for name, source in [('sfb-listener','sfb_lookup_listener'),('sfb-client','sfb_lookup_client')]:
        commands.append(link + ['-o', str(BUILD/name), str(BUILD/(source+'.o')), str(BUILD/'iosurface_export.o'), str(BUILD/'bootstrap_legacy.o'), str(BUILD/'bootstrap_host.o')])
    records=[]
    for command in commands:
        start=time.monotonic(); r=subprocess.run(command,capture_output=True,text=True)
        records.append(dict(command=command, exit_code=r.returncode, stdout=r.stdout, stderr=r.stderr, elapsed_seconds=time.monotonic()-start))
        (EVIDENCE/'build.json').write_text(json.dumps(records,indent=2))
        if r.returncode: raise RuntimeError(r.stderr)
    for name in ('sfb-listener','sfb-client'): (BUILD/name).chmod(0o555)
    (BUILD/'snapshot.json').write_text(json.dumps(dict(files={'sfb-listener':hashlib.sha256((BUILD/'sfb-listener').read_bytes()).hexdigest()})))
    (BUILD/'snapshot.json').chmod(0o444)


def sample(proc=Path('/proc')):
    rows=[]
    for path in proc.iterdir():
        if not path.name.isdecimal(): continue
        try:
            argv=(path/'cmdline').read_bytes().split(b'\0')
            if argv[0].decode(errors='replace') not in (services.guest(BUILD/'sfb-listener'), services.guest(services.PADDING_ADDON/'iosurface-remote-server')): continue
            maps=(path/'maps').read_text()
            rows.append(dict(pid=int(path.name),image=argv[0].decode(),fds=len(list((path/'fd').iterdir())),maps=len(maps.splitlines()),surfaces=maps.count('/dev/shm/xsim-iosurface-')))
        except (FileNotFoundError,ProcessLookupError): continue
    return rows


def execute():
    stale = [p.name for p in ROOT.iterdir() if p.name not in ('build',) and not p.name.startswith('attempt')]
    if stale:
        raise FileExistsError('Preserve earlier attempt before launch: '+', '.join(sorted(stale)))
    start=time.monotonic()
    while True:
        r=subprocess.run(['pgrep','-af','[u]nittest|[m]easure_|[o]bserve_'],capture_output=True,text=True)
        load=os.getloadavg()
        with (EVIDENCE/'load-gates.jsonl').open('a') as f: f.write(json.dumps(dict(unix=time.time(),load=load,census=r.stdout,returncode=r.returncode))+'\n')
        if admitted(r.returncode,load[0]): break
        if time.monotonic()-start>7200: raise RuntimeError('load admission deadline')
        time.sleep(120)
    lifecycle.ROOT=ROOT; lifecycle.PREFIX=PREFIX; owner.OUTPUT=ROOT
    command=lifecycle.command
    command('disk-floor',['python3','tools/disk_floor.py'])
    command('entry',lifecycle.D+['python3',str(lifecycle.REPO/'tools/run_display_owned_server.py'),'audit',BASE/'display-ofd-r7-provider/snapshot.json'])
    entry=json.loads((ROOT/'entry.stdout').read_text()); assert not entry['server'] and not entry['originals']
    report=json.loads((PRIOR/'installed-report.json').read_text())
    svc=None; bridge=False
    try:
        owner.host_start_bridge();bridge=True
        for name,row in report['files'].items():
            if 'installed_path' not in row or name in ('libxsim_kernel_sim.dylib','libsystem_sim_kernel.dylib','libxsim_kernel_base_sim.dylib'): continue
            command('install-'+name,['docker','cp',row['snapshot'],'xsim-display:'+row['installed_path']])
            if name in ('darlingserver','mldr','host-launchd','dyld'): command('mode-'+name,lifecycle.D+['chmod','555',row['installed_path']])
        command('disk-floor-server',['python3','tools/disk_floor.py'])
        command('start-server',['docker','exec','--privileged','--user','root','-d','xsim-display','python3',str(lifecycle.REPO/'tools/run_display_owned_server.py'),'serve',ROOT,'candidate',PREFIX])
        until=time.monotonic()+65
        while not (ROOT/'candidate/startup-completed').exists():
            if time.monotonic()>until: raise RuntimeError('startup deadline')
            time.sleep(.1)
        services.LISTENER_SNAPSHOT=BUILD
        svc=services.Services(ROOT,prefix=PREFIX);svc.start()
        assert not svc.readiness_errors
        assets=json.loads((BASE/'display-host-bridge-installable-v3/bridge/ui-bridge-manifest.json').read_text())
        spec=next(x for x in assets['host_processes_in_order'] if x['name']=='sfb-listener')
        old='/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/display-ui-bridge-handoff-v1'
        env={k:v.replace(old,services.guest(svc.kit)) for k,v in spec['environment'].items()}
        _,env=services.host_arguments('sfb-client',[],env)
        env['XSIM_HOST_BOOTSTRAP_CONTEXT']='per-user'
        apple=spec['arguments'][spec['arguments'].index('--apple-library')+1]
        cmd=['docker','exec','--user','root','--env','DPREFIX='+str(PREFIX),'xsim-display','darling','shell','env']+[k+'='+v for k,v in env.items()]+[services.guest(BUILD/'sfb-client'),apple,services.guest(services.PADDING_ADDON/'XsimIOSurface.dylib')]
        command('disk-floor-client',['python3','tools/disk_floor.py'])
        log=(ROOT/'client.stdout').open('wb');err=(ROOT/'client.stderr').open('wb')
        child=subprocess.Popen(cmd,stdout=log,stderr=err)
        (ROOT/'client-command.json').write_text(json.dumps(dict(command=cmd,started=time.time())))
        until=time.monotonic()+900
        while child.poll() is None:
            command('sample',lifecycle.D+['python3','-m','tools.run_sfb_lookup','sample'])
            with (ROOT/'samples.jsonl').open('a') as f: f.write(json.dumps(dict(unix=time.time(),load=os.getloadavg(),receivers=json.loads((ROOT/'sample.stdout').read_text())))+'\n')
            if time.monotonic()>until: child.terminate();break
            time.sleep(.5)
        code=child.wait(); log.close();err.close()
        (ROOT/'client-result.json').write_text(json.dumps(dict(exit_code=code,elapsed_seconds=time.monotonic()-start)))
    finally:
        if svc is not None: svc.close()
        if (ROOT/'candidate').exists():
            command('stop-candidate',lifecycle.D+['touch',ROOT/'candidate/stop'])
            while not (ROOT/'candidate/final.json').exists(): time.sleep(.1)
        lifecycle.restore_accepted_providers(report,json.loads((BASE/'display-ofd-r7-provider/snapshot.json').read_text()))
        command('closing-audit',lifecycle.D+['python3',str(lifecycle.REPO/'tools/run_display_owned_server.py'),'audit',BASE/'display-ofd-r7-provider/snapshot.json'])
        if bridge:
            ident=json.loads((ROOT/'bridge-identity.json').read_text());assert owner.identity(ident['pid'])['birth']==ident['birth'];os.kill(ident['pid'],15)


if __name__=='__main__':
    if sys.argv[1]=='build': build()
    elif sys.argv[1]=='sample': print(json.dumps(sample()))
    else: execute()
