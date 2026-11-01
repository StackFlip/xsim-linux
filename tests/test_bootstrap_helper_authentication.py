"""Mandatory offline qualification for corrected helper auth and launch reads."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
import importlib.util
import unittest
import struct
from unittest.mock import patch
import sys

RETAINED = Path(os.environ.get('XSIM_HELPER_AUTH_EVIDENCE_ROOT', str(Path(__file__).resolve().parents[1] / '.cache/evidence/bootstrap-lsd-post-getattrlist-20261026-r54'))).resolve()
W = Path(os.environ.get('XSIM_R54_CORRECTION_SOURCE', str(RETAINED / 'attempt-2-codex-correction'))).resolve()
sys.path.insert(0, str(W))
import helper_auth
import launch_observer
import controller
BASE = Path(os.environ.get('XSIM_CONTAINER_REPLY_FIXTURE_ROOT', '/mnt/DATA/xsim-linux-cache/r54-helper-auth-fixtures'))

# Synthetic diagnostics are explicitly opt-in and retain frozen controller bytes.
if os.environ.get('XSIM_FIXTURE_ARMING_DIAGNOSTICS'):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
    from diagnose_fixture_arming import install_from_environment
    install_from_environment()


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def nested_source_environment():
    # The hook export's evidence symlink can name a host-only checkout path.
    # DATA's canonical paths select the same retained bytes in the container.
    result = ['XSIM_HELPER_AUTH_EVIDENCE_ROOT='+str(RETAINED),
              'XSIM_R54_CORRECTION_SOURCE='+str(W)]
    if os.environ.get('XSIM_FIXTURE_ARMING_DIAGNOSTICS'):
        result.append('XSIM_FIXTURE_ARMING_DIAGNOSTICS='+os.environ['XSIM_FIXTURE_ARMING_DIAGNOSTICS'])
    return result


def start_ticks(pid):
    raw = Path('/proc', str(pid), 'stat').read_text()
    return raw[raw.rindex(')') + 2:].split()[19]


def retain_fixture_mount(directory, mountinfo):
    """Require the kernel's actual expendable mount, retaining backing options."""
    rows = [line for line in mountinfo.splitlines()
            if line.split()[4] == str(directory / 'view')]
    (directory / 'fixture-mount.json').write_text(json.dumps(dict(
        mountinfo=mountinfo, selected=rows, durability_asserted=False), indent=2)+'\n')
    if len(rows) != 1:
        raise AssertionError('synthetic overlay mount is ambiguous: '+repr(rows))
    fs = rows[0].split(' - ', 1)[1].split()
    if fs[0] != 'overlay' or not {'volatile', 'fsync=volatile'}.intersection(fs[2].split(',')):
        raise AssertionError('kernel did not install the synthetic volatile overlay: '+rows[0])


def nested_baseline_worker(build, qualified=False):
    """A real namespace prerequisite, executed only in our bootstrap container."""
    AuthenticationFixture.root = Path(build)
    for name, leaf in [('loader', 'loader'), ('helper', 'helper'), ('launch', 'liblaunch_sim.so'), ('copied', 'copied-helper')]:
        setattr(AuthenticationFixture, name, Path(build) / leaf)
    AuthenticationFixture.symbols = json.loads((Path(build) / 'symbols.json').read_text())
    fixture = AuthenticationFixture()
    directory = fixture.root / 'nested-owner'
    directory.mkdir()
    for name in ('lower', 'prefix', 'work', 'view', 'proc'):
        (directory / name).mkdir()
    for name in ('init-image', 'service-image', 'session-image'):
        shutil.copyfile(fixture.helper, directory / 'lower' / name)
    ready, go = directory / 'ready', directory / 'go'
    command = [str(fixture.loader), '--owner-tree', str(directory), str(ready),
               str(go), str(fixture.helper), str(fixture.launch), 'full', str(fixture.copied)]
    started = time.time()
    child = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    from tools.observe_synthetic_fixture_progress import CleanupRetention
    import traceback
    retention = CleanupRetention(child, directory)
    before = None
    try:
        deadline = time.monotonic() + 5
        while not ready.exists() and child.poll() is None and time.monotonic() < deadline:
            time.sleep(.01)
        if not ready.exists():
            raise AssertionError('real nested fixture unavailable; no skip or same-namespace fallback')
        rows = {}
        for p in Path('/proc').iterdir():
            if not p.name.isdigit():
                continue
            try:
                args = [x.decode() for x in (p / 'cmdline').read_bytes().split(b'\0') if x]
                if len(args) > 1 and args[1] == str(ready):
                    rows[int(p.name)] = args
            except FileNotFoundError:
                pass
        fixture.assertEqual(len(rows), 1, rows)
        pid = next(iter(rows))
        def capture(pid):
            p = Path('/proc') / str(pid)
            raw = (p / 'stat').read_text()
            fields = raw[raw.rindex(')') + 2:].split()
            root = (p / 'root').stat()
            return dict(pid=pid, start=fields[19], ppid=int(fields[1]), raw_stat=raw,
                        status=(p / 'status').read_text(), argv=(p / 'cmdline').read_bytes().decode().split('\0'),
                        namespaces={n:os.readlink(p / 'ns' / n) for n in ('pid', 'mnt')},
                        namespace_inodes={n:(p / 'ns' / n).stat().st_ino for n in ('pid', 'mnt')},
                        root=dict(device=root.st_dev, inode=root.st_ino),
                        maps=(p / 'maps').read_text(), mountinfo=(p / 'mountinfo').read_text())
        chain = [capture(pid)]
        for _ in range(4):
            chain.append(capture(chain[-1]['ppid']))
        before = dict(observer=capture(os.getpid()), chain=chain)
        retention.identities = [dict(pid=p['pid'], start=p['start'], ppid=p['ppid']) for p in chain]
        (directory / 'before.json').write_text(json.dumps(before, indent=2) + '\n')
        retain_fixture_mount(directory, chain[-1]['mountinfo'])
        fixture.assertEqual(chain[-1]['pid'], child.pid)
        fixture.assertNotEqual(chain[0]['namespaces']['pid'], before['observer']['namespaces']['pid'])
        fixture.assertNotEqual(chain[0]['namespaces']['mnt'], before['observer']['namespaces']['mnt'])
        fixture.assertEqual(chain[-1]['namespaces']['pid'], before['observer']['namespaces']['pid'])
        # No namespace mock. This invokes the exact retained callable and must
        # fail at equality before any debugger subprocess can be selected.
        with fixture.assertRaisesRegex(ValueError, 'target and observer pid namespaces differ'):
            fixture.auth(type('Target', (), {'pid':pid})(), directory)
        (directory / 'baseline-refusal.json').write_text(json.dumps(dict(
            refusal='target and observer pid namespaces differ', debugger_launched=False,
            helper_auth_file=helper_auth.__file__, helper_auth_sha256=sha(helper_auth.__file__),
            controller_file=controller.__file__, controller_sha256=sha(controller.__file__)), indent=2) + '\n')
        (directory / 'after.json').write_text(json.dumps(dict(observer=capture(os.getpid()),
            chain=[capture(p['pid']) for p in chain]), indent=2) + '\n')
        if qualified:
            nested_contract_cases(fixture, directory, chain, capture)
    except BaseException:
        retention.phase('body-error', traceback=traceback.format_exc())
        raise
    else:
        retention.phase('body-success')
    finally:
        if before is not None:
            (directory / 'final-process-context.json').write_text(json.dumps(dict(
                observer=capture(os.getpid()), chain=[capture(p['pid']) for p in before['chain']]), indent=2) + '\n')
        retention.phase('before-stop')
        retention.start()
        (directory / 'stop').touch()
        retention.phase('stop-written')
        out = err = ''
        try:
            retention.phase('communicate-enter', timeout_seconds=7)
            out, err = child.communicate(timeout=7)
        except subprocess.TimeoutExpired as error:
            out = (error.stdout or b'').decode(errors='replace') if isinstance(error.stdout, bytes) else (error.stdout or '')
            err = (error.stderr or b'').decode(errors='replace') if isinstance(error.stderr, bytes) else (error.stderr or '')
            retention.finish('communicate-timeout', stdout=repr(error.stdout), stderr=repr(error.stderr))
            raise
        else:
            retention.finish('communicate-return')
            fixture.assertEqual(child.returncode, 0, err)
        finally:
            (directory / 'server.stdout').write_text(out)
            (directory / 'server.stderr').write_text(err)
            (directory / 'invocation.json').write_text(json.dumps(dict(command=command,
                exit_code=child.returncode, elapsed_seconds=time.time()-started,
                fixture_source_sha256=sha(Path(__file__).with_name('bootstrap_helper_authentication_fixture.c'))), indent=2) + '\n')
        print('NESTED_FIXTURE_EVIDENCE ' + str(directory), flush=True)


@unittest.skipUnless(os.environ.get('XSIM_OBSERVER_TEST_CONTAINER') == 'xsim-bootstrap',
                         'container qualification requires explicit XSIM_OBSERVER_TEST_CONTAINER')
class NestedNamespacePrerequisiteTests(unittest.TestCase):
    def run_nested(self, qualified=False):
        AuthenticationFixture.setUpClass()
        directory = Path(tempfile.mkdtemp(dir=BASE, prefix='nested-command-'))
        command = ['docker', 'exec', '--user', 'root', '--workdir', '/workspace',
                   'xsim-bootstrap', 'env', 'PYTHONDONTWRITEBYTECODE=1',
                   'PYTHONPATH=/workspace:/workspace/tests',
                   'XSIM_CONTAINER_REPLY_FIXTURE_ROOT=' + str(directory),
                   '/usr/bin/python3', '-B', '-c',
                   'from test_bootstrap_helper_authentication import nested_baseline_worker; import sys; nested_baseline_worker(sys.argv[1],sys.argv[2]=="1")',
                   str(AuthenticationFixture.root), '1' if qualified else '0']
        command[command.index('env')+1:command.index('env')+1] = nested_source_environment()
        if os.environ.get('XSIM_BASELINE_REPLAY_SOURCE'):
            source = str(Path(os.environ['XSIM_BASELINE_REPLAY_SOURCE']).resolve())
            command[command.index('/workspace')] = source
            command[command.index('PYTHONPATH=/workspace:/workspace/tests')] = 'PYTHONPATH='+source+':'+source+'/tests'
        started = time.time()
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=25)
        except subprocess.TimeoutExpired as error:
            (directory / 'command-timeout.json').write_text(json.dumps(dict(command=command,
                elapsed_seconds=time.time()-started, timeout_seconds=25,
                stdout=repr(error.stdout), stderr=repr(error.stderr)), indent=2)+'\n')
            raise
        (directory / 'command.stdout').write_text(result.stdout)
        (directory / 'command.stderr').write_text(result.stderr)
        (directory / 'command.json').write_text(json.dumps(dict(command=command,
            exit_code=result.returncode, elapsed_seconds=time.time()-started), indent=2) + '\n')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_real_nested_owner_reproduces_baseline_equality_refusal(self):
        self.run_nested()

    def test_nested_contract_requires_ambiguous_mount_refusal(self):
        self.run_nested(qualified=True)


PRELOOKUP = RETAINED / 'owned-nested-prelookup-corrections-20261027-r1'


def prelookup_nested_worker(build, output, case):
    """Real outer-observer/nested-owner fixture, including the production callable."""
    import copy
    import plistlib
    import types
    w=PRELOOKUP.resolve();d=Path(output);d.mkdir()
    # This worker's test module imported the retained baseline deliberately.
    # Remove only that test setup before exercising the exact child loader.
    for name in ('helper_auth','controller','launch_observer','mapped_image','tools.observe_parent_unload','tools.observe_lsd_registration'):
        sys.modules.pop(name,None)
    spec=importlib.util.spec_from_file_location('prelookup_entrypoint',w/'execution-capsule/entrypoint.py')
    entry=importlib.util.module_from_spec(spec);spec.loader.exec_module(entry)
    bindings=json.loads((w/'execution-capsule/binding.json').read_text())['source_bindings']
    modules=entry.bind_sources(bindings);caller=modules['controller'];auth=modules['helper_auth']
    (d/'child-module-binding.json').write_text(json.dumps(entry.module_proof(modules),indent=2)+'\n')
    gate=caller.new_gate(d)
    root=d/'tree';root.mkdir()
    for name in ('lower','prefix','work','view','proc'):(root/name).mkdir()
    build=Path(build);loader=build/'loader';helper=build/'helper';library=build/'liblaunch_sim.so'
    for role in ('init','service','session'):shutil.copyfile(helper,root/'lower'/(role+'-image'))
    ready=root/'ready';go=root/'legacy-go'
    mode='bounded' if case=='bound' else 'macho' if case=='macho-layout' else 'full'
    if case=='macho-layout':
        image=bytearray(0xa000)
        struct.pack_into('>II',image,0,0xcafebabe,1)
        struct.pack_into('>IIIII',image,8,0x01000007,3,0x8000,0x2000,12)
        struct.pack_into('<8I',image,0x8000,0xfeedfacf,0x01000007,3,6,1,72,0,0)
        struct.pack_into('<II16sQQQQIIII',image,0x8020,0x19,72,b'__TEXT',0,0x2000,0,0x2000,5,5,0,0)
        library=root/'liblaunch_sim.macho';library.write_bytes(image)
        image=bytearray(4096)
        struct.pack_into('<8I',image,0,0xfeedfacf,0x01000007,3,2,1,72,0,0)
        struct.pack_into('<II16sQQQQIIII',image,32,0x19,72,b'__TEXT',0x100000000,4096,0,4096,5,5,0,0)
        helper=root/'thin-helper.macho';helper.write_bytes(image)
    argv=[str(loader),str(ready),str(go),str(helper),str(library),mode,str(build/'copied-helper')]
    command=[str(loader),'--owner-tree',str(root),*argv[1:]]
    env=dict(os.environ,XSIM_BOOTSTRAP_PRELOOKUP_DIR=gate['target_path'],XSIM_BOOTSTRAP_PRELOOKUP_NONCE=gate['nonce'])
    start=time.time();server=subprocess.Popen(command,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    chain=None;request=None;result=None
    def capture(pid):
        p=Path('/proc')/str(pid);raw=(p/'stat').read_text();f=raw[raw.rindex(')')+2:].split();st=(p/'root').stat()
        return dict(pid=pid,start=f[19],ppid=int(f[1]),raw_stat=raw,status=(p/'status').read_text(),
                    argv=[a.decode() for a in (p/'cmdline').read_bytes().split(b'\0') if a],
                    namespaces={n:os.readlink(p/'ns'/n) for n in ('pid','mnt')},
                    namespace_inodes={n:(p/'ns'/n).stat().st_ino for n in ('pid','mnt')},
                    root=dict(device=st.st_dev,inode=st.st_ino),maps=(p/'maps').read_text(),mountinfo=(p/'mountinfo').read_text())
    try:
        end=time.monotonic()+6
        while not (Path(gate['path'])/'ready').exists() and server.poll() is None and time.monotonic()<end:time.sleep(.01)
        if not (Path(gate['path'])/'ready').exists():raise AssertionError('real nested prelookup gate unavailable; no fallback')
        matches=[]
        for p in Path('/proc').iterdir():
            if not p.name.isdigit():continue
            try:
                if (p/'cmdline').read_bytes().split(b'\0')[:-1]==[a.encode() for a in argv]:matches.append(int(p.name))
            except FileNotFoundError:pass
        if len(matches)!=1:raise AssertionError('exact target request ambiguous: '+repr(matches))
        pid=matches[0];chain=[capture(pid)]
        for _ in range(4):chain.append(capture(chain[-1]['ppid']))
        if chain[-1]['pid']!=server.pid:raise AssertionError('wrong actual owner tree')
        retain_fixture_mount(root, chain[-1]['mountinfo'])
        observer=capture(os.getpid());roles={}
        for name,row in zip(('target','session','service','init','server'),chain):
            roles[name]=dict(pid=row['pid'],start=row['start'],ppid=row['ppid'],argv=row['argv'],exe_sha256=sha('/proc/%d/exe'%row['pid']))
            if name in ('init','service','session'):roles[name].update(image=str(root/'view'/(name+'-image')),image_sha256=sha(build/'helper'))
        definition=root/'lower/service.plist';definition.write_bytes(plistlib.dumps(dict(Label='synthetic.shellspawn',ProgramArguments=roles['service']['argv'])))
        startup=root/'startup.json';startup.write_text(json.dumps(dict(owner='xsim-bootstrap',provider_snapshot_sha256='synthetic-only',
            prefix=str(root/'prefix'),server=roles['server'],root=chain[-1]['root'],namespaces=chain[-1]['namespaces']),indent=2))
        (root/'prefix/.init.pid').write_text(str(server.pid)+'\n')
        context=dict(schema='nested-helper-owner-v1',owner='xsim-bootstrap',startup=str(startup),startup_sha256=sha(startup),provider_snapshot_sha256='synthetic-only',
            observer=dict(pid=observer['pid'],start=observer['start'],namespaces=observer['namespaces']),roles=roles,root=chain[-1]['root'],prefix=str(root/'prefix'),
            overlay=dict(mountpoint=str(root/'view'),lowerdir=str(root/'lower'),upperdir=str(root/'prefix'),workdir=str(root/'work')),
            service=dict(path=str(root/'view/service.plist'),sha256=sha(definition),label='synthetic.shellspawn'),
            debugger=dict(path=caller.DEBUGGER_EXEC,sha256=caller.DEBUGGER_EXEC_SHA,wrapper=caller.DEBUGGER,wrapper_sha256=caller.DEBUGGER_SHA))
        path=d/'owner.json';path.write_text(json.dumps(context,indent=2))
        symbols=json.loads((build/'symbols.json').read_text())
        config=json.loads((w/'launch-trigger-config.json').read_text());stages=copy.deepcopy(config['stages'])
        for role,symbol in [('spawn_entry','exercise'),('bootstrap_lookup_return','fixture_lookup'),('fileport_stdout_return','fixture_stdout'),
                            ('fileport_stderr_return','fixture_stderr'),('mmap_return','fixture_mmap'),('mmap_error_return','fixture_mmap_error'),('bridge_spawn_return','fixture_bridge')]:
            stages[role]['vm']=symbols[symbol]
        stages['spawn_entry']['capture']={k:v for k,v in stages['spawn_entry']['capture'].items() if k not in ('label','executable','directory')}
        stages['spawn_entry']['capture']['synthetic_mode']='rdi'
        if case=='fault':stages['outer_spawn_return']['finish']=False
        if case=='bound':stages['spawn_entry']['vm']=symbols['boundary']
        return_vms=[0xdc5,0xe0b,0xf16,0xf2b,0xfbe,0x108b,0x110c] if case=='macho-layout' else [symbols[n] for n in ('exercise','fixture_lookup','fixture_stdout','fixture_stderr','fixture_mmap','fixture_mmap_error','fixture_bridge')]
        request=dict(p=dict(pid=pid,start=chain[0]['start']),argv=argv,window_deadline_monotonic=time.monotonic()+970,owner_context=dict(path=str(path),sha256=sha(path)),
            authentication=dict(helper_file=str(helper),loader_file=str(loader),loader_sha=sha(loader),launch_file=str(library),launch_sha=sha(library),
                argv0=str(loader),argv1=str(ready),return_vms=return_vms),
            gate=gate,config=str(w/'launch-trigger-config.json'),config_sha256=sha(w/'launch-trigger-config.json'),output=str(d/'observer'),
            source_root='/workspace',source_bindings=bindings,synthetic_only=True,synthetic_stages=stages)
        (d/'before.json').write_text(json.dumps(dict(observer=observer,chain=chain),indent=2))
        (d/'request.json').write_text(json.dumps(request,indent=2))
        proof=caller.authenticate_request(request)
        if proof['namespace_links']['pid']==observer['namespaces']['pid']:raise AssertionError('positive fixture is not nested')
        if not proof['liblaunch_sim']['slide']:raise AssertionError('missing relocation')
        (d/'pre-attach-proof.json').write_text(json.dumps(proof,indent=2))
        if case=='macho-layout':
            if proof['liblaunch_sim']['layout']['slice_offset']!=0x8000 or proof['helper_layout']['mapping_vm']!=0x100000000:raise AssertionError('Mach-O slice/VM translation lost')
            if len(proof['liblaunch_sim']['return_sites'])!=7:raise AssertionError('entry and six return sites not authenticated')
            caller.publish(request,'go',caller.message(request,'go'))
            end=time.monotonic()+3
            while not (root/'wait-status').exists() and time.monotonic()<end:time.sleep(.01)
            if int((root/'wait-status').read_text())!=0:raise AssertionError('synthetic metadata target exit differs')
            (d/'mach-o-scope.json').write_text(json.dumps(dict(metadata_only=True,original_images_executed=[],debugger_attached=False,
                scope='real nested Linux mapping of synthetic universal Mach-O metadata, not Mach-O execution through Darling'),indent=2))
        elif case=='refusals':
            refusals=[]
            for name,mutation,reason in [
                ('missing-owner',lambda r:r.update(owner_context={}), 'missing owner context'),
                ('stale-birth',lambda r:r['p'].update(start='1'),'target lifetime differs'),
                ('wrong-request',lambda r:r['argv'].append('foreign'),'exact selected request argv differs'),
                ('wrong-ready',lambda r:r['gate'].update(nonce='0'*64),'gate nonce/request/lifetime'),
                ('wrong-view',lambda r:r['gate'].update(target_path='/missing'),'gate target/observer path differs'),
                ('late-original-window',lambda r:r.update(window_deadline_monotonic=time.monotonic()+1),'insufficient original window remaining'),
                ('malformed-original-window',lambda r:r.update(window_deadline_monotonic=True),'original window deadline missing or malformed'),
            ]:
                bad=copy.deepcopy(request);mutation(bad);bad['output']=str(d/('refusal-'+name))
                with patch.object(subprocess,'Popen',side_effect=AssertionError('debugger launched before refusal')):
                    try:caller.prepare_observer(bad)
                    except (ValueError,OSError) as e:
                        if reason not in str(e):raise AssertionError((name,str(e),reason))
                        refusals.append(dict(name=name,error=str(e),debugger_launched=False))
                    else:raise AssertionError(name+' did not refuse')
            (d/'refusals.json').write_text(json.dumps(refusals,indent=2))
            for name,mutation,reason in [
                ('wrong-startup',lambda c:c.update(startup_sha256='0'*64),'stale server startup'),
                ('wrong-server',lambda c:c['roles']['server'].update(pid=os.getpid()),'wrong server/startup'),
                ('missing-parent',lambda c:c['roles'].pop('session'),'missing or ambiguous owner parent'),
                ('wrong-root',lambda c:c['root'].update(inode=0),'foreign target root'),
                ('wrong-overlay',lambda c:c['overlay'].update(workdir='/foreign'),'foreign prefix overlay backing'),
                ('wrong-service',lambda c:c['service'].update(sha256='0'*64),'service definition hash changed'),
                ('inner-pid',lambda c:c['roles']['target'].update(pid=int((Path(gate['path'])/'ready').read_text().split()[2])),'target lifetime differs'),
            ]:
                bad_context=copy.deepcopy(context);mutation(bad_context);cp=d/(name+'-context.json');cp.write_text(json.dumps(bad_context))
                bad=copy.deepcopy(request);bad['owner_context']=dict(path=str(cp),sha256=sha(cp));bad['output']=str(d/('refusal-'+name))
                with patch.object(subprocess,'Popen',side_effect=AssertionError('debugger launched before refusal')):
                    try:caller.prepare_observer(bad)
                    except (ValueError,OSError) as e:
                        if reason not in str(e):raise AssertionError((name,str(e),reason))
                        refusals.append(dict(name=name,error=str(e),debugger_launched=False))
                    else:raise AssertionError(name+' did not refuse')
            # Real foreign tracer, not manufactured /proc status.
            import ctypes
            libc=ctypes.CDLL(None,use_errno=True)
            if libc.ptrace(16,pid,None,None):raise OSError(ctypes.get_errno(),'synthetic PTRACE_ATTACH')
            os.waitpid(pid,os.WUNTRACED)
            try:
                with patch.object(subprocess,'Popen',side_effect=AssertionError('debugger launched with foreign tracer')):
                    try:caller.authenticate_request(request)
                    except ValueError as e:
                        if 'foreign task tracer' not in str(e):raise
                        refusals.append(dict(name='actual-foreign-tracer',error=str(e),debugger_launched=False))
                    else:raise AssertionError('foreign tracer admitted')
            finally:
                if libc.ptrace(17,pid,None,None):raise OSError(ctypes.get_errno(),'synthetic PTRACE_DETACH')
            (d/'refusals.json').write_text(json.dumps(refusals,indent=2))
            os.kill(pid,signal.SIGSTOP)
            end=time.monotonic()+1
            while auth.process_identity(pid,chain[0]['start'])['state']!='T':
                if time.monotonic()>=end:raise AssertionError('synthetic helper did not stop for ownership test')
                time.sleep(.001)
            os.chown(gate['path'],123,0)
            try:
                with patch.object(subprocess,'Popen',side_effect=AssertionError('debugger launched after gate ownership change')):
                    try:caller.authenticate_request(request)
                    except ValueError as e:
                        if 'gate directory identity/ownership changed' not in str(e):raise
                        refusals.append(dict(name='actual-gate-ownership-change',error=str(e),debugger_launched=False))
                    else:raise AssertionError('changed gate owner admitted')
            finally:os.chown(gate['path'],0,0);os.kill(pid,signal.SIGCONT)
            (d/'refusals.json').write_text(json.dumps(refusals,indent=2))
            caller.publish(request,'abort',caller.message(request,'abort'))
        elif case=='foreign':
            foreign=d/'foreign-tree';foreign.mkdir()
            for name in ('lower','prefix','work','view','proc'):(foreign/name).mkdir()
            for role in ('init','service','session'):shutil.copyfile(helper,foreign/'lower'/(role+'-image'))
            foreign_gate=caller.new_gate(foreign)
            foreign_env=dict(env,XSIM_BOOTSTRAP_PRELOOKUP_DIR=foreign_gate['path'],XSIM_BOOTSTRAP_PRELOOKUP_NONCE=foreign_gate['nonce'])
            foreign_command=[str(loader),'--owner-tree',str(foreign),*argv[1:]]
            other=subprocess.Popen(foreign_command,env=foreign_env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                end=time.monotonic()+4
                while not Path(foreign_gate['path'],'ready').exists() and time.monotonic()<end:time.sleep(.01)
                if not Path(foreign_gate['path'],'ready').exists():raise AssertionError('real unrelated nested tree unavailable')
                matches=[]
                for p in Path('/proc').iterdir():
                    if not p.name.isdigit() or int(p.name)==pid:continue
                    try:
                        if (p/'cmdline').read_bytes().split(b'\0')[:-1]==[a.encode() for a in argv]:matches.append(int(p.name))
                    except FileNotFoundError:pass
                if len(matches)!=1:raise AssertionError(matches)
                foreign_pid=matches[0];foreign_row=capture(foreign_pid)
                if foreign_row['namespaces']['pid']==chain[0]['namespaces']['pid']:raise AssertionError('unrelated namespace is shared')
                (d/'foreign-before.json').write_text(json.dumps(dict(target=foreign_row,server=capture(other.pid),command=foreign_command,prefix=str(foreign/'prefix')),indent=2))
                with patch.object(subprocess,'Popen',side_effect=AssertionError('debugger launched for foreign/duplicate tree')):
                    for label,bad,reason in [('duplicate',request,'missing or duplicate exact helper request'),
                        ('foreign-target',dict(request,p=dict(pid=foreign_pid,start=foreign_row['start'])),'target lifetime differs')]:
                        try:caller.authenticate_request(bad)
                        except ValueError as e:
                            if reason not in str(e):raise
                            (d/(label+'-refusal.json')).write_text(json.dumps(dict(reason=str(e),debugger_launched=False),indent=2))
                        else:raise AssertionError(label+' admitted')
            finally:
                (foreign/'stop').touch();fo,fe=other.communicate(timeout=7)
                (d/'foreign.stdout').write_text(fo);(d/'foreign.stderr').write_text(fe)
            caller.publish(request,'abort',caller.message(request,'abort'))
        elif case in ('death','exec','argv','owner-change','window-change'):
            def gap():
                if case=='owner-change':path.write_text(path.read_text()+' ')
                elif case=='window-change':request['window_deadline_monotonic']=time.monotonic()+1
                else:
                    os.kill(pid,{'death':signal.SIGTERM,'exec':signal.SIGUSR2,'argv':signal.SIGUSR1}[case]);time.sleep(.08)
            with patch.object(subprocess,'Popen',side_effect=AssertionError('debugger launched after stale authentication')):
                try:caller.launch_observer(request,before_launch=gap)
                except (ValueError,OSError) as e:
                    if case=='window-change' and 'insufficient original window remaining' not in str(e):raise
                    (d/'gap-refusal.json').write_text(json.dumps(dict(reason=str(e),debugger_launched=False),indent=2))
                else:raise AssertionError('authentication-to-launch change was accepted')
        elif case in ('source-failure','arm-failure','attach-death','debugger-death','controller-crash','pre-go-owner-change'):
            if case=='source-failure':request['source_bindings']=copy.deepcopy(bindings);request['source_bindings']['helper_auth']['sha256']='0'*64
            if case=='arm-failure':request['synthetic_stages']['spawn_entry']['vm']=0x1000000000;request['expect_prearm_refusal']=True
            real_popen=subprocess.Popen;real_verify=caller.verify_arm
            if case=='attach-death':
                def dead_attach(*args,**kwargs):os.kill(pid,signal.SIGKILL);time.sleep(.03);return real_popen(*args,**kwargs)
                caller.subprocess.Popen=dead_attach
            elif case=='debugger-death':
                def dead_debugger(*args):
                    real_verify(*args);os.kill(args[1]['debugger']['pid'],signal.SIGKILL);raise ValueError('synthetic debugger death before go')
                caller.verify_arm=dead_debugger
            elif case=='pre-go-owner-change':
                def changed_owner(*args):path.write_text(path.read_text()+' ');return real_verify(*args)
                caller.verify_arm=changed_owner
            elif case=='controller-crash':
                import ctypes
                if ctypes.CDLL(None,use_errno=True).prctl(36,1,0,0,0):raise OSError('synthetic subreaper unavailable')
                def crash(*args):
                    real_verify(*args)
                    (d/'crash-debugger.json').write_text(json.dumps(args[1]['debugger'],indent=2))
                    os._exit(99)
                child_controller=os.fork()
                if not child_controller:
                    caller.verify_arm=crash;caller.launch_observer(request);os._exit(98)
                waited,status=os.waitpid(child_controller,0)
                if waited!=child_controller or not os.WIFEXITED(status) or os.WEXITSTATUS(status)!=99:raise AssertionError('controller crash control failed')
                (d/'controller-wait.json').write_text(json.dumps(dict(pid=waited,raw_status=status),indent=2))
            try:
                if case!='controller-crash':
                    try:record=caller.launch_observer(request)
                    except ValueError as error:(d/'expected-observer-refusal.json').write_text(json.dumps(dict(reason=str(error)),indent=2))
                    else:
                        if case!='arm-failure' or not record['error'] or record['validations'] or record['hardware_sites_before_final_detach']!=0:raise AssertionError('expected observer failure missing')
                        (d/'expected-arm-refusal.json').write_text(json.dumps(record,indent=2))
            finally:caller.subprocess.Popen=real_popen;caller.verify_arm=real_verify
            if Path(gate['path'],'go').exists():raise AssertionError('failure released the gate')
            end=time.monotonic()+(33 if case=='controller-crash' else 4)
            while not (root/'wait-status').exists() and time.monotonic()<end:time.sleep(.01)
            if not (root/'wait-status').exists():raise AssertionError('failed helper has no actual terminal wait')
            status=int((root/'wait-status').read_text())
            if case=='attach-death':
                if not os.WIFSIGNALED(status) or os.WTERMSIG(status)!=signal.SIGKILL:raise AssertionError(status)
            elif not os.WIFEXITED(status) or os.WEXITSTATUS(status)!=78:raise AssertionError(status)
            if case=='controller-crash':
                debugger=json.loads((d/'crash-debugger.json').read_text());orphan=debugger['ppid'];end=time.monotonic()+5
                while True:
                    wp,ws=os.waitpid(orphan,os.WNOHANG)
                    if wp:break
                    if time.monotonic()>=end:raise AssertionError('orphan debugger timeout not reaped')
                    time.sleep(.01)
                (d/'orphan-wrapper-wait.json').write_text(json.dumps(dict(pid=wp,raw_status=ws,scope='actual synthetic subreaper wait of owned debugger timeout'),indent=2))
            (d/'failure-target-wait.json').write_text(json.dumps(dict(raw_status=status,parent=roles['session'],scope='actual synthetic target parent terminal wait'),indent=2))
        else:
            after_attach=None
            if case=='postattach-owner-change':
                request.update(synthetic_prearm_barrier=True,expect_prearm_refusal=True)
                def after_attach():path.write_text(path.read_text()+' ')
            if case=='entrypoint-path':
                m=json.loads((w/'execution-capsule/binding.json').read_text())
                rp=d/'entrypoint-request.json';rp.write_text(json.dumps(request,indent=2))
                command=['env','-i',*[k+'='+v for k,v in m['environment'].items()],m['python'],'-B',str(w/'execution-capsule/entrypoint.py'),
                    '--mode','synthetic','--manifest',str(w/'execution-capsule/binding.json'),'--manifest-sha256',sha(w/'execution-capsule/binding.json')]
                for key in ('owner','controller','qualification','observer','config','rollback'):command+=['--'+key,m[key]]
                command+=['--request',str(rp)]
                started=time.time();r=subprocess.run(command,cwd='/workspace',capture_output=True,text=True,timeout=40)
                (d/'entrypoint.stdout').write_text(r.stdout);(d/'entrypoint.stderr').write_text(r.stderr)
                (d/'entrypoint.json').write_text(json.dumps(dict(command=command,exit_code=r.returncode,elapsed_seconds=time.time()-started),indent=2))
                if r.returncode:raise AssertionError(r.stdout+r.stderr)
                bound=json.loads(r.stdout)
                if not bound['callable_binding'] or not bound['renderer_binding']:raise AssertionError('full entrypoint callable binding differs')
                result=bound['synthetic']
            else:result=caller.launch_observer(request,total_bound=2 if case=='bound' else 25,after_attach=after_attach)
            (d/'observer-result.json').write_text(json.dumps(result,indent=2))
            if case=='postattach-owner-change':
                if 'owner context changed' not in result['error'] or result['validations'] or result['hardware_sites_before_final_detach']!=0:raise AssertionError('failed prearm guard armed hardware')
                if Path(gate['path'],'go').exists():raise AssertionError('released failed guard')
            elif result['error'] is not None:raise AssertionError(result['error'])
            if case!='postattach-owner-change' and result['pid']!=pid:raise AssertionError('inner PID was followed')
            if case=='bound':
                if result['outcome']!='bounded':raise AssertionError(result['outcome'])
                for task in Path('/proc/%d/task'%pid).iterdir():
                    if auth._fields((task/'status').read_text())['TracerPid']!=['0']:raise AssertionError('bounded fixture still traced before continuation')
                go.touch()
            elif case!='postattach-owner-change':
                kinds=[e['kind'] for e in result['events']]
                expected=['spawn_entry','bootstrap_lookup_return','fileport_stdout_return','fileport_stderr_return','mmap_return','bridge_spawn_return','outer_spawn_return']
                if case=='fault':expected+=['fault_delivery']
                if kinds!=expected:raise AssertionError((kinds,expected))
                if len(result['traps'])!=1:raise AssertionError('ordinary int3 lost or duplicated')
                if case=='fault' and (result['hardware_site_counts'][-1]!=0 or result['events'][-1]['signal']!='SIGSEGV'):raise AssertionError('fault transition')
                if max(result['hardware_site_counts'])>4:raise AssertionError('hardware bound')
            end=time.monotonic()+3
            while not (root/'wait-status').exists() and time.monotonic()<end:time.sleep(.01)
            if not (root/'wait-status').exists():raise AssertionError('no actual parent terminal wait')
            status=int((root/'wait-status').read_text())
            if case=='postattach-owner-change':
                if not os.WIFEXITED(status) or os.WEXITSTATUS(status)!=78:raise AssertionError('unreleased helper did not abort')
            elif not os.WIFSIGNALED(status) or os.WTERMSIG(status)!=signal.SIGSEGV:raise AssertionError('synthetic terminal signal differs')
            (d/'actual-target-wait.json').write_text(json.dumps(dict(raw_status=status,parent=roles['session'],scope='synthetic target actual parent wait only'),indent=2))
        # No remaining target tracer; the target may already have been reaped.
        try:
            for task in Path('/proc/%d/task'%pid).iterdir():
                if auth._fields((task/'status').read_text())['TracerPid']!=['0']:raise AssertionError('remaining tracer')
        except FileNotFoundError:pass
    finally:
        # Retention only: preserve the original exception and seven-second bound.
        from tools.observe_synthetic_fixture_progress import sample
        import traceback
        active_exception = traceback.format_exc()
        def retain_cleanup(stage, error=None):
            pipes = {}
            for label, stream in [('stdout', server.stdout), ('stderr', server.stderr)]:
                try: pipes[label] = os.readlink('/proc/self/fd/%d' % stream.fileno())
                except (OSError, ValueError) as exc: pipes[label] = repr(exc)
            gate_files = {}
            for path in Path(gate['path']).glob('*'):
                try: gate_files[path.name] = path.read_bytes().hex()
                except OSError as exc: gate_files[path.name] = repr(exc)
            (d/('cleanup-'+stage+'.json')).write_text(json.dumps(dict(
                monotonic_ns=time.monotonic_ns(), case=case, server_pid=server.pid,
                server_poll=server.poll(), pipes=pipes, gate=gate, gate_files=gate_files,
                request_deadline=None if request is None else request.get('window_deadline_monotonic'),
                active_exception=active_exception, exception=repr(error),
                partial_stdout=repr(getattr(error,'stdout',None)),
                partial_stderr=repr(getattr(error,'stderr',None)),
                processes=sample(server.pid,str(d))),indent=2)+'\n')
        retain_cleanup('before-stop')
        (root/'stop').touch()
        try: out,err=server.communicate(timeout=7)
        except subprocess.TimeoutExpired as error:
            retain_cleanup('timeout', error)
            raise
        retain_cleanup('joined')
        (d/'server.stdout').write_text(out);(d/'server.stderr').write_text(err)
        (d/'invocation.json').write_text(json.dumps(dict(command=command,exit_code=server.returncode,elapsed_seconds=time.time()-start,
            case=case,original_images_executed=[],synthetic_only=True),indent=2))
        if chain:
            remaining=[]
            for row in chain:
                try:
                    current=auth.process_identity(row['pid'],row['start'])
                    if current['state'] not in ('Z','X'):remaining.append(current)
                except (OSError,ValueError):pass
            (d/'descendant-absence.json').write_text(json.dumps(dict(remaining_live=remaining),indent=2))
            if remaining:raise AssertionError('synthetic descendants remain: '+repr(remaining))
    print('PRELOOKUP_NESTED_EVIDENCE '+str(d),flush=True)


@unittest.skipUnless(os.environ.get('XSIM_OBSERVER_TEST_CONTAINER') == 'xsim-bootstrap',
                         'container qualification requires explicit XSIM_OBSERVER_TEST_CONTAINER')
class OwnedNestedPrelookupTests(unittest.TestCase):
    def run_case(self,case):
        AuthenticationFixture.setUpClass()
        output=Path(tempfile.mkdtemp(dir=BASE,prefix='owned-nested-command-'))
        command=['docker','exec','--user','root','--workdir','/workspace','xsim-bootstrap','env','PYTHONDONTWRITEBYTECODE=1',
            'PYTHONPATH=/workspace:/workspace/tests','/usr/bin/python3','-B','-c',
            'from test_bootstrap_helper_authentication import prelookup_nested_worker;import sys;prelookup_nested_worker(*sys.argv[1:])',
            str(AuthenticationFixture.root),str(output/'capture'),case]
        command[command.index('env')+1:command.index('env')+1] = nested_source_environment()
        if os.environ.get('XSIM_BASELINE_REPLAY_SOURCE'):
            source = str(Path(os.environ['XSIM_BASELINE_REPLAY_SOURCE']).resolve())
            command[command.index('/workspace')] = source
            command[command.index('PYTHONPATH=/workspace:/workspace/tests')] = 'PYTHONPATH='+source+':'+source+'/tests'
        start=time.time();r=subprocess.run(command,capture_output=True,text=True,timeout=65)
        (output/'stdout').write_text(r.stdout);(output/'stderr').write_text(r.stderr)
        (output/'run.json').write_text(json.dumps(dict(command=command,exit_code=r.returncode,elapsed_seconds=time.time()-start),indent=2))
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)

    def test_real_nested_pinned_debugger_fault_path(self):self.run_case('fault')
    def test_real_nested_pinned_debugger_outer_return_detach(self):self.run_case('normal')
    def test_real_nested_request_refusals_before_debugger(self):self.run_case('refusals')
    def test_real_authentication_to_launch_lifetime_barriers(self):
        for case in ('death','exec','argv','owner-change','window-change'):
            with self.subTest(case=case):self.run_case(case)
    def test_real_nested_bound_and_interrupt_detach(self):self.run_case('bound')
    def test_real_unrelated_namespace_and_foreign_prefix_refuse(self):self.run_case('foreign')
    def test_failed_postattach_owner_guard_detaches_without_arming(self):self.run_case('postattach-owner-change')
    def test_actual_debugger_source_arm_and_lifetime_failures_never_release(self):
        for case in ('source-failure','arm-failure','attach-death','debugger-death','pre-go-owner-change'):
            with self.subTest(case=case):self.run_case(case)
    def test_controller_crash_after_arm_leaves_gate_to_expire(self):self.run_case('controller-crash')
    def test_real_nested_universal_macho_entry_and_six_sites(self):self.run_case('macho-layout')


def nested_contract_cases(fixture, directory, chain, capture):
    import plistlib
    n = RETAINED / 'helper-namespace-preparation-20261027-r1'
    n = n.resolve()
    correction = n.parent / 'mount-resolver-correction-20261027-r1'
    modules = {}
    for name in ('helper_auth', 'launch_observer', 'controller'):
        path = (correction if name == 'controller' else n) / (name + '.py')
        sys.modules.pop(name, None)
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        modules[name] = dict(path=str(path), sha256=sha(path))
    auth = sys.modules['helper_auth']
    caller = sys.modules['controller']
    renderer = sys.modules['launch_observer']
    fixture.assertIs(caller.authenticate_helper, auth.authenticate_helper)
    (directory / 'modules.json').write_text(json.dumps(modules, indent=2) + '\n')
    observer = capture(os.getpid())
    roles = {}
    for name, row in zip(('target', 'session', 'service', 'init', 'server'), chain):
        roles[name] = dict(pid=row['pid'], start=row['start'], ppid=row['ppid'],
            argv=[a for a in row['argv'] if a], exe_sha256=sha('/proc/%d/exe' % row['pid']))
        if name in ('init', 'service', 'session'):
            roles[name]['image'] = str(directory / 'view' / (name + '-image'))
            roles[name]['image_sha256'] = sha(fixture.helper)
    # The XML belongs to the actual target prefix, not an observer path alias.
    definition = directory / 'lower/service.plist'
    definition.write_bytes(plistlib.dumps(dict(Label='synthetic.shellspawn',
        ProgramArguments=roles['service']['argv'])))
    debugger = Path('/mnt/DATA/xsim-linux-cache/bootstrap-sqlite-lock-20261024-r36/observer-development/host-gdb/gdb')
    startup = directory / 'startup.json'
    startup.write_text(json.dumps(dict(owner='xsim-bootstrap', provider_snapshot_sha256='synthetic-only',
        prefix=str(directory / 'prefix'), server=roles['server'], root=chain[-1]['root'],
        namespaces=chain[-1]['namespaces']), indent=2) + '\n')
    marker = directory / 'prefix/.init.pid'
    marker.write_text(str(roles['server']['pid']) + '\n')
    context = dict(schema='nested-helper-owner-v1', owner='xsim-bootstrap',
        startup=str(startup), startup_sha256=sha(startup), provider_snapshot_sha256='synthetic-only',
        observer=dict(pid=observer['pid'], start=observer['start'], namespaces=observer['namespaces']),
        roles=roles, root=chain[-1]['root'], prefix=str(directory / 'prefix'),
        overlay=dict(mountpoint=str(directory / 'view'), lowerdir=str(directory / 'lower'),
                     upperdir=str(directory / 'prefix'), workdir=str(directory / 'work')),
        service=dict(path=str(directory / 'view/service.plist'), sha256=sha(definition), label='synthetic.shellspawn'),
        debugger=dict(path=str(debugger), sha256=sha(debugger)), modules=modules)
    context_path = directory / 'owner-context.json'
    context_path.write_text(json.dumps(context, indent=2) + '\n')
    owner = dict(path=str(context_path), sha256=sha(context_path))
    options = dict(return_vms=tuple(fixture.symbols[name] for name in
        ('fixture_lookup','fixture_stdout','fixture_stderr','fixture_bridge','fixture_mmap','fixture_mmap_error')),
        owner_context=owner)
    args = (dict(pid=chain[0]['pid'], start=chain[0]['start']), fixture.helper,
            fixture.loader, sha(fixture.loader), fixture.launch, sha(fixture.launch),
            str(fixture.loader), str(directory / 'ready'))
    proof = caller.authenticate_trigger(*args, **options)
    fixture.assertNotEqual(proof['liblaunch_sim']['slide'], 0)
    fixture.assertEqual(len(proof['liblaunch_sim']['return_sites']), 6)
    (directory / 'corrected-proof.json').write_text(json.dumps(proof, indent=2) + '\n')
    refusals = []
    def refuse(label, message, replacement=None, changes=None):
        import copy
        bad = copy.deepcopy(context)
        if changes:
            changes(bad)
        path = directory / (label + '-context.json')
        path.write_text(json.dumps(bad, indent=2) + '\n')
        selected = replacement if replacement is not None else dict(path=str(path), sha256=sha(path))
        with patch.object(subprocess, 'run', side_effect=AssertionError('debugger launched before refusal')):
            with fixture.assertRaisesRegex((ValueError, FileNotFoundError), message) as failure:
                caller.authenticate_trigger(*args, **dict(options, owner_context=selected))
        refusals.append(dict(label=label, reason=str(failure.exception), debugger_launched=False))
        (directory / 'refusals.json').write_text(json.dumps(refusals, indent=2) + '\n')
    refuse('missing-context', 'missing owner context', replacement={})
    refuse('wrong-startup', 'stale server startup receipt', changes=lambda c:c.update(startup_sha256='0'*64))
    refuse('wrong-server', 'wrong server/startup', changes=lambda c:c['roles']['server'].update(pid=os.getpid()))
    refuse('missing-parent', 'missing or ambiguous owner parent', changes=lambda c:c['roles'].pop('session'))
    refuse('stale-target', 'target lifetime differs', changes=lambda c:c['roles']['target'].update(start='1'))
    refuse('wrong-root', 'foreign target root', changes=lambda c:c['root'].update(inode=0))
    refuse('wrong-mount', 'missing or ambiguous prefix overlay', changes=lambda c:c['overlay'].update(mountpoint='/missing'))
    refuse('wrong-prefix', 'foreign prefix overlay backing', changes=lambda c:c['overlay'].update(workdir='/missing'))
    refuse('wrong-definition', 'service definition hash changed', changes=lambda c:c['service'].update(sha256='0'*64))
    refuse('request-identity', 'exact request/member argv changed', changes=lambda c:c['roles']['target']['argv'].append('foreign-request'))
    # Exercise the real downstream generic adapter against this nested target.
    adapter = caller.mapped_image
    fixture.assertIs(caller.checked_image_site, adapter.checked_image_site)
    fixture.assertEqual(Path(adapter.__file__), correction / 'mapped_image.py')
    fixture.assertEqual(sha(adapter.__file__), sha(Path(__file__).resolve().parents[1] / 'tools/observer_mapped_image.py'))
    fixture.assertEqual(adapter.checked_image_site.__code__.co_filename, str(correction / 'mapped_image.py'))
    (directory / 'adapter-binding.json').write_text(json.dumps(dict(
        controller_path=caller.__file__, controller_sha256=sha(caller.__file__),
        adapter_path=adapter.__file__, adapter_sha256=sha(adapter.__file__),
        callable_file=adapter.checked_image_site.__code__.co_filename,
        controller_callable_is_adapter=True), indent=2) + '\n')
    site = next(iter(proof['liblaunch_sim']['return_sites'].values()))
    fd = os.open('/proc/%d/mem' % chain[0]['pid'], os.O_RDONLY)
    try:
        original_open = Path.open
        positives = []
        for blocked, expected_path in [
                ((), '/proc/%d/map_files/' % chain[0]['pid']),
                (('map_files',), '/proc/%d/root/' % chain[0]['pid']),
                (('map_files', 'root'), str(fixture.launch))]:
            def open_backing(path, *a, **kw):
                if any(part in path.parts for part in blocked):
                    raise PermissionError('synthetic fallback test')
                return original_open(path, *a, **kw)
            with patch.object(Path, 'open', open_backing):
                live = caller.checked_image_site(chain[0]['pid'], chain[0]['maps'], str(fixture.launch),
                    site['address'], sha(fixture.launch), lambda a,n:os.pread(fd,n,a), [fixture.launch])
            fixture.assertTrue(live['path'].startswith(expected_path), live)
            positives.append(live)
        live = positives[0]
        fixture.assertNotEqual(live['stat_device'], live['device'])
        (directory / 'nested-fallback-proofs.json').write_text(json.dumps(positives, indent=2) + '\n')
    finally:
        os.close(fd)
    (directory / 'generic-nested-live-proof.json').write_text(json.dumps(live, indent=2) + '\n')
    # Mount IDs have namespace scope. An injected collision must not select the
    # observer's first row while discarding a contradictory target row.
    with open('/proc/%d/map_files/%s' % (chain[0]['pid'], site['mapping'].split()[0]), 'rb') as backing:
        info = Path('/proc/self/fdinfo/%d' % backing.fileno()).read_text()
    mount_id = next(l.split()[1] for l in info.splitlines() if l.startswith('mnt_id:'))
    mount_ids = {}
    for positive in positives:
        with open(positive['path'], 'rb') as backing:
            info = Path('/proc/self/fdinfo/%d' % backing.fileno()).read_text()
        mount_ids[positive['path']] = next(l.split()[1] for l in info.splitlines() if l.startswith('mnt_id:'))
    real_read = Path.read_text
    def collision(path, *a, ids=(mount_id,), **kw):
        value = real_read(path, *a, **kw)
        if str(path) == '/proc/self/mountinfo':
            rows = [l for l in value.splitlines() if l.split()[0] not in ids]
            device = ':'.join(str(int(p,16)) for p in live['device'].split(':'))
            rows.extend(mid + ' 1 ' + device + ' / /synthetic-observer-collision rw - btrfs synthetic rw' for mid in ids)
            return '\n'.join(rows) + '\n'
        if str(path) == '/proc/%d/mountinfo' % chain[0]['pid']:
            rows = value.splitlines()
            rows = [l for l in rows if l.split()[0] not in ids]
            rows.extend(mid + ' 1 0:987 / /synthetic-collision rw - tmpfs tmpfs rw' for mid in ids)
            return '\n'.join(rows) + '\n'
        return value
    historical_spec = importlib.util.spec_from_file_location('historical_first_match', W.parent / 'mapped_image.py')
    historical = importlib.util.module_from_spec(historical_spec)
    historical_spec.loader.exec_module(historical)
    with patch.object(Path, 'read_text', collision):
        selected_device = historical.descriptor_mount_device(mount_id, chain[0]['pid'])
        fd = os.open('/proc/%d/mem' % chain[0]['pid'], os.O_RDONLY)
        try:
            accepted = historical.checked_image_site(chain[0]['pid'], chain[0]['maps'], str(fixture.launch),
                site['address'], sha(fixture.launch), lambda a,n:os.pread(fd,n,a))
            with fixture.assertRaisesRegex(ValueError, 'inconsistent across namespaces') as corrected_failure:
                caller.checked_image_site(chain[0]['pid'], chain[0]['maps'], str(fixture.launch),
                    site['address'], sha(fixture.launch), lambda a,n:os.pread(fd,n,a))
            for path in ('map_files', 'root'):
                fixture.assertIn(path, str(corrected_failure.exception))
            alias_fallback = caller.checked_image_site(chain[0]['pid'], chain[0]['maps'], str(fixture.launch),
                site['address'], sha(fixture.launch), lambda a,n:os.pread(fd,n,a), [fixture.launch])
            fixture.assertEqual(alias_fallback['path'], str(fixture.launch))
            fixture.assertNotEqual(mount_ids[str(fixture.launch)], mount_id)
            with patch.object(Path, 'read_text', lambda path, *a, **kw: collision(path, *a, ids=set(mount_ids.values()), **kw)):
                with fixture.assertRaisesRegex(ValueError, 'inconsistent across namespaces') as all_failure:
                    caller.checked_image_site(chain[0]['pid'], chain[0]['maps'], str(fixture.launch),
                        site['address'], sha(fixture.launch), lambda a,n:os.pread(fd,n,a), [fixture.launch])
                for path in ('map_files', 'root', str(fixture.launch)):
                    fixture.assertIn(path, str(all_failure.exception))
            from tools.observe_parent_unload import authenticate
            with fixture.assertRaisesRegex(ValueError, 'inconsistent across namespaces') as parent_failure:
                authenticate(chain[0]['pid'], chain[0]['start'],
                    dict(image='launch', address=site['address'], vm_address=site['vm_address']),
                    dict(launch=dict(suffix=str(fixture.launch), sha256=sha(fixture.launch))),
                    lambda a,n:os.pread(fd,n,a))
        finally:
            os.close(fd)
        (directory / 'mount-collision-counterexample.json').write_text(json.dumps(dict(
            synthetic_only=True, deterministic_injection='observer/target conflicting rows for real open descriptor mount ID; no naturally occurring collision claimed',
            observer_mountinfo=real_read(Path('/proc/self/mountinfo')),
            observer_mountinfo_injected=collision(Path('/proc/self/mountinfo')),
            target_mountinfo_before=real_read(Path('/proc/%d/mountinfo' % chain[0]['pid'])),
            target_mountinfo_injected=collision(Path('/proc/%d/mountinfo' % chain[0]['pid'])),
            mount_id=mount_id, selected_device=selected_device, target_device=[0,987],
            actual_stat_device=live['stat_device'], actual_maps_device=live['device'],
            generic_accepted=accepted, parent_refused=str(parent_failure.exception),
            adapter_path=str(Path(historical.__file__).resolve()), adapter_sha256=sha(historical.__file__),
            corrected_adapter_path=adapter.__file__, corrected_adapter_sha256=sha(adapter.__file__),
            corrected_refused=str(corrected_failure.exception),
            candidate_descriptor_mount_ids=mount_ids, valid_distinct_alias_fallback=alias_fallback,
            all_candidates_conflicting_refused=str(all_failure.exception),
            parent_path=authenticate.__code__.co_filename, parent_sha256=sha(authenticate.__code__.co_filename),
            debugger_launched=False), indent=2) + '\n')


class AuthenticationFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get('XSIM_BASELINE_REPLAY_BUILD'):
            cls.root = Path(os.environ['XSIM_BASELINE_REPLAY_BUILD']).resolve()
            for name, leaf in [('loader', 'loader'), ('helper', 'helper'), ('launch', 'liblaunch_sim.so'), ('copied', 'copied-helper')]:
                setattr(cls, name, cls.root / leaf)
            cls.symbols = json.loads((cls.root / 'symbols.json').read_text())
            return
        BASE.mkdir(parents=True, exist_ok=True)
        cls.root = Path(tempfile.mkdtemp(dir=BASE, prefix='build-'))
        cls.loader = cls.root / 'loader'
        cls.helper = cls.root / 'helper'
        cls.copied = cls.root / 'copied-helper'
        cls.launch = cls.root / 'liblaunch_sim.so'
        commands = [
            ['cc', '-fPIE', '-pie', '-g', '-O0', '-o', str(cls.loader), str(Path(__file__).with_name('bootstrap_helper_authentication_fixture.c')), '-ldl'],
            ['cc', '-fPIE', '-pie', '-g', '-O0', '-o', str(cls.helper), str(W / 'helper_fixture.c')],
            ['cc', '-shared', '-fPIC', '-g', '-O0', '-o', str(cls.launch), str(W / 'launch_fixture.S')],
        ]
        builds = []
        for command in commands:
            started = time.time()
            result = subprocess.run(command, capture_output=True, text=True)
            builds.append(dict(command=command, exit_code=result.returncode, stdout=result.stdout, stderr=result.stderr, elapsed_seconds=time.time()-started))
            (cls.root / 'builds.json').write_text(json.dumps(builds, indent=2))
            if result.returncode:
                raise RuntimeError(result.stderr)
        os.link(cls.helper, cls.copied)
        symbols = {}
        for line in subprocess.check_output(['nm', str(cls.launch)], text=True).splitlines():
            fields = line.split()
            if len(fields) == 3:
                symbols[fields[2]] = int(fields[0], 16)
        cls.symbols = symbols
        (cls.root / 'symbols.json').write_text(json.dumps(symbols, indent=2) + '\n')

    def start(self, mode, library=None, helper=None):
        directory = Path(tempfile.mkdtemp(dir=self.root, prefix=mode + '-'))
        ready, go = directory / 'ready', directory / 'go'
        child = subprocess.Popen([str(self.loader), str(ready), str(go), str(helper or self.helper),
                                  str(library or self.launch), mode, str(self.copied)],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        deadline = time.monotonic() + 5
        while not ready.exists() and child.poll() is None and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertTrue(ready.exists(), child.stderr.read() if child.poll() is not None else 'loader not ready')
        return child, directory

    def auth(self, child, directory, **changes):
        values = dict(
            helper_path=self.helper, helper_sha256=sha(self.helper),
            mldr_path=self.loader, mldr_sha256=sha(self.loader),
            liblaunch_suffix='/liblaunch_sim.so', liblaunch_sha256=sha(self.launch),
            liblaunch_canonical=self.launch,
            expected_argv0=str(self.loader), expected_argv1=str(directory / 'ready'),
            return_vms=tuple(self.symbols[name] for name in
                             ('fixture_lookup', 'fixture_stdout', 'fixture_stderr', 'fixture_bridge')))
        values.update(changes)
        return helper_auth.authenticate_helper(child.pid, values.pop('expected_start', start_ticks(child.pid)), **values)

    def stop(self, child, directory):
        if child.poll() is None:
            child.kill()
        out, err = child.communicate()
        (directory / 'loader.stdout').write_text(out)
        (directory / 'loader.stderr').write_text(err)
        (directory / 'terminal.json').write_text(json.dumps(dict(returncode=child.returncode)) + '\n')

class HelperAuthenticationTests(AuthenticationFixture):
    def test_wrong_hashes_and_stale_lifetime_refuse(self):
        cases = [
            ('helper-hash', {}, dict(helper_sha256='0' * 64)),
            ('loader-hash', {}, dict(mldr_sha256='0' * 64)),
            ('launch-hash', {}, dict(liblaunch_sha256='0' * 64)),
            ('wrong-helper', {}, dict(helper_path=self.copied)),
            ('stale', {}, dict(expected_start='1')),
        ]
        for name, start_changes, auth_changes in cases:
            with self.subTest(case=name):
                child, directory = self.start('default')
                try:
                    with self.assertRaises(ValueError):
                        self.auth(child, directory, **auth_changes)
                finally:
                    self.stop(child, directory)

    def test_ambiguous_and_copied_inode_images_refuse(self):
        for mode in ('ambiguous', 'copied'):
            with self.subTest(mode=mode):
                child, directory = self.start(mode)
                try:
                    with self.assertRaisesRegex(ValueError, 'helper executable mapping is missing or ambiguous: 2' if mode == 'ambiguous' else 'helper backing device/inode has copied-inode'):
                        self.auth(child, directory)
                finally:
                    self.stop(child, directory)

    def test_controller_authentication_uses_default_metadata_with_nonzero_slides(self):
        child, directory = self.start('default')
        try:
            proof = controller.authenticate_trigger(
                dict(pid=child.pid, start=start_ticks(child.pid)), self.helper, self.loader,
                sha(self.loader), self.launch, sha(self.launch), str(self.loader),
                str(directory / 'ready'), return_vms=tuple(self.symbols[name] for name in
                ('fixture_lookup', 'fixture_stdout', 'fixture_stderr', 'fixture_bridge')))
            self.assertNotEqual(proof['loader_layout']['slide'], 0)
            self.assertNotEqual(proof['helper_layout']['slide'], 0)
            self.assertNotEqual(proof['liblaunch_sim']['slide'], 0)
            self.assertEqual(proof['helper_mapping']['vm_address'], 0)
        finally:
            self.stop(child, directory)

    def test_default_original_return_vms_use_metadata_universal_slice(self):
        # Entirely synthetic Mach-O header, with a nonstandard slice offset.
        image = bytearray(0xa000)
        struct.pack_into('>II', image, 0, 0xcafebabe, 1)
        struct.pack_into('>IIIII', image, 8, 0x01000007, 3, 0x8000, 0x2000, 12)
        struct.pack_into('<8I', image, 0x8000, 0xfeedfacf, 0x01000007, 3, 6, 1, 72, 0, 0)
        struct.pack_into('<II16sQQQQIIII', image, 0x8020, 0x19, 72, b'__TEXT', 0, 0x2000, 0, 0x2000, 5, 5, 0, 0)
        library = self.root / 'liblaunch_sim.macho'
        library.write_bytes(image)
        helper = self.root / 'thin-helper.macho'
        thin = bytearray(4096)
        struct.pack_into('<8I', thin, 0, 0xfeedfacf, 0x01000007, 3, 2, 1, 72, 0, 0)
        struct.pack_into('<II16sQQQQIIII', thin, 32, 0x19, 72, b'__TEXT', 0x100000000, 4096, 0, 4096, 5, 5, 0, 0)
        helper.write_bytes(thin)
        child, directory = self.start('macho', library, helper)
        try:
            proof = controller.authenticate_trigger(
                dict(pid=child.pid, start=start_ticks(child.pid)), helper, self.loader,
                sha(self.loader), library, sha(library), str(self.loader), str(directory / 'ready'))
            self.assertEqual(proof['helper_mapping']['vm_address'], 0x100000000)
            self.assertNotEqual(proof['helper_layout']['slide'], 0)
            launch = proof['liblaunch_sim']
            self.assertEqual(launch['layout']['slice_offset'], 0x8000)
            self.assertNotEqual(launch['slide'], 0)
            self.assertEqual(set(launch['return_sites']), {'0xe0b', '0xf16', '0xf2b', '0xfbe', '0x108b', '0x110c'})
            for vm, site in launch['return_sites'].items():
                self.assertEqual(site['address'], launch['slide'] + int(vm, 16))
                self.assertEqual(site['file_offset'], 0x8000 + int(vm, 16))
        finally:
            self.stop(child, directory)

    def test_mid_authentication_identity_lifetime_and_namespace_changes_refuse(self):
        for change in ('identity', 'lifetime', 'pid', 'mnt'):
            with self.subTest(change=change):
                child, directory = self.start('default')
                original = helper_auth.process_identity
                namespaces = helper_auth._namespace_links
                identities = 0
                namespace_calls = 0
                def identity(pid, ticks):
                    nonlocal identities
                    identities += 1
                    value = original(pid, ticks)
                    if identities == 2:
                        if change == 'lifetime':
                            raise ValueError('PID/start ticks mismatch')
                        if change == 'identity':
                            value['ppid'] += 1
                    return value
                def namespace(pid, proc_root):
                    nonlocal namespace_calls
                    namespace_calls += 1
                    value = namespaces(pid, proc_root)
                    if namespace_calls == 2 and change in ('pid', 'mnt'):
                        value[change] = 'changed-during-authentication'
                    return value
                try:
                    with patch.object(helper_auth, 'process_identity', identity), patch.object(helper_auth, '_namespace_links', namespace):
                        with self.assertRaisesRegex(ValueError, 'changed during authentication|PID/start ticks mismatch'):
                            self.auth(child, directory)
                    self.assertEqual(identities, 2)
                finally:
                    self.stop(child, directory)

    def test_controller_command_recorder_executes_only_synthetic_command(self):
        spec = importlib.util.spec_from_file_location('r54_recorder', W.parent / 'rec.py')
        recorder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(recorder)
        directory = Path(tempfile.mkdtemp(dir=self.root, prefix='recorder-'))
        recorder.E = directory
        result = recorder.run('synthetic-only', [sys.executable, '-c', "print('synthetic recorder qualification')"])
        self.assertEqual(result['exit_code'], 0)
        self.assertEqual(Path(result['stdout']).read_text(), 'synthetic recorder qualification\n')
        self.assertGreater(result['elapsed_seconds'], 0)

    def test_controller_mapped_image_dependency_executes_live_byte_proof(self):
        correction = W.parent / 'mount-resolver-correction-20261027-r1'
        spec = importlib.util.spec_from_file_location('r54_corrected_controller', correction / 'controller.py')
        bound = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bound)
        module = bound.mapped_image
        self.assertIs(bound.checked_image_site, module.checked_image_site)
        self.assertEqual(Path(module.__file__), correction / 'mapped_image.py')
        self.assertEqual(sha(module.__file__), sha(Path(__file__).resolve().parents[1] / 'tools/observer_mapped_image.py'))
        child, directory = self.start('default')
        try:
            proof = self.auth(child, directory)
            site = next(iter(proof['liblaunch_sim']['return_sites'].values()))
            fd = os.open('/proc/%d/mem' % child.pid, os.O_RDONLY)
            try:
                result = module.checked_image_site(child.pid, Path('/proc/%d/maps' % child.pid).read_text(),
                    str(self.launch), site['address'], sha(self.launch), lambda a,n: os.pread(fd,n,a))
            finally:
                os.close(fd)
            self.assertEqual(result['file_offset'], site['file_offset'])
            (directory / 'adapter-binding.json').write_text(json.dumps(dict(
                controller_path=bound.__file__, controller_sha256=sha(bound.__file__),
                adapter_path=module.__file__, adapter_sha256=sha(module.__file__),
                callable_file=module.checked_image_site.__code__.co_filename,
                controller_callable_is_adapter=True), indent=2) + '\n')
        finally:
            self.stop(child, directory)


@unittest.skipUnless(os.environ.get('XSIM_OBSERVER_TEST_CONTAINER') == 'xsim-bootstrap',
                         'container qualification requires explicit XSIM_OBSERVER_TEST_CONTAINER')
class MatchingCallerAssemblyTests(unittest.TestCase):
    def test_real_numeric_helper_gate_ownership_and_controller_seams(self):
        evidence=Path('/mnt/DATA/xsim-linux-cache/bootstrap-matching-caller-20261027-r1')
        BASE.mkdir(parents=True,exist_ok=True)
        directory=Path(tempfile.mkdtemp(dir=BASE,prefix='matching-caller-'))
        directory.chmod(0o755)
        build_command=[sys.executable,'-B',str(evidence/'test_controls.py'),'--build',str(directory)]
        build=subprocess.run(build_command,env=dict(os.environ,XSIM_MATCHING_SOURCE_ROOT=str(Path(__file__).resolve().parents[1])),capture_output=True,text=True,timeout=30)
        (directory/'build.stdout').write_text(build.stdout);(directory/'build.stderr').write_text(build.stderr)
        self.assertEqual(build.returncode,0,build.stdout+build.stderr)
        command=['docker','exec','--user','root','--workdir','/workspace','xsim-bootstrap',
                 '/usr/bin/python3','-B',str(evidence/'test_controls.py'),str(directory)]
        started=time.monotonic();r=subprocess.run(command,capture_output=True,text=True,timeout=45)
        (directory/'controls.stdout').write_text(r.stdout);(directory/'controls.stderr').write_text(r.stderr)
        (directory/'controls.json').write_text(json.dumps(dict(command=command,exit_code=r.returncode,
            elapsed_seconds=time.monotonic()-started,scope='authored Linux fixtures; no original Apple or Darwin runtime proof'),indent=2)+'\n')
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
