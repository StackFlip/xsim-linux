"""Measure host-context authority before any original endpoint registration."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time
from tools import run_display_owned_server as owner


def run(output, previous, register_original=False):
    owner.OUTPUT=Path(output)
    out=owner.OUTPUT
    root=owner.SOURCE_ROOT
    D=['docker','exec','--workdir',str(root),'--env','PYTHONPATH='+str(root),'--user','root','xsim-display']
    observer=None
    services=None
    try:
        owner.environment_prepare(previous)
        owner.record('acquire-compile',['clang-19','--target=x86_64-apple-macos11','-ffreestanding','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector','-c',root/'tools/display_host_endpoint_registrar.c','-o',out/'acquire.o'])
        sdk=Path('/home/sal/dev/xsim-linux/.cache/darling-root/usr/libexec/darling')
        owner.record('acquire-link',['ld64.lld','-arch','x86_64','-platform_version','macos','11','11','-syslibroot',sdk,'-L'+str(sdk/'usr/lib'),'-lSystem',out/'acquire.o','-o',out/'acquire'])
        (out/'acquire').chmod(0o555)
        server=json.loads((out/'candidate-identity.json').read_text())
        observer=subprocess.Popen(D+['env','XSIM_DISPLAY_HOST_CONTEXT=1','python3','-B',str(root/'tools/observe_display_identity_backend.py'),'--pid',str(server['pid']),'--birth',server['starttime'],'--output',str(out/'host-context-observer')],stdout=(out/'observer-launch.stdout').open('wb'),stderr=(out/'observer-launch.stderr').open('wb'))
        owner.wait_passive_ready(observer,out/'host-context-observer/ready.json')
        log=owner.BASE/'display-l10-prefix/private/var/log/dserver.log'
        offset=log.stat().st_size
        from tools.run_display_host_services import Services
        services=Services(out)
        services.start()
        try:
            owner.record('acquire-run',D+['env','DPREFIX='+str(owner.BASE/'display-l10-prefix'),'python3','-B',str(root/'tools/run_display_owned_server.py'),'command',out/'acquire-owned','45','darling','shell','/Volumes/SystemRoot'+str(out/'acquire')],90)
        except RuntimeError as error:
            (out/'acquire-refusal.json').write_text(json.dumps(dict(error=repr(error))))
        with log.open('rb') as f:
            f.seek(offset)
            (out/'context-backend.log').write_bytes(f.read())
        (out/'context-log-offset.json').write_text(json.dumps(dict(offset=offset,end=log.stat().st_size)))
        if register_original:
            if services.readiness_errors or (out/'acquire-refusal.json').exists():
                raise RuntimeError('real managed authority prerequisite failed')
            (out/'stop').touch();observer.wait(timeout=50);observer=None;(out/'stop').unlink()
            original_round(out,D,root)
    finally:
        try:
            if services is not None: services.close()
        finally:
            try:
                finish_acquisition(observer,out,D,root)
            finally:
                if (out/"restored.stdout").exists(): verify_restoration(out)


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
    recovered=(out/'recovered-census.stdout').exists()
    restored=json.loads((out/('recovered-census.stdout' if recovered else 'restored.stdout')).read_text())
    supervisor=json.loads((out/('accepted-recovered' if recovered else 'accepted-restored')/'supervisor.json').read_text())
    owner.record('final-owner',D+['python3','-B','-c','import sys,json;from tools.run_display_owned_server import identity;r=identity(int(sys.argv[1]));assert r["birth"]==sys.argv[2];print(json.dumps(r))',str(supervisor['pid']),supervisor['birth']])
    owner.record('final-mach',D+['env','DPREFIX='+str(owner.BASE/'display-ofd-r7-prefix'),'python3','-B',str(root/'tools/run_display_owned_server.py'),'command',out/'final-mach-owned','20','darling','shell','/Volumes/SystemRoot'+str(owner.BASE/'display-host-bridge-installable-v3/dispatch-mach-source-probe')])
    final=json.loads(owner.record('final-audit',D+['python3','-B',str(root/'tools/run_display_owned_server.py'),'audit',owner.BASE/'display-ofd-r7-provider/snapshot.json']))
    assert not final['originals'] and not final['zombies']
    assert [(s['pid'],s['starttime']) for s in final['server']]==[(s['pid'],s['starttime']) for s in restored['server']]
    (out/'final-verification.json').write_text(json.dumps(dict(passed=True,supervisor=supervisor,server=final['server'][0]['pid'],server_birth=final['server'][0]['starttime'],provider_hashes=10,assets=687),indent=2))


def namespace_popen(original, root):
    """Substitute the qualified receiver watcher for this request's domain watcher."""
    def launch(argv, *args, **kwargs):
        if (os.environ.get('XSIM_DISPLAY_INSTALLATION_LIFECYCLE') == '1'
                and isinstance(argv,list) and '--service' in argv
                and argv[argv.index('--service')+1]=='bootstrap-domain'):
            argv=[str(root/'tools/observe_display_installation_lifecycle.py') if str(v)==str(root/'tools/observe_display_notifyd.py') else v for v in argv]
        elif (os.environ.get('XSIM_DISPLAY_INSTALLATION_NAMESPACE') == '1'
                and isinstance(argv, list) and '--service' in argv
                and argv[argv.index('--service')+1] == 'bootstrap-domain'):
            argv = [str(root/'tools/observe_display_installation_namespace.py')
                    if str(value) == str(root/'tools/observe_display_notifyd.py') else value
                    for value in argv]
        if os.environ.get('XSIM_DISPLAY_INSTALLATION_LIFECYCLE')=='1' and isinstance(argv,list) and '--container-original' in argv:
            argv=list(argv);argv[2:2]=['--env','XSIM_DISPLAY_INSTALLATION_LIFECYCLE=1']
        return original(argv, *args, **kwargs)
    return launch


def original_round(out, command_prefix, root):
    configuration=owner.BASE/'display-liblaunch-spawn-contract-20261027-r1/configuration'
    staged=[]
    def transaction(name, restore=False):
        if name=='installation':
            code="import sys;sys.path.insert(0,"+repr(str(root/'tools'))+");from tools.run_display_ls_client import installation_job_transaction as f;f(sys.argv[1],sys.argv[2],sys.argv[3],restore="+repr(restore)+")"
            return command_prefix+['python3','-B','-c',code,configuration,out,'/ios-mount-root/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot']
        if name=='child': return command_prefix+['python3','-B',str(root/'tools/run_display_ls_client.py'),'unstage' if restore else 'stage',out]
        function='memory_warning_transaction' if name=='memory' else 'notifyd_selector_transaction'
        source=owner.BASE/'display-liblaunch-spawn-contract-20261027-r1/device/data' if name=='memory' else configuration
        code="import sys;sys.path.insert(0,"+repr(str(root/'tools'))+");from run_display_ls_client import "+function+";"+function+"(sys.argv[1],sys.argv[2],restore="+repr(restore)+(",service="+repr(name) if name in ('notifyd','lsd','containermanagerd.system') else '')+")"
        return command_prefix+['python3','-B','-c',code,source,out]
    try:
        for name in (('child','memory','notifyd','lsd','containermanagerd.system','installation') if os.environ.get('XSIM_DISPLAY_INSTALLATION_LIFECYCLE')=='1' else ('child','memory','notifyd','lsd','containermanagerd.system')):
            owner.record('stage-'+name,transaction(name));staged.append(name)
        if os.environ.get('XSIM_DISPLAY_SPRINGBOARD')=='1':
            code="import sys;sys.path.insert(0,"+repr(str(root/'tools'))+");from run_display_ls_client import prepare_ui_after_seeding;prepare_ui_after_seeding(*sys.argv[1:])"
            owner.record('stage-ui',command_prefix+['python3','-B','-c',code,configuration,out,'/ios-mount-root/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'])
        os.environ['XSIM_DISPLAY_REGISTER_HOST']='1'
        original_popen = subprocess.Popen
        subprocess.Popen = namespace_popen(original_popen, root)
        try:
            owner.host_measure(registration=True,notifyd=True,copyout=True,startup=True,container=True)
        finally:
            subprocess.Popen = original_popen
    finally:
        errors=[]
        for name in reversed(staged):
            try:owner.record('unstage-'+name,transaction(name,True))
            except Exception as e:errors.append(repr(e))
        if errors:raise RuntimeError(errors)


def registrar_controller(base, out):
    from tools.run_display_owned_server import Command
    library='/Volumes/SystemRoot'+str(owner.BASE/'display-lsd-r10-overlay/usr/lib/system/host/liblaunch_sim.dylib')
    helper=owner.BASE/'bootstrap-host-rendezvous-numeric-v53-v2'
    import hashlib
    manifest=json.loads((helper/'snapshot.json').read_text())
    for name,sha in manifest['files'].items():
        assert hashlib.sha256((helper/name).read_bytes()).hexdigest()==sha
        assert not (helper/name).stat().st_mode & 0o222
    (out/'registrar-inputs.json').write_text(json.dumps(manifest,indent=2))
    configuration=json.loads((owner.BASE/'display-liblaunch-spawn-contract-20261027-r1/configuration/environment.json').read_text())
    def command(mode):
        return Command('host-'+mode,('env','DPREFIX='+str(owner.BASE/'display-l10-prefix'),'darling','shell','env','XSIM_BOOTSTRAP_REGISTRAR_EUID=1000','/Volumes/SystemRoot'+str(helper/'bootstrap-host-rendezvous'),mode,library,configuration['XPC_SIMULATOR_LAUNCHD_NAME']),140)
    class RegisteredController(base):
        def helper(self, cmd, cleanup=False):
            if cmd.name=='original-api-client' and not cleanup:
                deadline=time.monotonic()+45
                while not list((out/'domain-observer').glob('*/ready.json')):
                    if time.monotonic()>deadline:raise RuntimeError('original domain observer not armed before registrar')
                    time.sleep(.02)
                self.state['managed_registration_attempted']=True
                result=super().helper(command('register-parent'))
                (out/'original-registration-result.json').write_text(json.dumps(result,indent=2))
                if not result['successful']:raise RuntimeError('original host registration failed')
                self.state['managed_registration_completed']=True
                if os.environ.get('XSIM_DISPLAY_INSTALLATION_LIFECYCLE')=='1':
                    observe_installation_before_lookup(out)
            if cmd.name=='unload':
                (out/'installation-controller-cleanup.json').write_text(json.dumps(dict(unix=time.time(),cause='explicit controller cleanup')))
            if cmd.name=='unload' and self.state.get('managed_registration_completed'):
                result=super().helper(command('unregister-parent'),cleanup=True)
                (out/'original-unregistration-result.json').write_text(json.dumps(result,indent=2))
                if not result['successful']: self.state['failure']='original endpoint removal failed'
            return super().helper(cmd,cleanup=cleanup)
    return RegisteredController


def observe_installation_before_lookup(out, seconds=45):
    """Permit demand only after the fresh registration-time ownership sample."""
    deadline=time.monotonic()+seconds
    while True:
        for path in (out/'domain-observer').glob('*/gdb.stdout'):
            events=[]
            for line in path.read_text().splitlines():
                if line.startswith('XSIM_REGISTRATION_EVENT '):
                    events.append(json.loads(line.split(' ',1)[1]))
            ownership=next((e for e in events if e['kind']=='ownership'),None)
            if ownership is None: continue
            auth=json.loads((path.parent/'authentication.json').read_text())
            live=owner.identity(auth['pid'])
            checks=dict(lifetime=live['birth']==auth['birth'],
                image=auth['main_sha256']=='8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3',
                registered=ownership['result']==0,
                imported=ownership['import_error']==0 and ownership['import_record']==ownership['record'],
                owner=bool(ownership['record']) and ownership['owner']==ownership['record'],
                bucket=bool(ownership['service']) and ownership['bucket']==ownership['service'],
                domain=bool(ownership['domain']),fresh=0<=time.time()-ownership['unix_time']<30)
            receipt=dict(checks=checks,ownership=ownership,authentication=auth,live=live,
                         demand_permitted=all(checks.values()),lookup_repeated=False,
                         birth_required_before_demand=False)
            (out/'installation-before-lookup.json').write_text(json.dumps(receipt,indent=2))
            if not all(checks.values()):raise RuntimeError('fresh installation ownership authentication failed')
            return receipt
        if time.monotonic()>=deadline:break
        time.sleep(.05)
    (out/'installation-before-lookup.json').write_text(json.dumps(dict(
        demand_permitted=False,import_return_observed=False,lookup_repeated=False)))
    raise RuntimeError('repeat lookup withheld: fresh completed import and ownership absent')


def container_original(output):
    from tools import run_display_ls_client as client
    out=Path(output)
    original=client.FiniteController
    client.FiniteController=registrar_controller(original,out)
    try:client.run(out,post_helper_seconds=300,startup=True,manager=True)
    finally:client.FiniteController=original

if __name__=='__main__':
    if '--container-original' in __import__('sys').argv:
        container_original(__import__('sys').argv[-1]);raise SystemExit(0)
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);p.add_argument('--previous');p.add_argument('--verify-restoration',action='store_true');p.add_argument('--register-original',action='store_true')
    a=p.parse_args()
    if a.verify_restoration: verify_restoration(a.output)
    else:
        if not a.previous: p.error('--previous is required for acquisition')
        run(a.output,a.previous,a.register_original)
