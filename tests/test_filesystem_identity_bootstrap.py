"""Actual breakpoint, transport and ordinary signal qualification."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

ROOT=Path(__file__).resolve().parents[1]

def stopped_gdb_fixture(initial_path):
    """Synthetic-only adapter: the production stop/auth gate reads real host maps."""
    import gdb
    from tools import observe_filesystem_identity_bootstrap as b
    initial=json.loads(Path(initial_path).read_text());fixture=initial['fixture']
    b.SELECTED_REQUIRED=fixture['pins']
    b.configure_selected_child=lambda pid,directory,identity: fixture['config']
    if fixture['case'] in ('blocked','cancelled'):
        def blocked(*args,**kwargs):
            Path(initial['directory'],'blocked').touch()
            with open(fixture['fifo'],'rb') as stream:stream.read(1)
        b.selected_required_identity=blocked
    if fixture['case']=='observer-fault':
        def fault(*args,**kwargs):
            import signal
            os.kill(os.getpid(),signal.SIGSEGV)
        b.selected_required_identity=fault
    b.stopped_authentication_config(initial)
    if fixture['case']=='published-blocked':
        gdb.execute('set breakpoint always-inserted on')
        gdb.Breakpoint('*%d'%fixture['config']['sites'][0]['address'])
        Path(initial['directory'],'blocked').touch()
        with open(fixture['fifo'],'rb') as stream:stream.read(1)
    gdb.execute('detach')


class StoppedAuthenticationTests(unittest.TestCase):
    def test_real_single_ptracer_all_threads_authentication_and_blocked_cleanup(self):
        from tools import observe_filesystem_identity_bootstrap as b
        base=Path(os.environ.get('XSIM_FIXTURE_CACHE','/mnt/DATA/xsim-linux-cache'))
        out=Path(tempfile.mkdtemp(prefix='early-stopped-auth-',dir=base))
        print('early stopped authentication evidence:',out,flush=True)
        source=out/'fixture.c';binary=out/'fixture'
        source.write_text(r'''
#include <sys/mman.h>
#include <sys/prctl.h>
#include <pthread.h>
#include <signal.h>
#include <unistd.h>
#include <stdio.h>
#include <fcntl.h>
void *mutate(void*x){for(;;){void*p=mmap(0,4096,PROT_READ,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);munmap(p,4096);usleep(50);}}
int main(int n,char**v){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);pthread_t t;pthread_create(&t,0,mutate,0);
void*p[3];for(int i=0;i<3;i++)p[i]=mmap(0,4096,PROT_READ|PROT_EXEC,MAP_PRIVATE,open(v[i+1],O_RDONLY),0);
printf("%lx %lx %lx\n",(long)p[0],(long)p[1],(long)p[2]);fflush(stdout);getchar();return 0;}
''')
        subprocess.run(['cc','-pthread','-O0',str(source),'-o',str(binary)],capture_output=True,check=True)
        for case in ('unchanged','hash-mismatch','child-birth','namespace','parent-birth','blocked','cancelled','observer-fault','published-blocked'):
            with self.subTest(case=case):
                folder=out/case;folder.mkdir();files=[folder/('image'+str(i)) for i in range(3)]
                for i,f in enumerate(files):f.write_bytes(bytes([65+i])*8192)
                subprocess.run(['python3',str(ROOT/'tools/disk_floor.py')],check=True,capture_output=True)
                child=subprocess.Popen([str(binary),*map(str,files)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
                try:
                    addresses=[int(a,16) for a in child.stdout.readline().split()]
                    parent=b.selected_process(Path('/proc',str(os.getpid())),time.monotonic()+1)
                    joined=dict(guest=child.pid,request=dict(thread=[os.getpid()],process_birth=parent['birth'],namespace=parent['namespace']))
                    cheap=b.selected_candidate(Path('/proc',str(child.pid)),joined,time.monotonic()+1)
                    if case=='child-birth':cheap['child']['birth']='wrong'
                    if case=='namespace':cheap['child']['namespace']='pid:[wrong]'
                    if case=='parent-birth':cheap['parent']['birth']='wrong'
                    pins={'/'+f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
                    if case=='hash-mismatch':pins['/image0']='0'*64
                    sites=[dict(name='hook'+str(i),address=addresses[i%3]+64+i*16) for i in range(7)]
                    config=dict(starttime=cheap['child']['birth'],sites=sites[:3],wire_sites=sites[3:])
                    fifo=folder/'fifo';os.mkfifo(fifo)
                    deadline=time.monotonic()+8;auth_deadline=min(deadline,time.monotonic()+5)
                    initial=dict(directory=str(folder),cheap=cheap,deadline=deadline,authentication_deadline=auth_deadline,
                                 fixture=dict(case=case,pins=pins,config=config,fifo=str(fifo)))
                    path=folder/'initial.json';path.write_text(json.dumps(initial))
                    command=['gdb','-q','-nx','-batch','-p',str(child.pid),'-ex',
                             'python import sys; sys.path[:0]='+repr([str(ROOT),str(ROOT/'tests')])+'; from test_filesystem_identity_bootstrap import stopped_gdb_fixture; stopped_gdb_fixture('+repr(str(path))+')']
                    if case in ('child-birth','namespace','parent-birth'):
                        with self.assertRaisesRegex(ValueError,'lifetime changed'):
                            b.supervise_stopped_authentication(command,cheap,folder,deadline,auth_deadline)
                        self.assertFalse((folder/'selection.json').exists());continue
                    if case=='published-blocked':
                        with self.assertRaisesRegex(RuntimeError,'hook retirement unverified'):
                            b.supervise_stopped_authentication(command,cheap,folder,deadline,auth_deadline)
                        receipt=json.loads((folder/'stopped-supervisor.json').read_text())
                        self.assertFalse(receipt['hooks_cleanup_verified'])
                        with Path('/proc',str(child.pid),'mem').open('rb',buffering=0) as memory:
                            memory.seek(sites[0]['address']);remaining=memory.read(1)
                        (folder/'unretired-hook.json').write_text(json.dumps(dict(address=sites[0]['address'],actual=remaining.hex(),expected='41')))
                        self.assertEqual(remaining,b'\xcc')
                        continue
                    if case=='cancelled':
                        import threading,signal
                        def cancel():
                            until=time.monotonic()+4
                            while not (folder/'blocked').exists() and time.monotonic()<until:time.sleep(.01)
                            if (folder/'blocked').exists():os.kill(os.getpid(),signal.SIGTERM)
                        canceller=threading.Thread(target=cancel);canceller.start()
                        try:
                            with self.assertRaisesRegex(InterruptedError,'cancelled'):
                                b.supervise_stopped_authentication(command,cheap,folder,deadline,auth_deadline)
                        finally:canceller.join()
                        receipt=json.loads((folder/'stopped-supervisor.json').read_text())
                    else:receipt=b.supervise_stopped_authentication(command,cheap,folder,deadline,auth_deadline)
                    self.assertTrue(receipt['reaped']);self.assertGreaterEqual(len(receipt['detached']['tasks']),2)
                    self.assertTrue(all(t['tracer']==0 and t['state'] not in ('t','T') for t in receipt['detached']['tasks']))
                    if case=='unchanged':
                        self.assertTrue((folder/'authentication-ready.json').exists(),(folder/'stderr').read_text())
                        selection=json.loads((folder/'selection.json').read_text())
                        self.assertEqual(len(selection['identity']['required_identity']['sites']),7)
                        phases=[json.loads(l) for l in (folder/'phases.jsonl').read_text().splitlines()]
                        self.assertEqual(phases[0]['phase'],'all-threads-stopped')
                        self.assertTrue(all(t['state']=='t' for r in phases if r['phase']=='all-threads-stopped' for t in r['census']['tasks']))
                    else:
                        self.assertFalse((folder/'selection.json').exists())
                        self.assertFalse((folder/'authentication-ready.json').exists())
                    if case=='blocked':
                        self.assertTrue((folder/'blocked').exists());self.assertEqual(receipt['reason'],'stopped authentication deadline')
                finally:
                    child.kill();child.wait();child.stdin.close();child.stdout.close()

class BoundedSelectionTests(unittest.TestCase):
    def test_changed_maps_retains_the_rejecting_read_and_still_refuses(self):
        from unittest.mock import patch
        from tools import observe_filesystem_identity_bootstrap as b
        selected='1000-2000 r-xp 00000000 00:01 1 /launchctl\n'
        anchor=dict(child=dict(pid=179,birth='1'),parent={},joined={})
        identity=dict(anchor,maps=selected)
        for current,classification in [
            (selected+'9000-a000 rw-p 00000000 00:00 0\n','required-rows-unchanged-backing-unverified'),
            (selected.replace('00:01 1','00:01 2'),'required-mapping-rows-changed')]:
            records=[]
            with self.subTest(classification=classification),patch.object(b,'selected_candidate',return_value=anchor),patch.object(b,'selection_read',return_value=current.encode()) as read:
                with self.assertRaisesRegex(ValueError,'selected mappings changed'):
                    b.revalidate_selected(identity,on_maps_change=records.append)
                read.assert_called_once()
            self.assertEqual(len(records),1)
            event=records[0]
            self.assertEqual(event['selected_maps'],selected)
            self.assertEqual(event['stopped_maps'],current)
            self.assertEqual(event['stopped_sha256'],hashlib.sha256(current.encode()).hexdigest())
            self.assertEqual(event['classification'],classification)
            self.assertTrue(event['maps_complete'])
            self.assertFalse(event['backing_identity_revalidated'])

    def test_stopped_callback_uses_actual_emitter_without_reserved_field_collision(self):
        import ast
        from types import SimpleNamespace
        source=ast.parse((ROOT/'tools/observe_filesystem_identity_bootstrap.py').read_text())
        emitter=next(n for n in ast.walk(source) if isinstance(n,ast.FunctionDef) and n.name=='emit')
        callback=next(n for n in ast.walk(source) if isinstance(n,ast.Lambda) and isinstance(n.body,ast.Call) and n.body.args and isinstance(n.body.args[0],ast.Constant) and n.body.args[0].value=='selected_stopped_identity')
        with tempfile.TemporaryDirectory() as d:
            events=Path(d)/'events.jsonl';key=[os.getpid(),os.getpid(),0]
            env=dict(gdb=SimpleNamespace(selected_thread=lambda:SimpleNamespace(ptid=key),selected_inferior=lambda:SimpleNamespace(pid=os.getpid())),birth=lambda path:'1',events=events,time=time,json=json,key=key,item=dict(occurrence=7))
            exec(compile(ast.fix_missing_locations(ast.Module(body=[emitter],type_ignores=[])),'actual-emitter','exec'),env)
            diagnostic=dict(stopped_maps='exact compared bytes',diff_complete=False)
            eval(compile(ast.Expression(callback),'actual-callback','eval'),env)(diagnostic)
            row=json.loads(events.read_text());self.assertEqual(row['thread'],key)
            self.assertEqual(row['diagnostic'],diagnostic);self.assertEqual(row['occurrence'],7)

    def test_late_identity_refusal_retains_already_read_maps(self):
        from unittest.mock import patch
        from tools import observe_filesystem_identity_bootstrap as b
        anchor=dict(child=dict(pid=179,birth='1'),parent={},joined={})
        maps='1000-2000 r-xp 0 00:01 1 /launchctl\n';records=[]
        with patch.object(b,'selected_candidate',side_effect=[anchor,ValueError('late parent death')]),patch.object(b,'selection_read',return_value=maps.encode()):
            with self.assertRaisesRegex(ValueError,'late parent death'):
                b.revalidate_selected(dict(anchor,maps=maps),on_identity=records.append)
        self.assertEqual(records[0]['stopped_maps'],maps)
        self.assertEqual(records[0]['identity_error'],'late parent death')

    def test_cheap_candidate_parent_birth_namespace_guest_tracer(self):
        from unittest.mock import patch
        from tools import observe_filesystem_identity_bootstrap as b
        parent=dict(pid=83,birth='700',parent=1,namespace='pid:[7]',nspid=[83,1])
        child=dict(pid=179,birth='800',parent=83,namespace='pid:[7]',nspid=[179,49])
        joined=dict(guest=49,request=dict(thread=[83],process_birth='700',namespace='pid:[7]'))
        for change,reason in [({},None),({'parent':82},'parent mismatch'),({'namespace':'pid:[8]'},'namespace mismatch'),({'nspid':[179,50]},'guest mismatch')]:
            with self.subTest(change=change),patch.object(b,'selection_read',return_value=b'TracerPid: 9'),patch.object(b,'selected_process',side_effect=[parent,{**child,**change}]):
                if reason:
                    with self.assertRaisesRegex(ValueError,reason):b.selected_candidate(Path('/proc/179'),joined,time.monotonic()+1)
                else:self.assertEqual(b.selected_candidate(Path('/proc/179'),joined,time.monotonic()+1)['child'],child)
        for field in ('birth','namespace'):
            with patch.object(b,'selection_read',return_value=b'TracerPid: 9'),patch.object(b,'selected_process',return_value={**parent,field:'wrong'}):
                with self.assertRaisesRegex(ValueError,'parent '+field):b.selected_candidate(Path('/proc/179'),joined,time.monotonic()+1)

    def test_process_dead_traced_and_absent(self):
        from unittest.mock import patch
        from tools import observe_filesystem_identity_bootstrap as b
        stat=Path('/proc/self/stat').read_bytes();tail=stat[stat.rindex(b')')+2:].split()
        for state,tracer in [('Z',0),('X',0),('S',12)]:
            tail[0]=state.encode();raw=b'179 (fixture) '+b' '.join(tail)
            with patch.object(b,'selection_read',side_effect=[raw,('TracerPid: %d\nNSpid: 179 49\n'%tracer).encode()]):
                with self.assertRaisesRegex(ValueError,'dead|tracer'):b.selected_process(Path('/proc/179'),time.monotonic()+1)
        with self.assertRaises(FileNotFoundError):b.selected_process(Path('/proc/999999999'),time.monotonic()+1)

    def test_bounded_read_and_inherited_expiry(self):
        from tools import observe_filesystem_identity_bootstrap as b
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'maps';p.write_bytes(b'x'*100)
            with self.assertRaisesRegex(ValueError,'byte cap'):b.selection_read(p,99,time.monotonic()+1)
            with self.assertRaisesRegex(ValueError,'absolute deadline'):b.selection_read(p,100,time.monotonic()-1)

    def test_authentication_hash_backing_live_reuse_and_dedup(self):
        from unittest.mock import patch
        from tools import observe_filesystem_identity_bootstrap as b
        with tempfile.TemporaryDirectory() as d:
            proc=Path(d)/'179';(proc/'root').mkdir(parents=True)
            image=proc/'root/image';raw=b'A'*8192;image.write_bytes(raw);st=image.stat()
            row='1000-2000 r-xp 00000000 %x:%x %d /image'%(os.major(st.st_dev),os.minor(st.st_dev),st.st_ino)
            (proc/'maps').write_text(row+'\n'+row.replace('1000-2000','3000-4000')+'\n')
            (proc/'mem').write_bytes(b'0'*4096+raw*2)
            def phase(*a,**kw):records.append((a,kw))
            phase.directory=Path(d)
            pins={'/image':hashlib.sha256(raw).hexdigest()};records=[]
            config=dict(starttime='1',sites=[dict(address=4096)],wire_sites=[])
            identity=dict(child=dict(pid=179,birth='1'),parent={},joined={})
            with patch.object(b,'SELECTED_REQUIRED',pins),patch.object(b,'selected_candidate',return_value=identity),patch.object(b,'revalidate_selected'),patch.object(b,'configure_selected_child',return_value=config):
                b.authenticate_selected(proc,{},time.monotonic()+3,phase)
            self.assertEqual(sum(a==('image-read-end',) for a,k in records),1)
            for failure in ('hash','backing','live','reuse','oversized-maps','oversized-image'):
                records=[];(proc/'maps').write_text(row+'\n');(proc/'mem').write_bytes(b'0'*4096+raw)
                if failure=='backing':(proc/'maps').write_text(row.replace(str(st.st_ino)+' /image',str(st.st_ino+1)+' /image'))
                if failure=='live':(proc/'mem').write_bytes(b'0'*4096+b'B'*8192)
                if failure=='oversized-maps':(proc/'maps').write_text((row+'\n')*8193)
                if failure=='oversized-image':
                    with image.open('r+b') as f:f.truncate(64*1024*1024+1)
                with self.subTest(failure=failure),patch.object(b,'SELECTED_REQUIRED',{'/image':'wrong'} if failure=='hash' else pins),patch.object(b,'selected_candidate',return_value=identity),patch.object(b,'configure_selected_child',return_value=config),patch.object(b,'revalidate_selected',side_effect=ValueError('birth changed during reads') if failure=='reuse' else None):
                    with self.assertRaises(ValueError):b.authenticate_selected(proc,{},time.monotonic()+3,phase)
                image.write_bytes(raw)

    def test_real_selection_to_stopped_backing_and_boundary(self):
        from unittest.mock import patch
        import ast,signal
        from types import SimpleNamespace
        from tools import observe_filesystem_identity_bootstrap as b
        from tools.observe_filesystem_identity_receiver import backend_identity
        capture=ast.parse(Path(b.__file__).read_text())
        emitter=next(n for n in ast.walk(capture) if isinstance(n,ast.FunctionDef) and n.name=='emit')
        callback=next(n for n in ast.walk(capture) if isinstance(n,ast.Lambda) and isinstance(n.body,ast.Call) and n.body.args and isinstance(n.body.args[0],ast.Constant) and n.body.args[0].value=='selected_stopped_identity')
        phase_writer=next(n for n in ast.walk(capture) if isinstance(n,ast.FunctionDef) and n.name=='phase')
        base=Path(os.environ.get('XSIM_FIXTURE_CACHE','/mnt/DATA/xsim-linux-cache'))
        out=Path(tempfile.mkdtemp(prefix='stopped-identity-',dir=base))
        source=out/'fixture.c';binary=out/'fixture'
        source.write_text(r"""
#include <sys/mman.h>
#include <unistd.h>
#include <stdio.h>
#include <fcntl.h>
int main(int n,char**v){void *p[3],*extra=0;int fd[3];
for(int i=0;i<3;i++){fd[i]=open(v[i+1],O_RDONLY);p[i]=mmap(0,4096,PROT_READ|PROT_EXEC,MAP_PRIVATE,fd[i],0);}
printf("%lx %lx %lx\n",(long)p[0],(long)p[1],(long)p[2]);fflush(stdout);
for(int c;(c=getchar())!=EOF;){
if(c=='a')extra=mmap(0,4096,PROT_READ,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
if(c=='d')munmap(extra,4096);
if(c=='r')munmap(p[0],4096);
if(c=='p')mprotect(p[0],4096,PROT_READ);
if(c=='o')mmap(p[0],4096,PROT_READ|PROT_EXEC,MAP_PRIVATE|MAP_FIXED,fd[0],4096);
if(c=='i')mmap(p[0],4096,PROT_READ|PROT_EXEC,MAP_PRIVATE|MAP_FIXED,fd[1],0);
if(c=='b')mmap(p[0],4096,PROT_READ|PROT_EXEC,MAP_PRIVATE|MAP_FIXED,open(v[1],O_RDONLY),0);
if(c=='e')mmap(0,4096,PROT_READ|PROT_EXEC,MAP_PRIVATE,fd[0],0);
puts("ok");fflush(stdout);}}
""")
        subprocess.run(['cc','-O0','-o',str(binary),str(source)],check=True,capture_output=True)
        cases=['unchanged','add','remove-unrelated','required-remove','permissions','offset','inode','replacement','hash','live-hook','child-birth','parent-birth','namespace','tracer','expired','unknown','device','required-cap','site-cap','map-byte-cap','diagnostic-truncated','selection-images','selection-config','selection-required','selection-read-cap','selection-identity']
        for case in cases:
            with self.subTest(case=case):
                folder=out/case;folder.mkdir()
                files=[folder/('image'+str(i)) for i in range(3)]
                for i,f in enumerate(files):f.write_bytes(bytes([65+i])*8192)
                pins={'/'+f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
                child=subprocess.Popen([str(binary)]+list(map(str,files)),stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
                try:
                    addresses=[int(x,16) for x in child.stdout.readline().split()]
                    def command(c):
                        child.stdin.write(c);child.stdin.flush();self.assertEqual(child.stdout.readline(),'ok\n')
                    if case=='remove-unrelated':command('a')
                    parent=b.selected_process(Path('/proc',str(os.getpid())),time.monotonic()+5)
                    joined=dict(guest=child.pid,request=dict(thread=[os.getpid()],process_birth=parent['birth'],namespace=parent['namespace']))
                    stat=b.selected_process(Path('/proc',str(child.pid)),time.monotonic()+5)
                    sites=[dict(name='hook'+str(i),address=a+64) for i,a in enumerate(addresses)]
                    config=dict(starttime=stat['birth'],sites=sites,wire_sites=[])
                    phases=[];changed=False;deadline=time.monotonic()+5
                    phase_env=dict(target=folder,deadline=deadline,time=time,json=json)
                    exec(compile(ast.fix_missing_locations(ast.Module(body=[phase_writer],type_ignores=[])),'actual-phase-writer','exec'),phase_env)
                    def phase(kind,**kw):
                        nonlocal changed
                        phases.append(dict(kind=kind,**kw));phase_env['phase'](kind,**kw)
                        trigger={'selection-images':'image-read-end','selection-config':'revalidated','selection-required':'required-proof-read','selection-read-cap':'image-read-end','selection-identity':'image-read-end'}.get(case)
                        if kind==trigger and not changed:
                            changed=True
                            if case in ('selection-images','selection-config','selection-required'):command('a')
                            elif case=='selection-identity':joined['request']['process_birth']='wrong'
                    phase.directory=folder
                    with patch.object(b,'SELECTED_REQUIRED',pins),patch.object(b,'configure_selected_child',return_value=config):
                        if case.startswith('selection-'):
                            original_read=b.selection_read
                            def selection_read(path,limit,until):return original_read(path,1 if case=='selection-read-cap' and changed and str(path).endswith('/maps') else limit,until)
                            with patch.object(b,'selection_read',side_effect=selection_read):
                                with self.assertRaises(ValueError):b.authenticate_selected(Path('/proc',str(child.pid)),joined,deadline,phase)
                            rows=[json.loads(line) for line in (folder/'phases.jsonl').read_text().splitlines()]
                            refused=[row for row in rows if row['phase']=='revalidation-refused'];self.assertEqual(len(refused),1)
                            diagnostics=[row for row in rows if row['phase']=='revalidation-diagnostic']
                            if case in ('selection-images','selection-config','selection-required'):
                                self.assertEqual(len(diagnostics),1);diagnostic=diagnostics[0]['diagnostic']
                                self.assertEqual(refused[0]['stage'],{'selection-images':'post-images','selection-config':'post-configuration','selection-required':'post-required-identity'}[case])
                                self.assertTrue(refused[0]['diagnostic_available'])
                                self.assertNotEqual(diagnostic['selected_maps'],diagnostic['stopped_maps'])
                                self.assertEqual(diagnostic['stopped_maps'],Path('/proc',str(child.pid),'maps').read_text())
                                for name in ('selected','stopped'):self.assertEqual(diagnostic[name+'_sha256'],hashlib.sha256(diagnostic[name+'_maps'].encode()).hexdigest())
                            else:
                                self.assertFalse(diagnostics);self.assertFalse(refused[0]['diagnostic_available'])
                                self.assertIn('byte cap' if case=='selection-read-cap' else 'parent birth mismatch',refused[0]['predicate'])
                            self.assertFalse(any(row['phase']=='configuration-complete' for row in rows))
                            self.assertFalse((folder/'worker-result.json').exists());self.assertFalse((folder/'receiver/pre-send.json').exists())
                            continue
                        selection,config=b.authenticate_selected(Path('/proc',str(child.pid)),joined,time.monotonic()+5,phase)
                        if case in ('add','remove-unrelated','required-remove','permissions','offset','inode'):
                            command(dict(add='a',**{'remove-unrelated':'d','required-remove':'r','permissions':'p','offset':'o','inode':'i'})[case])
                        if case=='device':
                            import shutil
                            other=Path(tempfile.mkdtemp(prefix='xsim-device-',dir='/dev/shm'))
                            try:
                                alternate=other/files[0].name;alternate.write_bytes(files[0].read_bytes())
                                files[0].unlink();files[0].symlink_to(alternate);command('b')
                            finally:shutil.rmtree(other)
                        if case=='required-cap':
                            for _ in range(33):command('e')
                        if case=='site-cap':config['selected_identity']['configured_sites']*=12
                        if case=='replacement':
                            replacement=folder/'new';replacement.write_bytes(files[0].read_bytes());replacement.replace(files[0])
                        if case=='diagnostic-truncated':
                            moved=folder
                            for _ in range(6):moved=moved/('x'*200)
                            moved.mkdir(parents=True)
                            files[0].rename(moved/files[0].name)
                        if case=='hash':
                            with files[0].open('r+b') as f:f.seek(7000);f.write(b'Z')
                        if case=='live-hook':
                            with Path('/proc',str(child.pid),'mem').open('r+b',buffering=0) as f:f.seek(addresses[0]+64);f.write(b'Z')
                        if case=='child-birth':config['selected_identity']['child']['birth']='wrong'
                        if case=='parent-birth':config['selected_identity']['joined']['request']['process_birth']='wrong'
                        if case=='namespace':config['selected_identity']['joined']['request']['namespace']='wrong'
                        if case=='unknown':pins['/image0']='wrong'
                        os.kill(child.pid,signal.SIGSTOP);os.waitpid(child.pid,os.WUNTRACED)
                        receiver=folder/'receiver';receiver.mkdir()
                        (receiver/'backend-ready.json').write_text(json.dumps(dict(ready=True,server=backend_identity(os.getpid()))))
                        config.update(selected_backend=str(receiver),selected_join=dict(guest=child.pid))
                        events=folder/'events.jsonl';key=[child.pid,child.pid,0]
                        def birth(path):
                            raw=(Path(path)/'stat').read_text()
                            return raw[raw.rindex(')')+2:].split()[19]
                        env=dict(gdb=SimpleNamespace(selected_thread=lambda:SimpleNamespace(ptid=key),selected_inferior=lambda:SimpleNamespace(pid=child.pid)),birth=birth,events=events,time=time,json=json,key=key,item=dict(occurrence=1))
                        exec(compile(ast.fix_missing_locations(ast.Module(body=[emitter],type_ignores=[])),'actual-emitter','exec'),env)
                        publish=eval(compile(ast.Expression(callback),'actual-callback','eval'),env)
                        if case=='map-byte-cap':
                            original_read=b.selection_read
                            def capped(path,limit,deadline):return original_read(path,1 if str(path).endswith('/maps') else limit,deadline)
                            with patch.object(b,'selection_read',side_effect=capped):
                                with self.assertRaisesRegex(ValueError,'byte cap'):b.validated_selected_boundary(config,child.pid,{},0,publish)
                            self.assertFalse((receiver/'pre-send.json').exists())
                        elif case=='expired':
                            with self.assertRaisesRegex(ValueError,'deadline'):b.revalidate_selected(config['selected_identity'],deadline=time.monotonic()-1)
                        elif case=='unchanged':
                            b.validated_selected_boundary(config,child.pid,dict(occurrence=1),0,publish)
                            self.assertTrue((receiver/'pre-send.json').exists())
                            before=(receiver/'pre-send.json').read_bytes()
                            with self.assertRaisesRegex(ValueError,'already used'):b.validated_selected_boundary(config,child.pid,{},0,publish)
                            self.assertEqual(before,(receiver/'pre-send.json').read_bytes())
                        else:
                            with self.assertRaises((ValueError,OSError)):
                                b.validated_selected_boundary(config,child.pid,dict(occurrence=1),1 if case=='tracer' else 0,publish)
                            self.assertFalse((receiver/'pre-send.json').exists())
                        rows=[json.loads(line) for line in events.read_text().splitlines()] if events.exists() else []
                        records=[row['diagnostic'] for row in rows]
                        for row in rows:
                            self.assertEqual(row['thread'],key);self.assertEqual(row['selected_thread'],key)
                            self.assertEqual(row['process_birth'],stat['birth']);self.assertEqual(row['thread_birth'],stat['birth'])
                            self.assertEqual(row['occurrence'],1)
                        if case=='diagnostic-truncated':
                            self.assertEqual(len(records),1);record=records[0]
                            self.assertIn('diagnostic truncated',record['identity_error'])
                            self.assertFalse(record['diff_complete']);self.assertFalse(record['required_rows_complete'])
                            self.assertFalse(record['backing_identity_revalidated'])
                            self.assertEqual(record['selected_maps'],selection['identity']['maps'])
                            self.assertEqual(record['stopped_maps'],Path('/proc',str(child.pid),'maps').read_text())
                            self.assertTrue(any(len(line)>1024 for line in record['stopped_maps'].splitlines()))
                            for name in ('selected','stopped'):
                                self.assertEqual(record[name+'_sha256'],hashlib.sha256(record[name+'_maps'].encode()).hexdigest())
                        (folder/'selection.json').write_text(json.dumps(selection,indent=2))
                        (folder/'phases.json').write_text(json.dumps(phases,indent=2))
                        (folder/'stopped.json').write_text(json.dumps(records,indent=2))
                        if case in ('add','remove-unrelated'):
                            self.assertEqual(records[0]['classification'],'unrelated-map-change-required-identity-unchanged')
                            self.assertTrue(records[0]['backing_identity_revalidated'])
                            self.assertNotEqual(records[0]['stopped_maps'],records[0]['selected_maps'])
                finally:
                    child.kill();child.wait();child.stdin.close();child.stdout.close()
        print('real selection-to-stop evidence: '+str(out),flush=True)

    def test_descriptor_mount_reconciliation_refuses_mismatch_and_ambiguity(self):
        from unittest.mock import patch
        from tools import observe_filesystem_identity_bootstrap as b
        with tempfile.TemporaryFile() as f:
            f.write(b'A'*8192);f.flush();st=os.fstat(f.fileno())
            row=['1000-2000','r-xp','0','fe:fe',str(st.st_ino),'/image']
            for mountinfo,reason in [(b'7 1 1:2 / / rw - ext4 none rw\n','device/inode'),(b'7 1 254:254 / / rw - ext4 none rw\n7 1 1:2 / / rw - ext4 none rw\n','ambiguous')]:
                with patch.object(b,'selection_read',side_effect=[b'mnt_id: 7\n',mountinfo,mountinfo]):
                    with self.assertRaisesRegex(ValueError,reason):b.selected_backing(f,row,os.getpid(),time.monotonic()+1)
            info=b'7 1 254:254 / / rw - ext4 none rw\n';receipt={}
            with patch.object(b,'selection_read',side_effect=[b'mnt_id: 7\n',info,info]):
                b.selected_backing(f,row,os.getpid(),time.monotonic()+1,receipt)
            self.assertEqual(receipt['reconciled_devices'],[[254,254]])

    def test_current_fresh_child_wins_without_stale_log_identity(self):
        from unittest.mock import patch
        from tools import observe_filesystem_identity_bootstrap as b
        joined=dict(guest=49,request={},spawn={})
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)
            def candidate(proc,*args):
                if proc.name=='205':raise ProcessLookupError('stale hint absent')
                return {}
            with patch.object(b,'selection_read',return_value=b'{}'),patch.object(b,'selected_child_request',return_value=joined),patch.object(Path,'iterdir',return_value=iter([Path('/proc/205'),Path('/proc/179')])),patch.object(b,'selected_candidate',side_effect=candidate),patch.object(b,'authenticate_selected',return_value=(dict(pid=179),{})):
                b.selection_worker(target,target,time.monotonic()+1)
            self.assertEqual(json.loads((target/'worker-result.json').read_text())['selection']['pid'],179)
            self.assertIn('current-proc',(target/'phases.jsonl').read_text())

    def test_slow_worker_deadline_cancels_and_reaps(self):
        from tools import observe_filesystem_identity_bootstrap as b
        def slow(out,target,deadline):
            (target/'phases.jsonl').write_text('read-start\n')
            time.sleep(10)
            (target/'escaped').write_text('bad')
        with tempfile.TemporaryDirectory() as d:
            start=time.monotonic();result=b.bounded_selection(Path(d),Path(d),start+.15,worker=slow)
            self.assertIsNone(result['selection']);self.assertLess(time.monotonic()-start,1.5)
            coverage=json.loads((Path(d)/'coverage.json').read_text())
            self.assertTrue(coverage['cancelled']);self.assertTrue(coverage['reaped']);self.assertFalse((Path(d)/'escaped').exists())
            with self.assertRaises(ProcessLookupError):os.kill(coverage['worker_pid'],0)


class BootstrapObserverTests(unittest.TestCase):
    def test_configuration_file_hash_refuses_changes(self):
        from unittest.mock import patch
        from tools.observe_filesystem_identity_bootstrap import bootstrap_config, bootstrap_command
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'config.json';p.write_text('{"padding":"'+'x'*150000+'"}')
            command=bootstrap_command(p,123)
            env=dict(v.split('=',1) for v in command[1:3])
            with patch.dict(os.environ,env):
                self.assertEqual(len(bootstrap_config()['padding']),150000)
                p.write_text('{}')
                with self.assertRaisesRegex(ValueError,'configuration file hash mismatch'):bootstrap_config()

    def test_selected_header_keeps_precall_size_separate_from_send_size(self):
        from tools.observe_filesystem_identity_bootstrap import selected_header_valid
        entry=dict(site=dict(sha256='c0639e7f383a6f04caa1111d7aa5ce0b0fc66769e77c6ae1f44fe16cf73cdd61'),caller_bytes='e8bf970000',send=24,receive=56,port=5123,options=0x314003,caller_auth=dict(sha256='0d730187419b58ca5f5f86c57eb2f4295f302b288b4c1b8b0ba4470006b284eb',file_offset=23635,instruction_bytes='89c38d83feffffef83f80e0f872f0100'),packet=dict(hex='1315000000000000031300000314000000000000ff030000',size=0,bits=0x1513,remote=4867,local=5123,id=1023))
        self.assertTrue(selected_header_valid(entry))
        for bad in [{**entry,'send':23},{**entry,'options':2},{**entry,'caller_auth':{'error':'unverified'}},{**entry,'packet':{**entry['packet'],'remote':0}},{**entry,'packet':{**entry['packet'],'bits':0x80001513}}]:
            self.assertFalse(selected_header_valid(bad))

    def test_child_join_environment_keeps_only_evidence_reference(self):
        from tools.observe_filesystem_identity_bootstrap import child_join_reference
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'selection.json';p.write_text('x'*200000)
            ref=child_join_reference(dict(guest=45,pid=173,birth='1',identity='x'*200000),p)
            self.assertLess(len(json.dumps(ref)),1000)
            self.assertEqual(ref['sha256'],hashlib.sha256(p.read_bytes()).hexdigest())
            self.assertNotIn('identity',ref)

    def test_child_sites_choose_containing_mapping(self):
        from unittest.mock import patch,Mock
        from tools.observe_filesystem_identity_bootstrap import configure_selected_child
        maps='1000-2000 r-xp 00000000 00:01 1 /libsystem_kernel.dylib\n3000-4000 r-xp 00009000 00:01 1 /libsystem_kernel.dylib'
        macho=Mock(data=b'abcd',symbols={'_dserver_rpc_mach_msg_overwrite':16,'_mach_msg':32,'_mach_msg_overwrite':48})
        macho.file_offset.side_effect=lambda vm:vm
        stat=Path('/proc/self/stat').read_text()
        with patch('pathlib.Path.read_text',lambda p:maps if p.name=='maps' else stat),patch('pathlib.Path.read_bytes',return_value=b'abcd'+b'0'*100),patch('xsim.macho.MachO',return_value=macho):
            with self.assertRaisesRegex(ValueError,'image pin mismatch'):
                configure_selected_child(os.getpid(),'/unused')


    def test_pinned_production_selected_route_and_refusals(self):
        from unittest.mock import patch
        from tools.observe_filesystem_identity_bootstrap import configure_selected_child, selected_wire_route
        from xsim.macho import MachO
        image=ROOT/'.cache/large/filesystem-identity-recipient-route-20261029-r2/narrow-candidate/libsystem_kernel.dylib'
        raw=image.read_bytes();m=MachO(raw);base=raw.find(m.data[:32])
        text=Path.read_text;binary=Path.read_bytes
        maps='100000-200000 r-xp 00000000 00:01 1 /libsystem_kernel.dylib'
        def get_text(p,*a,**kw):return maps if p.name=='maps' else text(p,*a,**kw)
        def get_bytes(p,*a,**kw):return raw if str(p).startswith('/proc/') else binary(p,*a,**kw)
        with patch('pathlib.Path.read_text',get_text),patch('pathlib.Path.read_bytes',get_bytes):
            config=configure_selected_child(os.getpid(),'/unused')
        expected=[0x6a85c,0x6a861,0x6a8d7,0x6a8dc]
        self.assertTrue(config['selected_wire'])
        self.assertEqual([v['address'] for v in config['wire_sites']],[0x100000+base+m.file_offset(v) for v in expected])
        def read(vm,n):return raw[base+m.file_offset(vm):base+m.file_offset(vm)+n]
        for vm in [0x791c6,0x6a855,0x6a85c,0x4df42,0x6a8d7]:
            with self.subTest(vm=vm),self.assertRaisesRegex(ValueError,'route'):
                selected_wire_route(lambda v,n: b'X'*n if v==vm else read(v,n),lambda v:v)
        maps='100000-150000 r-xp 00000000 00:01 1 /libsystem_kernel.dylib'
        with patch('pathlib.Path.read_text',get_text),patch('pathlib.Path.read_bytes',get_bytes):
            with self.assertRaisesRegex(ValueError,'incomplete'):
                configure_selected_child(os.getpid(),'/unused')

    def test_selected_child_requires_successful_same_pid_before_705(self):
        import struct
        from tools.observe_filesystem_identity_bootstrap import selected_child_request
        request=dict(kind='completion705',unix=20,entry=dict(request=dict(hex=(b'\0'*32+struct.pack('<i',51)).hex())))
        spawn=dict(kind='producer_api_return',unix=19,eax=0,pid_hex=struct.pack('<i',51).hex())
        self.assertEqual(selected_child_request([request],[spawn])['guest'],51)
        for change in [dict(eax=1),dict(unix=21),dict(pid_hex=struct.pack('<i',50).hex())]:
            self.assertIsNone(selected_child_request([request],[{**spawn,**change}]))
        self.assertIsNone(selected_child_request([request],[]))

    def test_submission_refuses_wrong_object_event_value_target(self):
        from tools.observe_filesystem_identity_bootstrap import submission_abi
        r=dict(rdi=100,rbx=100,rsi=5,rdx=0)
        submission_abi(r,dict(object=100),200,200)
        for field,value in [('rdi',101),('rbx',101),('rsi',4),('rdx',1)]:
            with self.assertRaises(ValueError):submission_abi({**r,field:value},dict(object=100),200,200)
        with self.assertRaises(ValueError):submission_abi(r,dict(object=100),201,200)

    def test_host_config_ignores_nonfile_executable_mapping(self):
        from unittest.mock import patch, Mock
        from tools.observe_filesystem_identity_bootstrap import configure
        stat=Path('/proc/self/stat').read_text()
        maps='1000-2000 r-xp 00000000 00:01 1 /usr/lib/system/libsystem_kernel.dylib\n2000-3000 r-xp 00000000 00:01 2 /sbin/launchd\n3000-4000 r-xp 00000000 00:00 0 [vdso]\n4000-5000 r-xp 00000000 00:01 3 /usr/lib/system/libsystem_info.dylib'
        macho=Mock(data=b'abcd',symbols={k:0 for k in ['_dserver_rpc_mach_msg_overwrite','_kevent','_kevent64','_kevent_qos','_kevent_id','_mach_port_get_attributes','_mportset_callback','_job_start','_job_start_child','_runtime_fork','_posix_spawn','__exit','_execve','_open','_read','_geteuid','_getpwuid','_si_search','_si_user_byuid','_search_user_byuid','_search_item_bynumber','_search_get_module','_cache_user_byuid','_file_user_byuid','_ds_user_byuid','__fsi_get_user','__fsi_get_line','__fsi_parse_user','__ds_running','__od_running','__ds_item']})
        macho.file_offset.return_value=0
        def read(path):
            self.assertNotIn('[vdso]',str(path));return b'abcd'
        with patch('pathlib.Path.read_text',lambda path:maps if path.name=='maps' else stat),patch('pathlib.Path.read_bytes',read),patch('xsim.macho.MachO',return_value=macho):
            config=configure(os.getpid(),'/unused',host=True)
        self.assertEqual(len(config['sites']),31)
        self.assertIn('/sbin/launchd',config['images'])

    def test_child_capture_stays_inside_parent_window(self):
        from tools.observe_filesystem_identity_bootstrap import child_capture_seconds
        for elapsed in [0,30,90,124,130]:
            seconds=child_capture_seconds(elapsed)
            self.assertLessEqual(elapsed+seconds+10,145)
            self.assertGreaterEqual(seconds,1)

    def test_child_log_pid_join_is_exact(self):
        from tools.observe_filesystem_identity_bootstrap import child_log_pids
        self.assertEqual(child_log_pids('from PID 159 (47), TID 159 (47)\nfrom PID 47 (147),\nfrom PID 160 (48),',47),[159])

    def test_missing_backing_site_is_refused(self):
        from tools.observer_mapped_image import checked_image_site
        with self.assertRaisesRegex(ValueError,'no executable image'):
            checked_image_site(os.getpid(),'','/missing',1,'0'*64,lambda a,n:b'')

    def test_external_interrupt_detaches(self):
        self.qualify(timed=True)

    def test_transport_callback_and_signal_fault(self):
        self.qualify(timed=False)

    def test_timestamped_terminal_alarm(self):
        self.qualify(timed=False,alarm=True)

    def qualify(self,timed,launched=False,alarm=False):
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as d:
            out=Path(d);src=out/'fixture.c';binary=out/'fixture'
            src.write_text(r'''
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/prctl.h>
#include <unistd.h>
volatile sig_atomic_t count;
void h(int s){count++;}
__attribute__((noinline)) void dispatch_call4(void *ctx,long a,long b,long c,void (*fn)(void)){fn();}
__attribute__((noinline)) void dispatch_call(void *ctx,void (*fn)(void)){fn();}
__attribute__((noinline)) long transport(void *p,long o,long s,long r,long port,long timeout,long pad,void *rcv){return 0;}
__attribute__((noinline)) long mach_api(void *p,long o,long s,long r,long port,long timeout,long pad,void *rcv){return transport(p,o,s,r,port,timeout,pad,rcv);}
__attribute__((noinline)) long mach_overwrite(void *p,long o,long s,long r,long port,long timeout,long pad,void *rcv){return mach_api(p,o,s,r,port,timeout,pad,rcv);}
__attribute__((noinline)) long event64(long k,void*c,long n,void*e,long cap,long flags){((uint64_t*)e)[0]=6151;return 1;}
__attribute__((noinline)) long attrs(long task,long name,long flavor,void*info,unsigned*count){return 5;}
__attribute__((noinline)) void handler(void*ctx,void*event){}
__attribute__((noinline)) long spawn(void*p,char*path,void*a,void*b,void*c,void*d){return 13;}
__attribute__((noinline)) void child_exit(long code){}
__attribute__((noinline)) long operation(long value){return value+1;}
__attribute__((noinline)) long exec(char*path){return -1;}
__attribute__((noinline)) void callback(void){count++;}
__attribute__((noinline)) long producer_reply(long port,long status,long pid){return 7;}
long policy(void){return 153;}
long create(long a,long b,long c,long d,long e,long f,long g,int *out){*out=153;return 0;}
__asm__(".text\n.global create_start\ncreate_start:\npush %rbp\nmov %rsp,%rbp\nsub $16,%rsp\nmov %rdi,8(%rsp)\n.global producer_create\nproducer_create: call create\n.global producer_start\nproducer_start: call policy\n.global producer_or\nproducer_or: nop\n.global producer_null\nproducer_null: nop\nleave\nret\n");
void create_start(int *out);
long api(long a,long b,long c,long d,long e,long f,long g,long h,long i,long j,int *pid){return 153;}
__attribute__((noinline)) void producer704(uint32_t *request,uint32_t *reply){
void *table[14]={0};table[13]=policy;long result;
__asm__ volatile("sub $16,%%rsp; movq $0,(%%rsp); .global producer_policy; producer_policy: call *0x68(%%rax); add $16,%%rsp":"=a"(result):"a"(table):"rcx","rdx","rsi","rdi","r8","r9","r10","r11","memory");
int output=0;create_start(&output);
reply[1]=40;reply[5]=804;reply[8]=result|0xc000;reply[9]=-1;
}
__asm__(".text\n.global api_wrapper\napi_wrapper:\npush %rbp\nmov %rsp,%rbp\nsub $192,%rsp\nlea api(%rip),%rax\nmov %rax,-96(%rbp)\nmov %rdi,32(%rsp)\n.global producer_api_call\nproducer_api_call: call *-96(%rbp)\nleave\nret\n");

void api_wrapper(int *pid);
long completion_value(long a,long b,int *out){if(out)*out=42;return 35;}
__asm__(".text\n.global completion_calls\ncompletion_calls:\npush %rbp\nmov %rsp,%rbp\nsub $32,%rsp\nmov %rdi,-8(%rbp)\nxor %edx,%edx\n.global completion_context_call\ncompletion_context_call: call policy\n.global completion_lookup_call\ncompletion_lookup_call: call policy\n.global completion_lock_call\ncompletion_lock_call: call policy\nmov -8(%rbp),%rdx\n.global completion_result_call\ncompletion_result_call: call completion_value\nleave\nret\n");
long completion_calls(int *out);
char owner[600];
__asm__(".text\n.global retain_wrapper\nretain_wrapper:\npush %rbx\npush %r14\nmov %rdi,%rbx\nmov %esi,%r14d\n.global completion_retain\ncompletion_retain: mov %r14d,0x13c(%rbx)\n.global completion_readback\ncompletion_readback: nop\npop %r14\npop %rbx\nret\n.global consume_wrapper\nconsume_wrapper:\n.global completion_wake_entry\ncompletion_wake_entry:\npush %rbp\nmov %rsp,%rbp\npush %rbx\nsub $24,%rsp\nmov %rdi,%rbx\n.global completion_consume\ncompletion_consume: mov 0x13c(%rbx),%eax\nmovl $0,0x13c(%rbx)\n.global completion_cleared\ncompletion_cleared: nop\nlea -16(%rbp),%rdx\n.global completion_status_call\ncompletion_status_call: call completion_value\nadd $24,%rsp\npop %rbx\nleave\nret\n");
__asm__(".text\n.global wake_wrapper\nwake_wrapper:\npush %rbx\nmov %rdi,%rbx\n.global completion_wake_call\ncompletion_wake_call: call *0x1f0(%rbx)\npop %rbx\nret\n");
__asm__(".text\n.global submit_wrapper\nsubmit_wrapper:\npush %rbx\nmov %rdi,%rbx\nmov $5,%esi\nxor %edx,%edx\n.global completion_submit_call\ncompletion_submit_call: call completion_submit_entry\npop %rbx\nret\n.global completion_submit_entry\ncompletion_submit_entry:\npush %rbx\nmov %rdi,%rbx\ntest %rbx,%rbx\nje completion_submit_empty\n.global completion_submit_nonnull\ncompletion_submit_nonnull: call wake_wrapper\n.global completion_submit_empty\ncompletion_submit_empty: pop %rbx\nret\n");
void submit_wrapper(void*);
void wake_wrapper(void*);void retain_wrapper(void*,int);void consume_wrapper(void*);
__attribute__((noinline)) long completion_operation(long a,long b,long pid,int *out){return completion_calls(out);}
__attribute__((noinline)) long completion705(uint32_t *request,uint32_t *reply){int out=0;long r=completion_operation(1,request[2],request[8],&out);retain_wrapper(owner,request[2]);reply[1]=40;reply[5]=805;reply[8]=r;reply[9]=out;return r;}
__attribute__((noinline)) long completion805(long port,long status,long result){return 9;}
__asm__(".text\n.global wait_wrapper\nwait_wrapper:\npush %rbp\nmov %rsp,%rbp\nsub $112,%rsp\nlea completion_value(%rip),%rax\nmov %rax,-104(%rbp)\nmov %rdi,%rdx\n.global completion_wait_call\ncompletion_wait_call: call *-104(%rbp)\nleave\nret\n");
void wait_wrapper(int *out);

int main(int argc,char **argv){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,h);signal(SIGTRAP,h);
FILE *f=fopen(argv[1],"w");fclose(f);while(access(argv[2],F_OK))usleep(1000);
uint32_t msg[6]={0,24,123,456,0,705};mach_overwrite(msg,3,24,24,456,0,0,msg);
uint32_t req[6]={0,24,123,456,0,704},reply[10]={0};producer704(req,reply);producer_reply(123,0,45);int pid=-1;api_wrapper(&pid);
uint32_t waitreq[9]={0,36,789,456,0,705,0,0,45},waitreply[10]={0};completion705(waitreq,waitreply);*(void**)(owner+0x1f0)=consume_wrapper;submit_wrapper(owner);completion805(789,0,42);int waitout=-1;wait_wrapper(&waitout);
operation(41);uint64_t ev[6]={0};event64(1,0,0,ev,1,0);unsigned cnt=10;attrs(1,5899,2,ev,&cnt);handler(0,ev);
spawn(0,"/synthetic/missing",0,0,0,0);exec("/synthetic/exec");child_exit(37);
dispatch_call(0,callback);dispatch_call4(0,1,2,3,callback);
void *block[3]={0,0,callback};
__asm__ volatile("mov %0,%%rdi; .global callback_call; callback_call: call *16(%%rdi)"::"r"(block):"rdi","rax","rcx","rdx","rsi","r8","r9","r10","r11","memory");
raise(SIGRTMIN+1);__asm__ volatile("int3");printf("handled=%d\n",count);fflush(stdout);*(volatile int*)0=1;}
''')
            if alarm:src.write_text(src.read_text().replace('*(volatile int*)0=1', 'raise(SIGALRM)'))
            subprocess.run(['gcc','-g','-O0','-no-pie','-fno-omit-frame-pointer',str(src),'-o',str(binary)],check=True,capture_output=True)
            symbols={r.split()[2]:int(r.split()[0],16) for r in subprocess.check_output(['nm',str(binary)],text=True).splitlines() if len(r.split())==3}
            ready=out/'ready';go=out/'go'
            p=subprocess.Popen([str(binary),str(ready),str(go)],stdout=subprocess.PIPE,stderr=subprocess.PIPE) if not launched else None
            if launched=='attach':
                launcher=out/'launcher';launchsrc=out/'launcher.c'
                launchsrc.write_text('#include <sys/prctl.h>\n#include <sys/wait.h>\n#include <unistd.h>\nint main(int c,char**v){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);while(access(v[1],F_OK))usleep(1000);if(!fork()){execv(v[2],v+2);_exit(9);}int s;wait(&s);return 0;}')
                subprocess.run(['gcc',str(launchsrc),'-o',str(launcher)],check=True,capture_output=True)
                p=subprocess.Popen([str(launcher),str(out/'staging-go'),str(binary),str(ready),str(go)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)

            try:
                deadline=time.monotonic()+5
                while not launched and not ready.exists() and time.monotonic()<deadline:time.sleep(.01)
                self.assertTrue(launched or ready.exists())
                raw=Path('/proc',str(p.pid),'stat').read_text() if p else '() '+'0 '*20;pin=hashlib.sha256(binary.read_bytes()).hexdigest()
                config=dict(pid=p.pid if p else 0,starttime=raw[raw.rindex(')')+2:].split()[19],directory=d,seconds=.3 if timed else 8,fixture_go=None if timed else str(go),images={str(binary):dict(sha256=pin,aliases=[str(binary)])},select_705=True,select_dispatch_path=str(binary),sites=[*[dict(address=symbols[n],name=n) for n in ['completion_submit_call','completion_submit_entry','completion_submit_nonnull','completion_submit_empty','completion_wake_call','completion_wake_entry','completion_retain','completion_readback','completion_consume','completion_cleared','completion_status_call','completion705','completion_operation','completion_context_call','completion_lookup_call','completion_lock_call','completion_result_call','completion805','completion_wait_call','producer_reply','producer_create','producer_start','producer_or','producer_null']],dict(address=symbols['producer704'],name='producer704'),dict(address=symbols['producer_policy'],name='producer_policy'),dict(address=symbols['producer_api_call'],name='producer_api_call'),dict(address=symbols['dispatch_call4'],name='dispatch_call4'),dict(address=symbols['dispatch_call'],name='dispatch_call'),dict(address=symbols['operation'],name='operation_fixture'),dict(address=symbols['transport'],name='transport'),dict(address=symbols['mach_api'],name='mach_api'),dict(address=symbols['mach_overwrite'],name='mach_overwrite'),dict(address=symbols['callback_call'],name='block_call'),dict(address=symbols['event64'],name='event64'),dict(address=symbols['attrs'],name='attrs'),dict(address=symbols['handler'],name='handler'),dict(address=symbols['spawn'],name='spawn'),dict(address=symbols['exec'],name='exec'),dict(address=symbols['child_exit'],name='child_exit')])
                if launched:
                    # No target polling or attach: GDB owns the process before main.
                    config['fixture_go']=str(go)
                    launch=dict(helper=str(binary),sha256=pin,directory=d,mapped_suffix=str(binary),fixture_vm=symbols['main'],fixture_config=config)
                    args=['--args',str(binary),str(ready),str(go)]
                    if launched=='attach':
                        launch.update(attach=True,staging_go=str(out/'staging-go'));args=['-p',str(p.pid)]
                    result=subprocess.run(['gdb','-q','-nx','-batch','-x',str(ROOT/'tools/observe_filesystem_identity_helper.py')]+args,env={**os.environ,'XSIM_HELPER_LAUNCH':json.dumps(launch)},capture_output=True,text=True,timeout=20)
                    boundary=json.loads((out/'launch-boundary.json').read_text())
                    self.assertTrue(boundary['before_helper_entry'])
                else:
                    result=subprocess.run(['gdb','-q','-nx','-batch','-p',str(p.pid),'-x',str(ROOT/'tools/observe_filesystem_identity_bootstrap.py')],env={**os.environ,'XSIM_BOOTSTRAP_CONFIG':json.dumps(config)},capture_output=True,text=True,timeout=20)
                self.assertEqual(result.returncode,0,result.stderr)
                rows=[json.loads(l) for l in (out/'events.jsonl').read_text().splitlines()]
                self.assertFalse([r for r in rows if r['kind']=='error'],result.stdout+result.stderr+str(rows))
                kinds=[r['kind'] for r in rows]
                if timed:
                    self.assertIn('detach',kinds);self.assertIn(2,[r['signal'] for r in rows if r['kind']=='signal'])
                    go.touch();stdout,stderr=p.communicate(timeout=5)
                    self.assertEqual(p.returncode,-11,stderr);self.assertIn(b'handled=5',stdout)
                    return
                for kind in ['parent_dispatch','parent_dispatch_return','transport_entry','transport_return','callback_entry','callback_return']:self.assertIn(kind,kinds)
                self.assertIn('terminal_signal' if alarm else 'detach',kinds)
                if alarm:
                    terminal=next(r for r in rows if r['kind']=='terminal_signal')
                    self.assertEqual(terminal['signal'],14)
                    self.assertEqual(terminal['pid'],config['pid'])
                    self.assertEqual(terminal['starttime'],config['starttime'])
                    self.assertTrue(terminal['namespace'])
                    self.assertGreater(terminal['unix'],next(r for r in rows if r['kind']=='completion_wake_entry')['unix'])
                self.assertEqual(next(r for r in rows if r['kind']=='spawn_return')['result'],13)
                self.assertEqual(next(r for r in rows if r['kind']=='child_exit_entry')['entry']['args']['rdi'],37)
                attr=next(r for r in rows if r['kind']=='attrs_return');self.assertEqual(attr['result'],5);self.assertIsNone(attr['info']);self.assertIsNone(next(r for r in rows if r['kind']=='handler_return')['result'])
                event=next(r for r in rows if r['kind']=='event_return');self.assertEqual(event['result'],1);self.assertEqual(len(bytes.fromhex(event['bytes'])),48);self.assertEqual(int.from_bytes(bytes.fromhex(event['bytes'])[:8],'little'),6151)
                entry=next(r for r in rows if r['kind']=='transport_entry')['entry']
                self.assertEqual(entry['packet']['id'],705)
                for api_name in ['transport','mach_api','mach_overwrite']:
                    returned=next(r for r in rows if r['kind']==api_name+'_return')
                    self.assertEqual(returned['entry']['api'],api_name)
                    self.assertEqual(returned['entry']['packet']['hex'],entry['packet']['hex'])
                    self.assertEqual(returned['result'],0)
                operation=next(r for r in rows if r['kind']=='operation_return');self.assertEqual(operation['result'],42)
                self.assertEqual(operation['entry']['args']['rdi'],41)
                producer=next(r for r in rows if r['kind']=='producer704_return')
                self.assertEqual(int.from_bytes(bytes.fromhex(producer['reply']['hex'])[32:36],'little'),49305)
                policy=next(r for r in rows if r['kind']=='producer_policy_return')
                self.assertEqual(policy['registers']['rax'],153)
                policy_entry=next(r for r in rows if r['kind']=='producer_policy')
                self.assertEqual(bytes.fromhex(policy_entry['stack_hex'])[:8],b'\0'*8)
                creation=next(r for r in rows if r['kind']=='producer_create_return')
                self.assertEqual(creation['registers']['rax'],0);self.assertEqual(creation['output_hex'],'99000000')
                self.assertEqual(next(r for r in rows if r['kind']=='producer_start_return')['registers']['rax'],153)
                self.assertIn('producer_or',kinds);self.assertIn('producer_null',kinds)
                api=next(r for r in rows if r['kind']=='producer_api_return')
                sender=next(r for r in rows if r['kind']=='producer_reply_return')
                self.assertEqual(sender['registers']['rax'],7)
                self.assertEqual(sender['entry']['registers']['rdi'],123)
                self.assertEqual(sender['entry']['registers']['rsi'],0)
                self.assertEqual(sender['entry']['registers']['rdx'],45)
                self.assertEqual(api['eax'],153);self.assertEqual(api['pid_hex'],'ffffffff')
                self.assertEqual(api['entry']['pid_before'],'ffffffff')
                for name in ['completion705','completion_operation','completion_context_call','completion_lookup_call','completion_lock_call','completion_result_call','completion805','completion_wait_call','completion_wake_call','completion_wake_entry','completion_submit_call','completion_submit_entry']:
                    self.assertIn(name,kinds);self.assertIn(name+'_return',kinds)
                for kind,value in [('completion_retain',0),('completion_readback',789),('completion_consume',789),('completion_cleared',0)]:
                    observed=next(r for r in rows if r['kind']==kind)
                    self.assertEqual(int.from_bytes(bytes.fromhex(observed['entry']['field_hex']),'little'),value)
                    self.assertEqual(observed['entry']['owner']['reply_name'],789)
                submitted=next(r for r in rows if r['kind']=='completion_submit_entry')['entry']
                self.assertEqual(submitted['return_address'],submitted['caller']['registers']['rip']+5)
                self.assertEqual(submitted['registers']['rdi'],submitted['owner']['object'])
                self.assertIn('completion_submit_nonnull',kinds)
                wake=next(r for r in rows if r['kind']=='completion_wake_entry')['entry']
                self.assertEqual(wake['registers']['rdi'],wake['owner']['object'])
                self.assertEqual(wake['caller']['target'],wake['registers']['rip'])
                self.assertEqual(wake['owner']['reply_name'],789)
                self.assertEqual(next(r for r in rows if r['kind']=='completion_status_call_return')['output_hex'],'2a000000')
                completed=next(r for r in rows if r['kind']=='completion705_return')
                self.assertEqual(completed['reply']['id'],805)
                self.assertEqual(completed['entry']['request']['id'],705)
                self.assertEqual(next(r for r in rows if r['kind']=='completion_result_call_return')['output_hex'],'2a000000')
                waited=next(r for r in rows if r['kind']=='completion_wait_call_return')
                self.assertEqual(waited['registers']['rax'],35);self.assertEqual(waited['output_hex'],'2a000000')
                self.assertEqual([r['signal'] for r in rows if r['kind']=='signal'],[5,14] if alarm else [5,11])
                if p:
                    stdout,stderr=p.communicate(timeout=5)
                    self.assertEqual(p.returncode,0 if launched=='attach' else (-14 if alarm else -11),stderr);self.assertIn(b'handled=5',stdout)
                else:self.assertIn('handled=5',result.stdout)
            finally:
                if p and p.poll() is None:p.kill();p.wait()

    def test_real_selected_seven_argument_success_refusals_and_signals(self):
        # Keep every preparation's executable, debugger streams and events.
        for case in ['success','id','options','send','remote','local','disposition','complex','caller','alarm','detach']:
            with self.subTest(case=case):
                self.selected_fixture(case)

    def test_wire_metadata_bounds_and_output_refusals(self):
        import struct
        from tools.observe_filesystem_identity_bootstrap import wire_message
        blocks={100:struct.pack('<QI4xQQQQI4x',0,0,200,1,0,0,0),200:struct.pack('<QQ',300,80),300:b'x'*80}
        def memory(a,n):return blocks[a][:n]
        before=wire_message(memory,100,0)
        after=wire_message(memory,100,7,before)
        self.assertEqual(after['iovecs'][0]['hex'],(b'x'*7).hex())
        self.assertEqual(wire_message(memory,100,0,before)['iovecs'][0]['hex'],'')
        blocks[200]=struct.pack('<QQ',301,80)
        with self.assertRaisesRegex(ValueError,'iovec changed'):wire_message(memory,100,0,before)
        blocks[100]=struct.pack('<QI4xQQQQI4x',0,0,200,17,0,0,0)
        with self.assertRaisesRegex(ValueError,'bound exceeded'):wire_message(memory,100,0)

    def test_real_selected_wire_socket_frames_and_pending(self):
        for case in ['success','negative','invalid','short','receive_error','stack','selection','ceiling','pending','alarm','birth','hash','caller','id']:
            with self.subTest(case=case):self.selected_fixture(case,wire=True)

    def selected_fixture(self,case,wire=False,backend_directory=None):
        import struct
        out=Path(tempfile.mkdtemp(prefix='selected-notify-fixture-',dir='/mnt/DATA/xsim-linux-cache'))
        binary=out/'fixture';src=out/'fixture.c'
        src.write_text(r'''
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/prctl.h>
#include <unistd.h>
volatile sig_atomic_t count;
void h(int s){count++;}
uint32_t response[14]={0,56,0,0,0,1123};
__attribute__((noinline)) long transport(void *p,long o,long s,long r,long port,long timeout,long notify,void *rcv){
((uint32_t*)rcv)[5]=1123; return 0;}
__attribute__((noinline)) long mach_overwrite(void *p,long o,long s,long r,long port,long timeout,long notify,void *rcv){
long result=transport(p,o,s,r,port,timeout,notify,rcv); ((uint32_t*)p)[5]=2123; return result+7;}
__attribute__((noinline)) long mach_api(void *p,long o,long s,long r,long port,long timeout,long notify){
long result=mach_overwrite(p,o,s,r,port,timeout,notify,response); ((uint32_t*)p)[5]=3123; return result+10;}
__asm__(".text\n.global invoke\ninvoke:\npush %rbp\nmov %rsp,%rbp\nsub $16,%rsp\nmovq $99,(%rsp)\ncall mach_api\n.global selected_return\nselected_return: leave\nret\n");
long invoke(void*,long,long,long,long,long);
int main(int argc,char**argv){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,h);signal(SIGTRAP,h);
FILE *f=fopen(argv[1],"w");fclose(f);while(access(argv[2],F_OK))usleep(1000);
uint32_t p[14]={0x1513,0,9123,9379,0,1023};long opts=0x314003,send=24;
int mode=atoi(argv[3]);
if(mode==1)p[5]=1022;if(mode==2)opts=3;if(mode==3)send=23;
if(mode==4)p[2]=0;if(mode==5)p[3]=0;if(mode==6)p[0]=0x1413;if(mode==7)p[0]|=0x80000000;
p[5]=200;invoke(p,3,40,56,p[3],0);
for(int i=0;i<2;i++){p[5]=mode==1?1022:1023;printf("api=%ld\n",invoke(p,opts,send,56,p[3],0));}
raise(SIGRTMIN+1);__asm__ volatile("int3");printf("handled=%d\n",count);fflush(stdout);
if(mode==9)raise(SIGALRM);else *(volatile int*)0=1;}
''')

        if wire:
            source=src.read_text().replace('#include <signal.h>', '#define _GNU_SOURCE\n#include <signal.h>\n#include <sys/socket.h>\n#include <sys/syscall.h>\n#include <sys/un.h>\n#include <pthread.h>\n#include <string.h>\n#include <errno.h>')
            start=source.index('__attribute__((noinline)) long transport(')
            end=source.index('__attribute__((noinline)) long mach_overwrite',start)
            source=source[:start]+r"""
long ws(long,void*,long);long wr(long,void*,long);
__asm__(".section .route,\"ax\"\n.org 0x4c9b0\n.global oldws\noldws: push %rbp\nmov %rsp,%rbp\nsub $16,%rsp\nmovl $46,(%rsp)\ncall rawcall\nleave\nret\n"
".org 0x4df42\nrawcall: .byte 0x8b,0x44,0x24,0x08,0x49,0x89,0xca,0x0f,0x05,0xc3\n"
".org 0x6a830\n.global ws\nws: push %rbp\nmov %rsp,%rbp\nsub $16,%rsp\n.org 0x6a855,0x90\nmovl $46,(%rsp)\n.global wire_send_entry\nwire_send_entry: call rawcall\n.global wire_send_return\nwire_send_return: leave\nret\n"
".org 0x6a880\n.global wr\nwr: push %rbp\nmov %rsp,%rbp\nsub $16,%rsp\nmovl $47,(%rsp)\n.org 0x6a8d7,0x90\n.global wire_receive_entry\nwire_receive_entry: call rawcall\n.global wire_receive_return\nwire_receive_return: leave\nret\n"
".org 0x791c6\n.global rpcsend\nrpcsend: call ws\nret\n.text\n");
long rpcsend(long,void*,long);long oldws(long,void*,long);
int sockets[2],pending_mode;pthread_t target;
void *feed(void *unused){usleep(500000);pthread_kill(target,SIGUSR1);usleep(100000);
uint32_t internal[2]={0x052cca11,2};struct iovec other={internal,8};struct msghdr om={.msg_iov=&other,.msg_iovlen=1};ws(sockets[1],&om,0);send(sockets[1],internal,8,0);send(sockets[1],internal,8,0);
if(pending_mode==17)return 0;uint32_t reply[20]={38,0};if(pending_mode==18)reply[1]=-22;if(pending_mode==19)reply[0]=99;send(sockets[1],reply,pending_mode==20?4:80,0);return 0;}
__attribute__((noinline)) long transport(void *p,long o,long s,long r,long port,long timeout,long notify,void *rcv){
if(((uint32_t*)p)[5]==200)return 0;
pending_mode=timeout;socketpair(AF_UNIX,SOCK_DGRAM,0,sockets);int yes=1;setsockopt(sockets[0],SOL_SOCKET,SO_PASSCRED,&yes,sizeof(yes));
struct sigaction sa={0};sa.sa_handler=h;sigaction(SIGUSR1,&sa,0);
uint32_t envelope[14]={38,0,0,2};memcpy(envelope+4,&p,8);
struct sockaddr_un peer={.sun_family=AF_UNIX};snprintf(peer.sun_path+1,sizeof(peer.sun_path)-1,"xsim-fixture-%d",getpid());
if(bind(sockets[1],(struct sockaddr*)&peer,sizeof(peer)))abort();
struct sockaddr_un destination=peer;if(getenv("FIXTURE_BACKEND_SOCKET")){memset(&destination,0,sizeof(destination));destination.sun_family=AF_UNIX;snprintf(destination.sun_path,sizeof(destination.sun_path),"%s",getenv("FIXTURE_BACKEND_SOCKET"));}
struct iovec si={envelope,56};struct msghdr sm={.msg_name=&destination,.msg_namelen=sizeof(destination),.msg_iov=&si,.msg_iovlen=1};
oldws(sockets[0],&sm,0);rpcsend(sockets[0],&sm,0);
if(timeout==22)((uintptr_t*)__builtin_frame_address(0))[1]^=1;
if(timeout==23){FILE*f=fopen(getenv("FIXTURE_SELECTION"),"w");fputs("changed",f);fclose(f);}
rpcsend(sockets[0],&sm,0);
char receive[64],control[128];struct iovec ri={receive,64};struct msghdr rm={.msg_iov=&ri,.msg_iovlen=1,.msg_control=control,.msg_controllen=128};
wr(-1,&rm,0);target=pthread_self();pthread_t t;pthread_create(&t,0,feed,0);
long got=0;for(int i=0;i<5;i++){rm.msg_controllen=128;got=wr(sockets[0],&rm,0);}pthread_join(t,0);
if(timeout==17)wr(sockets[0],&rm,0);
close(sockets[0]);close(sockets[1]);if(timeout==21){wr(-1,&rm,0);return -9;}
if(got<8 || ((uint32_t*)receive)[0]!=38)return -71;
if(((int32_t*)receive)[1])return ((int32_t*)receive)[1];
((uint32_t*)rcv)[5]=1123;return 0;}
"""+source[end:]
            source=source.replace('p[3],0));}', 'p[3],mode>=10?mode+7:0));}')
            src.write_text(source)
        from test_filesystem_identity_receiver import compile_fixture
        compiled=compile_fixture(['gcc','-pthread','-O0','-g','-no-pie','-fno-omit-frame-pointer',str(src),'-o',str(binary),*(['-Wl,--section-start=.route=0x500000'] if wire else [])],source=src,binary=binary,symbols=True)
        symbols=compiled['symbols']
        mode={'success':0,'id':1,'options':2,'send':3,'remote':4,'local':5,'disposition':6,'complex':7,'caller':8,'alarm':9,'detach':10,'pending':10,'birth':0,'hash':0,'negative':11,'invalid':12,'short':13,'receive_error':14,'ceiling':0,'stack':15,'selection':16}[case]
        ready=out/'ready';go=out/'go'
        with (out/'host.stdout').open('wb') as host_out,(out/'host.stderr').open('wb') as host_err:
            p=subprocess.Popen([str(binary),str(ready),str(go),str(mode)],stdout=host_out,stderr=host_err,env={**os.environ,'FIXTURE_SELECTION':str(out/'selection.json'),**({'FIXTURE_BACKEND_SOCKET':str(Path(backend_directory).parent/'socket')} if backend_directory else {})})
        try:
            deadline=time.monotonic()+5
            while not ready.exists() and time.monotonic()<deadline:time.sleep(.01)
            self.assertTrue(ready.exists(),str(out))
            pin=hashlib.sha256(binary.read_bytes()).hexdigest();address=symbols['selected_return']
            data=binary.read_bytes()
            # Non-PIE fixture text is mapped at VA 0x400000 with matching file offset.
            caller=dict(sha256=pin,file_offset=address-0x400000,instruction_bytes=data[address-0x400000:address-0x400000+16].hex())
            if case=='caller':caller['file_offset']+=1
            raw=Path('/proc',str(p.pid),'stat').read_text()
            config=dict(pid=p.pid,starttime=raw[raw.rindex(')')+2:].split()[19],directory=str(out),seconds=.3 if case=='detach' else 5,fixture_go=None if case=='detach' else str(go),images={str(binary):dict(sha256=pin,aliases=[str(binary)])},selected_header_only=True,selected_caller=caller,sites=[dict(name=n,address=symbols[n]) for n in ['mach_api','mach_overwrite','transport']])
            if wire:
                from tools.observe_filesystem_identity_bootstrap import selected_wire_route
                # Same fixed VM layout and route validator as production Mach-O configuration.
                route_offset=next(int(r.split()[5],16) for r in subprocess.check_output(['objdump','-h',str(binary)],text=True).splitlines() if len(r.split())>6 and r.split()[1]=='.route')
                config.update(selected_wire=True,wire_sites=selected_wire_route(lambda vm,n:data[route_offset+vm:route_offset+vm+n],lambda vm:0x500000+vm))
                self.assertEqual(config['wire_sites'][0]['address'],symbols['wire_send_entry'])
                self.assertNotEqual(config['wire_sites'][0]['address'],symbols['oldws'])
                if case=='pending':config['seconds']=2
                if case=='ceiling':config['wire_event_limit']=2
                if case=='birth':config['starttime']='0'
                if case=='hash':config['images'][str(binary)]['sha256']='0'*64
            selection_file=out/'selection.json';selection_file.write_text('frozen selection')
            if backend_directory:
                config['selected_backend']=str(backend_directory)
                config['selected_join']=dict(guest=0,selection=str(selection_file),sha256=hashlib.sha256(selection_file.read_bytes()).hexdigest())
            if wire and case=='selection':config['selected_join']=dict(selection=str(selection_file),sha256=hashlib.sha256(selection_file.read_bytes()).hexdigest())
            if wire:config['fixture_padding']='x'*150000
            (out/'config.json').write_text(json.dumps(config))
            cmd=['gdb','-q','-nx','-batch','-p',str(p.pid),'-x',str(ROOT/'tools/observe_filesystem_identity_bootstrap.py')]
            if wire:
                from tools.observe_filesystem_identity_bootstrap import bootstrap_command
                cmd=bootstrap_command(out/'config.json',p.pid)
                self.assertLess(max(map(len,cmd)),4096)
            started=time.monotonic()
            result=subprocess.run(cmd,env={**os.environ,'XSIM_BOOTSTRAP_CONFIG':json.dumps({} if wire else config),'FIXTURE_SELECTION':str(selection_file)},capture_output=True,timeout=15)
            (out/'gdb.stdout').write_bytes(result.stdout);(out/'gdb.stderr').write_bytes(result.stderr)
            (out/'receipt.json').write_text(json.dumps(dict(command=cmd,exit_code=result.returncode,elapsed=time.monotonic()-started,fixture_sha256=pin)))
            if wire and case in ('birth','hash'):
                self.assertTrue(result.returncode!=0 or 'SHA-256 mismatch' in (out/'events.jsonl').read_text(),str(out));return
            rows=[json.loads(l) for l in (out/'events.jsonl').read_text().splitlines()]
            if case in ['id','options','send','remote','local','disposition','complex','caller']:
                self.assertEqual(len([r for r in rows if r['kind']=='selected_header_refused']),1,str(out))
                self.assertFalse([r for r in rows if r['kind']=='mach_api_entry'],str(out))
                self.assertIn('detach',[r['kind'] for r in rows],str(out));return
            if wire and case in ('stack','selection'):
                self.assertIn('wire saved caller stack changed' if case=='stack' else 'wire selection receipt changed',str(rows));return
            if wire and case=='ceiling':
                self.assertIn('wire event ceiling',str(rows));return
            self.assertFalse([r for r in rows if r['kind']=='error'],str(out))
            if case=='detach':
                self.assertIn('detach',[r['kind'] for r in rows]);go.touch();return
            entries=[r['entry'] for r in rows if r['kind']=='mach_api_entry']
            if wire:
                self.assertEqual(len(entries),1 if case=='pending' else 2,str(out))
                self.assertEqual(next(r for r in rows if r['kind']=='wire_stage')['active_sites'],4)
                returns=[r for r in rows if r['kind']=='wire_return']
                expected=[56,56,-9,-4,8,8,8]+([] if case=='pending' else [4 if case=='short' else 64])+([-9] if case=='receive_error' else [])
                self.assertEqual([r['result'] for r in returns],expected*(1 if case=='pending' else 2),str(out))
                self.assertEqual(sum(r['s2c_magic'] for r in returns),3 if case=='pending' else 6)
                sends=[r['entry'] for r in returns if r['entry']['direction']=='send']
                self.assertEqual(sends[0]['message'],sends[1]['message'])
                self.assertEqual(sends[0]['message']['namelen'],110)
                self.assertIn(b'/socket' if backend_directory else b'xsim-fixture-',bytes.fromhex(sends[0]['message']['peer_hex']))
                if backend_directory:self.assertEqual(len([r for r in rows if r['kind']=='backend_pre_send']),1)
                self.assertEqual(len(bytes.fromhex(sends[0]['mach_point'])),24)
                self.assertTrue(all(r['active_sites']<=4 for r in rows if r['kind'] in ('wire_stage','wire_continuation_stage')))
                if case=='receive_error':self.assertEqual(returns[-1]['message']['control_hex'],'')
                if case=='pending':
                    detached=next(r for r in rows if r['kind']=='detach')
                    self.assertEqual(len(detached['wire_pending']),1);return
                status={'negative':-22,'invalid':-71,'short':-71,'receive_error':-9}.get(case,0)
                for i,entry in enumerate(entries):
                    for api,delta in [('transport',0),('mach_overwrite',7),('mach_api',17)]:
                        ret=[r for r in rows if r['kind']==api+'_return'][i]
                        self.assertEqual(ret['result'],status+delta,str(out))
                        if api=='transport':self.assertNotEqual(ret['entry']['buffer'],entry['buffer'])
                    if status==0:self.assertEqual([r for r in rows if r['kind']=='mach_api_return'][i]['raw_receive']['id'],3123)
                self.assertEqual(len({r['entry']['occurrence'] for r in returns}),len(returns))
                self.assertEqual({r['entry']['api_occurrence'] for r in returns},{v['occurrence'] for v in entries})
                p.wait(timeout=5)
                self.assertIn('handled=4',(out/'host.stdout').read_text());return
            self.assertEqual(len(entries),2,str(out))
            self.assertNotEqual(entries[0]['occurrence'],entries[1]['occurrence'])
            for entry in entries:
                self.assertEqual(entry['packet']['size'],0)
                self.assertEqual(entry['notify'],99)
                nested=[r for r in rows if r['kind']=='mach_overwrite_entry' and r['entry']['parent_occurrence']==entry['occurrence']]
                self.assertEqual(len(nested),1)
                overwrite=nested[0]['entry']
                self.assertNotEqual(overwrite['buffer'],entry['buffer'])
                rpc=next(r for r in rows if r['kind']=='transport_entry' and r['entry']['parent_occurrence']==overwrite['occurrence'])['entry']
                for api,observed,expected,mid in [('transport',rpc,0,1123),('mach_overwrite',overwrite,7,1123),('mach_api',entry,17,3123)]:
                    ret=next(r for r in rows if r['kind']==api+'_return' and r['entry']['occurrence']==observed['occurrence'])
                    self.assertEqual(ret['result'],expected)
                    if expected==0:self.assertEqual(ret['response']['id'],mid)
                    if api=='mach_api':
                        self.assertEqual(ret['entry']['buffer'],entry['packet']['address'])
                        self.assertEqual(ret['raw_receive']['id'],3123)
            self.assertIn('terminal_signal' if case=='alarm' else 'detach',[r['kind'] for r in rows])
            p.wait(timeout=5)
            self.assertIn('handled=2',(out/'host.stdout').read_text())
        finally:
            if p.poll() is None:p.kill();p.wait()
