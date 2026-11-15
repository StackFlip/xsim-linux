#!/usr/bin/env python3
"""Run the existing non-Apple slice-A executable on a private source provider."""
import argparse,json,os,subprocess,time,hashlib
from pathlib import Path

def checked_name(name):
    if not name.startswith('xsim-clean-') or any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789-' for c in name):
        raise ValueError('private clean container name required')
    return name

def main():
    p=argparse.ArgumentParser();p.add_argument('--only-probes');p.add_argument('--no-startup-debugger',action='store_true');p.add_argument('--probe-timeout',type=int,default=30);p.add_argument('--probe-suite',type=Path);p.add_argument('--name',default='xsim-clean-source-m1-qualified');p.add_argument('--stage',type=Path,required=True);p.add_argument('--adapters',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True);a.evidence.mkdir(parents=True,exist_ok=True)
    name=checked_name(a.name);records=[]
    provenance={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [a.stage/'usr/bin/darlingserver',*list((a.stage/'usr/libexec/darling/usr/lib/system').glob('libsystem_*.dylib')),*list(a.adapters.glob('*.dylib')),a.adapters/'snapshot.json'] if p.is_file()}
    (a.evidence/'provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
    def run(c,label,timeout=180):
        t=time.monotonic()
        with (a.evidence/(label+'.stdout')).open('wb') as out, (a.evidence/(label+'.stderr')).open('wb') as err:
            completed=subprocess.run(list(map(str,c)),stdout=out,stderr=err,timeout=timeout)
        r=subprocess.CompletedProcess(completed.args,completed.returncode,(a.evidence/(label+'.stdout')).read_bytes(),(a.evidence/(label+'.stderr')).read_bytes())
        records.append(dict(command=list(map(str,c)),exit_code=r.returncode,elapsed_seconds=time.monotonic()-t))
        (a.evidence/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
        return r
    assert run(['python3','tools/disk_floor.py'],'disk').returncode==0
    assert run(['docker','run','-d','--name',name,'--network','none','--cap-add','SYS_ADMIN','--cap-add','SYS_PTRACE','--security-opt','seccomp=unconfined','--security-opt','apparmor=unconfined','-v',str(a.output)+':'+str(a.output),'xsim-darling:20260608','sleep','infinity'],'create').returncode==0
    try:
        assert run(['docker','cp',str(a.stage/'usr/libexec/darling')+'/.',name+':/usr/libexec/darling'],'install-core').returncode==0
        assert run(['docker','cp',str(a.stage/'usr/bin/darlingserver'),name+':/usr/bin/darlingserver'],'install-server').returncode==0
        for f in a.adapters.glob('libxsim*.dylib'):
            if '_sim.' not in f.name:
                assert run(['docker','cp',f,name+':/usr/libexec/darling/usr/lib/system/'+f.name],'install-'+f.name).returncode==0
        assert run(['docker','cp','/mnt/DATA/xsim-linux-cache/kernel-combined-20261110-r2/provider/host-launchd',name+':/usr/libexec/darling/sbin/launchd'],'install-host-launchd').returncode==0
        assert run(['docker','cp','/mnt/DATA/xsim-linux-cache/clean-source-conversion-20261112-r1/source_probe_launcher',name+':/mnt/DATA/xsim-linux-cache/clean-source-conversion-20261112-r1/source_probe_launcher'],'install-launcher').returncode==0
        prefix=a.output/'prefix'
        assert run(['docker','exec','--user','root',name,'mkdir','-p',str(prefix/'private/var/log'),'/v'],'alias-mkdir').returncode==0
        assert run(['docker','exec','--user','root',name,'chown','-R','1000:1000',str(prefix)],'prefix-owner').returncode==0
        assert run(['docker','exec','--user','root',name,'mount','--bind',str(prefix/'private/var/log'),'/v'],'alias-bind').returncode==0
        probe='/mnt/DATA/xsim-linux-cache/clean-xnu-fixes-20261112-r1/probe/slice_a_probe'
        target=a.output/'slice_a_probe';target.write_bytes(Path(probe).read_bytes());target.chmod(0o755)
        import threading
        def capture():
            time.sleep(6)
            r=subprocess.run(['docker','exec',name,'pgrep','mldr'],capture_output=True,text=True)
            for pid in r.stdout.split():
                run(['docker','exec','--user','root',name,'gdb','-q','-batch','-ex','set pagination off','-ex','thread apply all bt 20','-ex','info proc mappings','-ex','info registers','-ex','x/256gx $rsp','-ex','x/12i $pc','-ex','detach','-p',pid],'gdb-'+pid,20)
        worker=threading.Thread(target=capture)
        if not a.no_startup_debugger:worker.start()
        result=run(['docker','exec','-e','DSERVER_LOG_STDERR=1','-e','DSERVER_LOG_LEVEL=debug','-e','DPREFIX='+str(prefix),name,'sh','-c','trap "" PIPE; exec "$@"','probe-start','timeout','--kill-after=10','120','darling','shell','/Volumes/SystemRoot'+str(target)],'slice-a',150)
        if not a.no_startup_debugger:worker.join()
        server=run(['docker','exec',name,'pgrep','-x','darlingserver'],'server-pid').stdout.decode().strip()
        if server:
            direct=run(['docker','exec','--user','root',name,'timeout','--kill-after=3',str(a.probe_timeout),'nsenter','-t',server,'-m','/mnt/DATA/xsim-linux-cache/clean-source-conversion-20261112-r1/source_probe_launcher','env','__mldr_sockpath='+str(prefix/'.darlingserver.sock'),'__mldr_DYLD_ROOT_PATH=/usr/libexec/darling','/usr/libexec/darling/usr/libexec/darling/mldr','/usr/libexec/darling/usr/libexec/darling/vchroot',str(prefix),'/usr/bin/env','/Volumes/SystemRoot'+str(target)],'direct-slice-a',40)
            print('direct slice A exit',direct.returncode)
        if server and a.probe_suite:
            suite=json.loads((a.probe_suite/'build.json').read_text())
            for label,metadata in suite.items():
                if not metadata['success']:continue
                if a.only_probes and label not in a.only_probes.split(','):continue
                log=prefix/'private/var/log/dserver.log'
                offset=log.stat().st_size if log.exists() else 0
                executable=a.probe_suite/label
                if label=='fileport':
                    run(['docker','exec','--user','root',name,'mkdir','-p',str(prefix/'tmp/xsim-fileport')],'fileport-mkdir')
                    run(['docker','exec','--user','root',name,'chown','1000:1000',str(prefix/'tmp/xsim-fileport')],'fileport-owner')
                local=a.output/label;local.write_bytes(executable.read_bytes());local.chmod(0o755)
                run(['docker','exec','--user','root',name,'timeout','--kill-after=3',str(a.probe_timeout),'nsenter','-t',server,'-m','/mnt/DATA/xsim-linux-cache/clean-source-conversion-20261112-r1/source_probe_launcher','env','__mldr_sockpath='+str(prefix/'.darlingserver.sock'),'__mldr_DYLD_ROOT_PATH=/usr/libexec/darling','/usr/libexec/darling/usr/libexec/darling/mldr','/usr/libexec/darling/usr/libexec/darling/vchroot',str(prefix),'/usr/bin/env','/Volumes/SystemRoot'+str(local),*({'workloop':['/usr/lib/system/libxsim_kernel_base.dylib'],'afunix_dgram':['stream'],'fileport':['/tmp/xsim-fileport'],'csops_identity':['baseline']}.get(label,[]))],'direct-'+label,a.probe_timeout+10)
                if log.exists():
                    with log.open('rb') as stream:
                        stream.seek(offset);(a.evidence/('server-'+label+'.log')).write_bytes(stream.read())
        print('slice A exit',result.returncode)
        run(['docker','exec','-e','DSERVER_LOG_STDERR=1','-e','DSERVER_LOG_LEVEL=debug','-e','DPREFIX='+str(prefix),name,'timeout','--kill-after=10','60','darling','shutdown'],'shutdown',90)
    finally:run(['docker','rm','-f',name],'remove')
if __name__=='__main__':main()
