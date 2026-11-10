"""Exercise the server observer with real signals, rights and copy-out."""
import hashlib
import json
import multiprocessing
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import unittest


def publication_reader(path, pipe):
    from tools.observe_filesystem_identity_receiver import read_published_json
    while pipe.recv() == 'read':
        try:
            value, raw = read_published_json(path)
            pipe.send(('complete', value, raw))
        except FileNotFoundError:
            pipe.send(('absent',))
        except Exception as error:
            pipe.send(('error', type(error).__name__, str(error)))


def competing_publisher(path, value, pipe):
    from unittest.mock import patch
    from tools import observe_filesystem_identity_receiver as observer
    link = os.link
    def before_link(source, destination):
        pipe.send('closed')
        if not pipe.poll(5) or pipe.recv() != 'publish':
            raise RuntimeError('publisher release missing')
        link(source, destination)
    try:
        with patch.object(observer.os, 'link', before_link):
            observer.publish_json_once(path, value)
        pipe.send('published')
    except FileExistsError:
        pipe.send('refused')
    except Exception as error:
        pipe.send(('error', repr(error)))


class CompletePublicationTests(unittest.TestCase):
    def read_now(self, pipe):
        pipe.send('read')
        self.assertTrue(pipe.poll(5), 'reader did not acknowledge its read')
        return pipe.recv()

    def test_concurrent_reader_sees_absent_until_closed_publication(self):
        import queue
        from unittest.mock import patch
        from tools import observe_filesystem_identity_receiver as observer
        context = multiprocessing.get_context('fork')
        for name in ('backend-ready.json', 'pre-send.json'):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                path = Path(directory)/name
                parent, child = context.Pipe()
                reader = context.Process(target=publication_reader, args=(path, child))
                reader.start()
                stages, release, errors = queue.Queue(), queue.Queue(), []
                value = {'value': 'complete '+name}
                link = os.link
                def serialize(record, stream):
                    stages.put('created'); release.get(timeout=5)
                    stream.write('{"value":'); stream.flush()
                    stages.put('partial'); release.get(timeout=5)
                    stream.write(json.dumps(record['value'])+'}')
                def before_link(source, destination):
                    stages.put('closed'); release.get(timeout=5)
                    link(source, destination)
                def write():
                    try:
                        with patch.object(observer.json, 'dump', serialize), patch.object(observer.os, 'link', before_link):
                            observer.publish_json_once(path, value)
                    except Exception as error:
                        errors.append(error)
                writer = threading.Thread(target=write)
                try:
                    writer.start()
                    for stage in ('created', 'partial', 'closed'):
                        self.assertEqual(stages.get(timeout=5), stage)
                        self.assertEqual(self.read_now(parent), ('absent',))
                        release.put(True)
                    writer.join(5)
                    self.assertFalse(writer.is_alive()); self.assertEqual(errors, [])
                    result = self.read_now(parent)
                    self.assertEqual(result[:2], ('complete', value))
                    self.assertEqual(json.loads(result[2]), value)
                    self.assertEqual(result[2], path.read_bytes())
                    self.assertEqual(list(Path(directory).glob('.*.tmp')), [])
                finally:
                    for unused in range(3): release.put(True)
                    writer.join(5)
                    parent.send('stop'); reader.join(5)
                    if reader.is_alive(): reader.terminate(); reader.join(5)
                    parent.close(); child.close()

    def test_competing_processes_have_one_immutable_winner(self):
        from tools.observe_filesystem_identity_receiver import publish_json_once
        context = multiprocessing.get_context('fork')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'pre-send.json'
            pipes, children = [], []
            values = [{'writer': n, 'payload': str(n)*8192} for n in range(2)]
            try:
                for value in values:
                    parent, child = context.Pipe(); pipes.append(parent)
                    process = context.Process(target=competing_publisher, args=(path, value, child))
                    children.append(process); process.start(); child.close()
                for pipe in pipes:
                    self.assertTrue(pipe.poll(5)); self.assertEqual(pipe.recv(), 'closed')
                self.assertFalse(path.exists())
                for pipe in pipes: pipe.send('publish')
                outcomes = []
                for pipe in pipes:
                    self.assertTrue(pipe.poll(5)); outcomes.append(pipe.recv())
                self.assertEqual(sorted(outcomes), ['published', 'refused'])
                raw = path.read_bytes(); self.assertIn(json.loads(raw), values)
                with self.assertRaises(FileExistsError): publish_json_once(path, {'replacement': True})
                self.assertEqual(path.read_bytes(), raw)
                self.assertEqual(list(Path(directory).glob('.*.tmp')), [])
            finally:
                for process in children:
                    process.join(5)
                    if process.is_alive(): process.terminate(); process.join(5)
                for pipe in pipes: pipe.close()

    def test_existing_targets_and_failed_publications_are_preserved(self):
        from unittest.mock import patch
        from tools import observe_filesystem_identity_receiver as observer
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'pre-send.json'
            for kind in ('file', 'dangling', 'directory'):
                if kind == 'file': path.write_bytes(b'original')
                elif kind == 'dangling': path.symlink_to('missing')
                else: path.mkdir()
                with self.assertRaises(FileExistsError): observer.publish_json_once(path, {})
                if kind == 'file': self.assertEqual(path.read_bytes(), b'original'); path.unlink()
                elif kind == 'dangling': self.assertEqual(os.readlink(path), 'missing'); path.unlink()
                else: self.assertTrue(path.is_dir()); path.rmdir()
            with self.assertRaises(TypeError): observer.publish_json_once(path, {'invalid': object()})
            self.assertFalse(path.exists())
            with patch.object(observer.os, 'link', side_effect=OSError('publication refused')):
                with self.assertRaisesRegex(OSError, 'publication refused'): observer.publish_json_once(path, {})
            self.assertFalse(path.exists())
            self.assertEqual(list(Path(directory).glob('.*.tmp')), [])

    def test_malformed_publication_retains_exact_bytes_and_traceback(self):
        from tools.observe_filesystem_identity_receiver import read_published_json, publication_error_fields
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'pre-send.json'; raw = b'{"partial":'
            path.write_bytes(raw)
            try: read_published_json(path)
            except json.JSONDecodeError as error: fields = publication_error_fields(error)
            else: self.fail('malformed publication accepted')
            self.assertEqual(fields['failed_json_hex'], raw.hex())
            self.assertEqual(fields['failed_json_sha256'], hashlib.sha256(raw).hexdigest())
            self.assertEqual(fields['exception_type'], 'JSONDecodeError')
            self.assertIn('JSONDecodeError', fields['exception_traceback'])
            self.assertEqual(path.read_bytes(), raw)

    def test_actual_boundary_preserves_readiness_identity_and_one_use(self):
        from unittest.mock import patch
        from tools.observe_filesystem_identity_bootstrap import selected_backend_boundary
        from tools.observe_filesystem_identity_receiver import publish_json_once, read_published_json
        server, client = {'pid': 1, 'birth': 'server'}, {'pid': 2, 'birth': 'client'}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory); ready = path/'backend-ready.json'; final = path/'pre-send.json'
            with patch('tools.observe_filesystem_identity_receiver.backend_identity', side_effect=lambda pid:server if pid == 1 else client):
                with self.assertRaises(FileNotFoundError): selected_backend_boundary(path, 2, 47, {})
                for record, message in [({'ready': False}, 'not ready'),
                        ({'ready': True, 'server': {**server, 'birth': 'other'}}, 'identity changed')]:
                    publish_json_once(ready, record)
                    with self.assertRaisesRegex(ValueError, message): selected_backend_boundary(path, 2, 47, {})
                    self.assertFalse(final.exists()); ready.unlink()
                publish_json_once(ready, {'ready': True, 'server': server})
                boundary = selected_backend_boundary(path, 2, 47, {'fd': 1023})
                value, raw = read_published_json(final)
                self.assertEqual(value, boundary); self.assertFalse(value['transaction_join'])
                self.assertEqual(value['backend_ready_sha256'], hashlib.sha256(ready.read_bytes()).hexdigest())
                with self.assertRaisesRegex(ValueError, 'already used'): selected_backend_boundary(path, 2, 47, {})
                self.assertEqual(final.read_bytes(), raw)

    def test_reused_boundary_refuses_after_process_exit(self):
        from unittest.mock import patch
        from tools.observe_filesystem_identity_bootstrap import selected_backend_boundary
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path/'pre-send.json').write_text('{}')
            # Neither a readiness file nor live server/client is needed to
            # reject a transaction whose single-use publication already exists.
            with patch('tools.observe_filesystem_identity_receiver.backend_identity',
                       side_effect=AssertionError('queried an exited process')):
                with self.assertRaisesRegex(ValueError, 'already used'):
                    selected_backend_boundary(path, 123, 777, {})

def compile_fixture(command, *, source=None, binary=None, symbols=False):
    """Permit the runtime container to execute a host-built, source-pinned fixture."""
    import shutil
    output=command.index('-o')
    source=Path(source if source is not None else command[output-1])
    binary=Path(binary if binary is not None else command[output+1])
    recipe=[str(value) for value in command]
    recipe[output-1]='<source>';recipe[output+1]='<binary>'
    source_pin=hashlib.sha256(source.read_bytes()).hexdigest()
    identity=dict(source_sha256=source_pin,recipe=recipe,symbols_requested=symbols)
    key=hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()
    cache=os.environ.get('XSIM_FIXTURE_CACHE')
    if cache and os.environ.get('XSIM_INSIDE_NATIVE'):
        target=Path(cache)/key;receipt=Path(cache)/(key+'.json')
        pin=json.loads(receipt.read_text())
        if any(pin.get(k)!=v for k,v in identity.items()) or hashlib.sha256(target.read_bytes()).hexdigest()!=pin['binary_sha256']:
            raise ValueError('prebuilt fixture identity mismatch')
        if symbols and not pin.get('symbols'):raise ValueError('prebuilt fixture symbols missing')
        shutil.copy2(target,binary)
        return pin
    subprocess.run(command,check=True,capture_output=True)
    pin=dict(identity,binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),command=command)
    if symbols:
        pin['symbols']={r.split()[2]:int(r.split()[0],16) for r in subprocess.check_output(['nm',str(binary)],text=True).splitlines() if len(r.split())==3}
    if cache:
        target=Path(cache)/key;receipt=Path(cache)/(key+'.json')
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(binary,target)
        receipt.write_text(json.dumps(pin))
    return pin


class FixtureCacheTests(unittest.TestCase):
    def test_trailing_link_flags_and_native_symbols_use_pinned_cache(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);src=root/'client.c';binary=root/'client';cache=root/'cache'
            src.write_text('int selected_return(void){return VALUE;} int main(void){return selected_return();}\n')
            command=['gcc','-O0','-g',str(src),'-o',str(binary),'-DVALUE=7','-Wl,--section-start=.route=0x500000']
            with patch.dict(os.environ,{'XSIM_FIXTURE_CACHE':str(cache),'XSIM_INSIDE_NATIVE':''}):
                pin=compile_fixture(command,source=src,binary=binary,symbols=True)
            self.assertIn('selected_return',pin['symbols']);binary.unlink()
            with patch.dict(os.environ,{'XSIM_FIXTURE_CACHE':str(cache),'XSIM_INSIDE_NATIVE':'1'}),patch('subprocess.run',side_effect=AssertionError('native compiler invoked')),patch('subprocess.check_output',side_effect=AssertionError('native nm invoked')):
                self.assertEqual(compile_fixture(command,source=src,binary=binary,symbols=True),pin)
            self.assertEqual(hashlib.sha256(binary.read_bytes()).hexdigest(),pin['binary_sha256'])
            self.assertEqual(subprocess.run([str(binary)]).returncode,7)
            with patch.dict(os.environ,{'XSIM_FIXTURE_CACHE':str(cache),'XSIM_INSIDE_NATIVE':'1'}):
                with self.assertRaises(FileNotFoundError):compile_fixture([*command[:-2],'-DVALUE=8',command[-1]],symbols=True)

    def test_native_cache_refuses_modified_source_recipe_or_binary(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);src=root/'client.c';binary=root/'client';cache=root/'cache'
            src.write_text('int main(void){return 0;}\n');command=['gcc',str(src),'-o',str(binary)]
            with patch.dict(os.environ,{'XSIM_FIXTURE_CACHE':str(cache),'XSIM_INSIDE_NATIVE':''}):compile_fixture(command)
            receipt=next(cache.glob('*.json'));pin=json.loads(receipt.read_text());target=receipt.with_suffix('')
            with patch.dict(os.environ,{'XSIM_FIXTURE_CACHE':str(cache),'XSIM_INSIDE_NATIVE':'1'}):
                data=target.read_bytes();target.write_bytes(b'changed')
                with self.assertRaisesRegex(ValueError,'identity mismatch'):compile_fixture(command)
                target.write_bytes(data);pin['recipe']=['wrong'];receipt.write_text(json.dumps(pin))
                with self.assertRaisesRegex(ValueError,'identity mismatch'):compile_fixture(command)
                src.write_text('int main(void){return 1;}\n')
                with self.assertRaises(FileNotFoundError):compile_fixture(command)


class ReceiverTests(unittest.TestCase):
    def test_minimal_rpc_signals_fault(self):
        self.test_identity_delivery_signals_fault(minimal_rpc=True)

    def test_queue_budget_reopens_at_focus(self):
        from tools.observe_filesystem_identity_receiver import retain_queue_event
        counts={}
        self.assertEqual([retain_queue_event((1,2),counts,False) for _ in range(6)],[True]*4+[False]*2)
        self.assertTrue(retain_queue_event((1,2),counts,True))
        self.assertTrue(retain_queue_event((3,4),counts,False))

    def test_route_excludes_unrelated_nonzero_receives(self):
        from tools.observe_filesystem_identity_receiver import route_matches
        self.assertFalse(route_matches(99,0,{10,20}))
        self.assertTrue(route_matches(10,0,{10,20}))
        self.assertTrue(route_matches(99,20,{10,20}))

    def test_identity_delivery_signals_fault(self,minimal_rpc=False):
        from contextlib import nullcontext
        with nullcontext(tempfile.mkdtemp(prefix='receiver-signals-',dir='/mnt/DATA/xsim-linux-cache')) as d:
            out=Path(d);src=out/'fixture.c';binary=out/'fixture'
            src.write_text(r'''
#include <stdint.h>
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/prctl.h>
struct ipc_space; struct task {struct {unsigned val[8];} audit_token;struct ipc_space *itk_space;};
struct dtape_task; namespace DarlingServer {struct Process {int _pid;int _nspid;struct dtape_task *_dtapeTask;};}
struct ipc_entry {void *ie_object;unsigned ie_bits;};
struct ipc_space {struct task *is_task;unsigned is_table_size;struct ipc_entry *is_table;};
struct waitq {uint64_t waitq_set_id;};
struct waitq_set {uint64_t wqset_id;};
struct ipc_mqueue {union {struct {struct waitq waitq;unsigned receiver_name;} port;struct {struct waitq_set setq;} pset;} data;};
struct ipc_pset {struct ipc_mqueue ips_messages;};
struct ipc_object {unsigned io_bits;};
struct ipc_port {struct ipc_object ip_object;struct ipc_mqueue ip_messages;struct {struct ipc_space *receiver;} data;};
struct lt_elem {struct {uint64_t id;} lt_id;unsigned lt_bits;};
struct waitq_link {struct lt_elem wqte;union {struct {struct waitq_set *wql_set;} wql_wqs;struct {uint64_t left_setid,right_setid;} wql_link;};};
struct link_table {struct lt_elem **table;unsigned nelem,elem_sz,slab_shift,slab_msk;} g_wqlinktable;
struct thread {struct task *task;struct {struct {unsigned state;void*kmsg;} receive;} saved;};
__attribute__((noinline)) int ipc_mqueue_add(struct ipc_mqueue*q,struct ipc_mqueue*s,void*a,void*b){q->data.port.waitq.waitq_set_id=(1ull<<18)|1;return 0;}
__attribute__((noinline)) int ipc_mqueue_remove(struct ipc_mqueue*q,struct ipc_mqueue*s){q->data.port.waitq.waitq_set_id=0;return 0;}
__attribute__((noinline)) int ipc_mqueue_receive_on_thread(struct ipc_mqueue*q,unsigned option,unsigned size,unsigned timeout,int intr,struct thread*t){t->saved.receive.state=7;return 3;}
__attribute__((noinline)) void ipc_mqueue_select_on_thread(struct ipc_mqueue*q,struct ipc_mqueue*s,unsigned option,unsigned size,struct thread*t){t->saved.receive.state=0;}

typedef struct dtape_task {void *context;struct task xnu_task;} dtape_task_t;
struct header {unsigned long msgh_remote_port;int msgh_id;unsigned msgh_size;};
struct ipc_kmsg {struct header *ikm_header;};
__attribute__((noinline)) int ipc_port_alloc(struct ipc_space*s,unsigned flags,unsigned*name,struct ipc_port**port){*name=513;*port=(struct ipc_port*)s->is_table[2].ie_object;return 0;}
__attribute__((noinline)) int ipc_object_copyout(struct ipc_space*s,void*object,unsigned type,unsigned flags,void*ctx,void*guard,unsigned*name){*name=513;return 0;}
__attribute__((noinline)) int ipc_right_copyin(struct ipc_space*s,unsigned name,void*e,unsigned type,unsigned flags,void**object){*object=s->is_table[2].ie_object;return 0;}
__attribute__((noinline)) int ipc_kmsg_copyin(struct ipc_kmsg*k,struct ipc_space*s){return 0;}
__attribute__((noinline)) int ipc_mqueue_send(void*q,struct ipc_kmsg*k){return 0;}
__attribute__((noinline)) int ipc_kmsg_copyout(struct ipc_kmsg*k,struct ipc_space*s){return 0;}
namespace DarlingServer {
struct Thread {struct {Process *_M_ptr;} _process;int _nstid;};
struct Call {struct MachMsgOverwrite {struct {Thread *_M_ptr;} _thread;struct {int number,pid,tid,architecture;} _header;struct {uint64_t msg;int option;unsigned send_size,rcv_size,rcv_name,timeout,priority;uint64_t rcv_msg;} _body;
__attribute__((noinline)) void processCall(){asm volatile("" ::: "memory");}
__attribute__((noinline)) void _sendReply(int result){asm volatile("" ::: "memory");}
};};}
volatile sig_atomic_t count;void h(int s){count++;}
int main(int c,char**v){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,h);signal(SIGTRAP,h);FILE*f=fopen(v[1],"w");fclose(f);while(access(v[2],F_OK))usleep(1000);
dtape_task_t dt={0};DarlingServer::Process process={getpid(),777,&dt};dt.context=&process;DarlingServer::Thread rt={{&process},777};DarlingServer::Call::MachMsgOverwrite call={{&rt},{38,777,777,1},{123,3,24,4096,513,0,0,0}};struct task &t=dt.xnu_task;t.audit_token.val[5]=777;struct ipc_entry e[8]={0};struct ipc_space s={&t,8,e};struct ipc_pset ps={};ps.ips_messages.data.pset.setq.wqset_id=(1ull<<18)|1;struct waitq_link links[2]={};links[1].wqte.lt_id.id=(1ull<<18)|1;links[1].wqte.lt_bits=(1u<<31)|(1u<<29)|1;links[1].wql_wqs.wql_set=&ps.ips_messages.data.pset.setq;struct lt_elem*slab=(struct lt_elem*)links;g_wqlinktable={&slab,2,sizeof(struct waitq_link),12,4095};t.itk_space=&s;struct thread th={&t,{}};struct ipc_port p={0};p.data.receiver=&s;p.ip_messages.data.port.receiver_name=513;e[2].ie_object=&p;e[2].ie_bits=0x20000;
call._body.rcv_size=0;call.processCall();unsigned name;struct ipc_port*allocated;void*object;ipc_port_alloc(&s,0,&name,&allocated);ipc_object_copyout(&s,&p,16,0,0,0,&name);ipc_right_copyin(&s,513,&e[2],16,0,&object);
call._body.msg=(uint64_t)&p;call._body.rcv_msg=(uint64_t)&p;call._body.rcv_size=sizeof(p);call.processCall();call._sendReply(0);
ipc_mqueue_add(&p.ip_messages,&ps.ips_messages,0,0);int mids[]={404,404,418,504,518,704,705,804,805};int ordinal=0;for(int mid:mids){ordinal++;p.ip_messages.data.port.receiver_name=512+ordinal;e[2].ie_bits=(ordinal<<24)|0x20000;struct header header={513,mid,sizeof(header)};struct ipc_kmsg k={&header};ipc_kmsg_copyin(&k,&s);header.msgh_remote_port=(unsigned long)&p;ipc_mqueue_send(&p.ip_messages,&k);ipc_mqueue_add(&p.ip_messages,&ps.ips_messages,0,0);ipc_mqueue_receive_on_thread(&ps.ips_messages,2,0,0,0,&th);ipc_mqueue_select_on_thread(&p.ip_messages,&ps.ips_messages,2,0,&th);ipc_kmsg_copyout(&k,&s);}ipc_mqueue_remove(&p.ip_messages,&ps.ips_messages);raise(SIGRTMIN+1);__asm__ volatile("int3");printf("handled=%d\n",count);fflush(stdout);*(volatile int*)0=1;}
''')
            compile_fixture(['g++','-g','-O0','-no-pie',str(src),'-o',str(binary)])
            p=subprocess.Popen([str(binary),str(out/'ready'),str(out/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                deadline=time.monotonic()+5
                while not (out/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
                stat=Path('/proc',str(p.pid),'stat').read_text()
                config=dict(retained_schema=str(out/'retained-schema.json'),right_history=minimal_rpc,minimal_rpc=minimal_rpc,rpc_suffix='/fixture',directory=d,starttime=stat[stat.rindex(')')+2:].split()[19],sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),seconds=5,helper_suffix='/fixture',fixture_go=str(out/'go'))
                r=subprocess.run(['gdb','-q','-nx','-batch','-p',str(p.pid),'-x',str(Path(__file__).resolve().parents[1]/'tools/observe_filesystem_identity_receiver.py')],env={**os.environ,'XSIM_RECEIVER_CONFIG':json.dumps(config)},capture_output=True,text=True,timeout=15)
                (out/'gdb.stdout').write_text(r.stdout);(out/'gdb.stderr').write_text(r.stderr)
                (out/'gdb-receipt.json').write_text(json.dumps(dict(command=r.args,exit_code=r.returncode,sha256=config['sha256'])))
                rows=[json.loads(l) for l in (out/'events.jsonl').read_text().splitlines()]
                self.assertFalse([r for r in rows if r['kind']=='error'],str(rows)+r.stderr)
                kinds=['copyin','copyin_return','send','copyout','copyout_return','detach','observer_costs']+(['rpc_entry','rpc_reply'] if minimal_rpc else ['add_return','remove_return','receive_return','select_return'])
                for kind in kinds:self.assertIn(kind,[r['kind'] for r in rows])
                costs=next(r['costs'] for r in rows if r['kind']=='observer_costs')
                self.assertGreater(costs['copyin']['stops'],0)
                if minimal_rpc:
                    rpc=next(r for r in rows if r['kind']=='rpc_entry' and r.get('receive_queue'));reply=next(r for r in rows if r['kind']=='rpc_reply')
                    self.assertEqual(rpc['pid'],p.pid);self.assertEqual(rpc['guest_tid'],777)
                    self.assertEqual(rpc['call'],reply['call']);self.assertEqual(reply['result'],0)
                    self.assertEqual(rpc['receive_right']['object'],next(r['right_after']['object'] for r in rows if r['kind']=='port_alloc_return'))
                    self.assertEqual(rpc['receive_space'],next(r['entry']['task']['space'] for r in rows if r['kind']=='right_copyout'))
                    self.assertTrue(reply['received_mach_bytes'])
                    for kind in ['port_alloc_return','right_copyout_return','right_copyin_return']:self.assertIn(kind,[r['kind'] for r in rows])
                schema=json.loads((out/'retained-schema.json').read_text())
                self.assertEqual(schema['owner']['linux_pid'],p.pid)
                self.assertEqual(schema['selection']['id'],705)
                self.assertGreater(schema['table_pointer'],0)
                copies=[r['entry'] for r in rows if r['kind']=='copyout']
                self.assertEqual([v['send_join']['copyin_ordinal'] for v in copies],list(range(1,10)))
                sends=[r['entry'] for r in rows if r['kind']=='send' and r['entry']['id']==404]
                self.assertEqual(len(sends),2)
                self.assertEqual(sends[0]['kmsg'],sends[1]['kmsg'])
                self.assertNotEqual(sends[0]['copyin']['copyin_ordinal'],sends[1]['copyin']['copyin_ordinal'])
                self.assertNotEqual(sends[0]['receiver_right']['generation'],sends[1]['receiver_right']['generation'])
                send=next(r['entry'] for r in rows if r['kind']=='send')
                self.assertEqual(send['membership']['nodes'][0]['actual_id'],(1<<18)|1)
                self.assertFalse(send['membership']['nodes'][0].get('stale'))
                if not minimal_rpc:
                    receive=next(r for r in rows if r['kind']=='receive_return')
                    self.assertEqual(receive['result'],3)
                    self.assertEqual(receive['entry']['args']['rdx'],0)
                    self.assertNotEqual(bytes.fromhex(send['receiver']['process']['cmdline']).split(b'\0')[0],b'/sbin/launchd')
                    self.assertIn('return_backtrace',receive)
                    self.assertIn('ipc_mqueue_receive_on_thread',receive['entry']['backtrace'])
                    selection=next(r for r in rows if r['kind']=='select_return')
                    self.assertIsNone(selection['result'])
                    self.assertEqual(selection['queue_after']['root'],(1<<18)|1)
                    self.assertIn('state = 7',receive['state_after']['saved'])
                    if not minimal_rpc:self.assertEqual(next(r for r in rows if r['kind']=='remove_return')['membership_after']['root'],0)
                self.assertEqual(send['port'],send['copyin']['right']['object'])
                self.assertEqual(send['receiver']['audit'][5],777)
                self.assertEqual(send['receiver']['linux_pid'],p.pid)
                self.assertEqual({r['entry']['id'] for r in rows if r['kind']=='copyout_return'},{404,418,504,518,704,705,804,805})
                self.assertIn('NSpid:',send['receiver']['process']['status'])
                self.assertEqual(send['receiver']['process']['pid_namespace'],os.readlink('/proc/self/ns/pid'))
                self.assertEqual(send['receiver']['process']['exe_sha256'],hashlib.sha256(binary.read_bytes()).hexdigest())
                self.assertEqual([r['signal'] for r in rows if r['kind']=='signal'],[5,11])
                stdout,stderr=p.communicate(timeout=5);self.assertEqual(p.returncode,-11);self.assertIn(b'handled=2',stdout)
            finally:
                if p.poll() is None:p.kill();p.wait()

    def test_retained_right_actual_storage_and_owner_refusals(self):
        import ctypes
        from tools.observe_filesystem_identity_receiver import sample_retained_right
        class Entry(ctypes.Structure):
            _fields_=[('object',ctypes.c_uint64),('bits',ctypes.c_uint32)]
        active=ctypes.c_uint32(0x80000000);table=(Entry*3)();table[2].object=ctypes.addressof(active);table[2].bits=0x01010003
        pointer=ctypes.c_uint64(ctypes.addressof(table));count=ctypes.c_uint32(3)
        stat=Path('/proc/self/stat').read_text();birth=stat[stat.rindex(')')+2:].split()[19]
        schema=dict(owner=dict(linux_pid=os.getpid(),process=dict(stat=stat)),server_pid=os.getpid(),server_birth=birth,
                    server_sha256=hashlib.sha256(Path('/proc/self/exe').read_bytes()).hexdigest(),selection=dict(copyin_ordinal=1),
                    table_pointer=ctypes.addressof(pointer),table_size=ctypes.addressof(count),entry_size=ctypes.sizeof(Entry),
                    object_offset=Entry.object.offset,bits_offset=Entry.bits.offset,active_offset=0)
        result=sample_retained_right(schema,513,os.getpid(),birth)['sample']
        self.assertEqual((result['generation'],result['name_generation'],result['right_type'],result['urefs']),(1,1,1,3))
        self.assertTrue(result['object_active']);self.assertEqual(result['object'],ctypes.addressof(active))
        self.assertTrue(result['generation_matches_name']);self.assertFalse(result['selected_send_once_live'])
        table[2].bits=0x01040001
        result=sample_retained_right(schema,513,os.getpid(),birth)['sample']
        self.assertEqual((result['generation'],result['name_generation'],result['right_type'],result['urefs']),(1,1,4,1))
        self.assertTrue(result['generation_matches_name']);self.assertTrue(result['selected_send_once_live'])
        table[2].bits=0x02040001
        result=sample_retained_right(schema,513,os.getpid(),birth)['sample']
        self.assertEqual((result['generation'],result['name_generation'],result['bits']),(2,1,0x02040001))
        self.assertTrue(result['object_active']);self.assertEqual(result['object'],ctypes.addressof(active))
        self.assertFalse(result['generation_matches_name']);self.assertFalse(result['selected_send_once_live'])
        table[2].bits=0x01040001
        active.value=0
        self.assertFalse(sample_retained_right(schema,513,os.getpid(),birth)['sample']['object_active'])
        self.assertFalse(sample_retained_right(schema,513,os.getpid(),birth)['sample']['selected_send_once_live'])
        with self.assertRaisesRegex(ValueError,'owner lifetime'):sample_retained_right(schema,513,os.getpid()+1,birth)
        with self.assertRaisesRegex(ValueError,'server lifetime'):sample_retained_right({**schema,'server_birth':'0'},513,os.getpid(),birth)
        with self.assertRaisesRegex(ValueError,'table bound'):sample_retained_right(schema,4097,os.getpid(),birth)
        with self.assertRaisesRegex(ValueError,'table bound'):sample_retained_right(schema,-1,os.getpid(),birth)

class SelectedBackendTests(unittest.TestCase):
    def test_namespace_translation(self):
        from tools.observe_filesystem_identity_receiver import namespace_pid
        self.assertEqual(namespace_pid('NSpid:\t900 173 45','NSpid:\t800 101'),173)
        self.assertEqual(namespace_pid('NSpid:\t900 173 45','NSpid:\t800 101 1'),45)
        with self.assertRaises(ValueError):namespace_pid('NSpid:\t900','NSpid:\t800 101')

    def test_adversarial_backend_lifecycles(self):
        for case in ['credentials','interleaved','wrong_thread','wrong_namespace','missing_boundary','missing_reply','pending','normal_return','overlap','channel_reuse','rendezvous','pending_call','interrupted_owner','shared_worker','wrong_tls']:
            with self.subTest(case=case):self.test_real_backend_lifecycle(case)

    def test_real_backend_lifecycle(self,case='normal'):
        from tools.observe_filesystem_identity_receiver import backend_identity
        from tools.observe_filesystem_identity_bootstrap import selected_backend_boundary
        root=Path(__file__).resolve().parents[1]
        out=Path(tempfile.mkdtemp(prefix='selected-backend-',dir='/mnt/DATA/xsim-linux-cache'))
        receiver=out/'receiver';receiver.mkdir();src=out/'fixture.cpp';binary=out/'fixture'
        src.write_text(r'''
#define _GNU_SOURCE
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/prctl.h>
#include <sys/wait.h>
#include <unistd.h>
#include <signal.h>
#include <memory>
#include <array>
#include <vector>
#include <stack>
#include <thread>
#include <cstdio>
#include <cstring>
#include <new>
#include <cstdlib>
int mode;
struct dserver_rpc_callhdr {unsigned number,pid,tid,architecture;};
struct dserver_rpc_call_mach_msg_overwrite {dserver_rpc_callhdr header; char body[40];};
namespace DarlingServer {
struct Address {sockaddr_un _address;size_t _size;};
struct Process {int _pid,_nspid;};
class Call;
struct Thread {std::shared_ptr<Process> _process;int _nstid;std::shared_ptr<Call> _activeCall;bool _interruptedForSignal=false;struct InterruptContext{std::shared_ptr<Call> interruptedCall;};std::stack<InterruptContext> _interrupts;static void syscallReturn(int);};
thread_local std::shared_ptr<Thread> currentThreadVar;
struct Message {msghdr _header; iovec _dataDescriptor;std::vector<unsigned char> _buffer;cmsghdr *_controlHeader;
Message():_buffer(128),_controlHeader((cmsghdr*)malloc(64)){_dataDescriptor={_buffer.data(),128};_header={nullptr,0,&_dataDescriptor,1,_controlHeader,64,0};}
__attribute__((noinline)) void _initWithOther(Message&& other){_buffer=std::move(other._buffer);_controlHeader=other._controlHeader;other._controlHeader=nullptr;_header=other._header;_dataDescriptor={_buffer.data(),_buffer.size()};_header.msg_iov=&_dataDescriptor;}
Message(Message&& other){_initWithOther(std::move(other));}
__attribute__((noinline)) void _cleanupSelf(){free(_controlHeader);_controlHeader=nullptr;}
~Message(){_cleanupSelf();}
};
class Call {public: std::weak_ptr<Thread> _thread;Address _replyAddress;dserver_rpc_callhdr _header;
__attribute__((noinline)) Call(std::shared_ptr<Thread> t,Address a,dserver_rpc_callhdr*h):_thread(t),_replyAddress(a),_header(*h){}
__attribute__((noinline)) virtual ~Call(){}
struct MachMsgOverwrite;
};
struct Call::MachMsgOverwrite:Call {struct {uint64_t msg;unsigned option,send_size,rcv_size,rcv_name,timeout,priority;uint64_t rcv_msg;} _body;
__attribute__((noinline)) MachMsgOverwrite(std::shared_ptr<Thread>t,dserver_rpc_call_mach_msg_overwrite*h,Message&&m):Call(t,{},&h->header),_body{}{memcpy(&_body,h->body,40);}
__attribute__((noinline)) void processCall();
__attribute__((noinline)) void _sendReply(int r){asm volatile(""::"r"(r):"memory");}
};
__attribute__((noinline)) void Thread::syscallReturn(int r){asm volatile(""::"r"(r):"memory");}
struct MessageQueue {__attribute__((noinline)) bool receiveMany(int);};
}
extern "C" __attribute__((noinline)) int dtape_mach_msg_overwrite(void*,unsigned,unsigned,unsigned,unsigned,unsigned,unsigned,void*) {return mode==8?0:-9;}
void DarlingServer::Call::MachMsgOverwrite::processCall(){if(mode==12)return;dtape_mach_msg_overwrite(0,3,24,56,513,0,0,0);DarlingServer::Thread::syscallReturn(mode==8?0:-9);if(mode!=6)_sendReply(mode==8?0:-9);}
int client_pid;
bool DarlingServer::MessageQueue::receiveMany(int fd){
std::array<Message,16> messages; mmsghdr m[16]={};
for(int i=0;i<16;i++){m[i].msg_hdr=messages[i]._header;}
int n=recvmmsg(fd,m,16,MSG_DONTWAIT,nullptr);
std::vector<std::pair<Call::MachMsgOverwrite*,std::shared_ptr<Thread>>> deferred;
for(int i=0;i<n;i++) {messages[i]._header=m[i].msg_hdr;Message moved(std::move(messages[i]));auto data=moved._buffer.data();auto p=std::make_shared<DarlingServer::Process>();p->_pid=((ucred*)CMSG_DATA(CMSG_FIRSTHDR(&m[i].msg_hdr)))->pid;p->_nspid=((dserver_rpc_callhdr*)data)->pid;
auto t=std::make_shared<DarlingServer::Thread>();t->_process=p;t->_nstid=((dserver_rpc_callhdr*)data)->tid;
alignas(DarlingServer::Call::MachMsgOverwrite) static char storage[2][sizeof(DarlingServer::Call::MachMsgOverwrite)];
auto c=new(storage[mode==14?i%2:0]) DarlingServer::Call::MachMsgOverwrite(t,(dserver_rpc_call_mach_msg_overwrite*)data,std::move(moved));
if(mode==14){deferred.push_back({c,t});continue;}
currentThreadVar=t;t->_activeCall=std::shared_ptr<Call>(c,[](Call*){});
if(mode==13){t->_interrupts.push({t->_activeCall});t->_activeCall.reset();t->_interruptedForSignal=true;}
if(mode==15)t->_activeCall.reset();
c->processCall();t->_activeCall.reset();if(mode!=9)c->~MachMsgOverwrite();}
for(auto item:deferred){currentThreadVar=item.second;currentThreadVar->_activeCall=std::shared_ptr<Call>(item.first,[](Call*){});item.first->processCall();currentThreadVar->_activeCall.reset();item.first->~MachMsgOverwrite();}
return n>0;}
volatile sig_atomic_t signals=0;void handler(int){signals++;}
int main(int argc,char**argv){mode=atoi(argv[4]);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
DarlingServer::Message sample{};asm volatile(""::"r"(&sample):"memory");
int fd=socket(AF_UNIX,SOCK_DGRAM,0),one=1;setsockopt(fd,SOL_SOCKET,SO_PASSCRED,&one,sizeof(one));sockaddr_un a={AF_UNIX};snprintf(a.sun_path,sizeof(a.sun_path),"%s/socket",argv[1]);bind(fd,(sockaddr*)&a,sizeof(a));
client_pid=fork();if(!client_pid){while(access(argv[2],F_OK))usleep(1000);int s=socket(AF_UNIX,SOCK_DGRAM,0);unsigned packet[14]={38,777,777,2};
if(mode==11){sleep(10);return 0;}if(mode==1){int extra=fork();if(extra){waitpid(extra,nullptr,0);sleep(10);return 0;}}
std::thread worker([&]{if(mode==7)return;if(mode==2)packet[1]=778;if(mode==3)packet[2]=778;
sendto(s,packet,56,0,(sockaddr*)&a,sizeof(a));if(mode==2)packet[1]=777;if(mode==10){close(s);s=socket(AF_UNIX,SOCK_DGRAM,0);}sendto(s,packet,56,0,(sockaddr*)&a,sizeof(a));});worker.join();if(mode!=1)sleep(10);return 0;}
FILE*f=fopen(argv[3],"w");fprintf(f,"%d",client_pid);fclose(f);while(access(argv[2],F_OK))usleep(1000);
std::thread worker([&]{DarlingServer::MessageQueue q;for(int i=0;i<(mode==11?250:20);i++){q.receiveMany(fd);usleep(10000);}});worker.join();if(mode==7)sleep(10);
raise(SIGRTMIN+1);asm volatile("int3");printf("handled=%d\n",signals);fflush(stdout);*(volatile int*)0=1;
}
''')
        compile_fixture(['g++','-g','-O0','-no-pie','-pthread',str(src),'-o',str(binary)])
        mode=['normal','credentials','interleaved','wrong_thread','wrong_namespace','missing_boundary','missing_reply','pending','normal_return','overlap','channel_reuse','rendezvous','pending_call','interrupted_owner','shared_worker','wrong_tls'].index(case)
        p=subprocess.Popen([str(binary),str(out),str(out/'go'),str(out/'child'),str(mode)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        child=None
        try:
            deadline=time.monotonic()+5
            while not (out/'child').exists() and time.monotonic()<deadline:time.sleep(.01)
            child=int((out/'child').read_text());pin=hashlib.sha256(binary.read_bytes()).hexdigest()
            (out/'selected-backend.json').write_text(json.dumps(dict(server_sha256=pin)))
            config=dict(directory=str(receiver),starttime=backend_identity(p.pid)['birth'],sha256=pin,seconds=4,backend_only=True)
            cmd=['gdb','-q','-nx','-batch','-p',str(p.pid),'-x',str(root/'tools/observe_filesystem_identity_receiver.py')]
            started=time.monotonic();g=subprocess.Popen(cmd,env={**os.environ,'XSIM_RECEIVER_CONFIG':json.dumps(config),'PYTHONPATH':str(root)},stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            while not (receiver/'backend-ready.json').exists() and g.poll() is None and time.monotonic()<deadline:time.sleep(.01)
            if not (receiver/'backend-ready.json').exists():
                stdout,stderr=g.communicate(timeout=10)
                (out/'gdb.stdout').write_bytes(stdout);(out/'gdb.stderr').write_bytes(stderr)
                (out/'receipt.json').write_text(json.dumps(dict(command=cmd,exit_code=g.returncode,elapsed=time.monotonic()-started,sha256=pin)))
            self.assertTrue((receiver/'backend-ready.json').exists(),str(out))
            if case not in ('missing_boundary','rendezvous'):selected_backend_boundary(receiver,child,777,dict(occurrence=1,payload='synthetic'))
            if case=='wrong_namespace':
                path=receiver/'pre-send.json';b=json.loads(path.read_text());b['client']['namespace']='pid:[wrong]';path.write_text(json.dumps(b))
            (out/'go').touch()
            if case=='rendezvous':
                from tests.test_filesystem_identity_bootstrap import BootstrapObserverTests
                BootstrapObserverTests().selected_fixture('success',wire=True,backend_directory=receiver)
            stdout,stderr=g.communicate(timeout=10)
            (out/'gdb.stdout').write_bytes(stdout);(out/'gdb.stderr').write_bytes(stderr)
            (out/'receipt.json').write_text(json.dumps(dict(command=cmd,exit_code=g.returncode,elapsed=time.monotonic()-started,sha256=pin)))
            rows=[json.loads(l) for l in (receiver/'events.jsonl').read_text().splitlines()]
            if case in ('wrong_namespace','overlap'):
                self.assertIn('backend_error',[r['kind'] for r in rows],str(out));self.assertIn('detach',[r['kind'] for r in rows]);return
            errors=[r for r in rows if r['kind'] in ('error','backend_error')]
            if case=='rendezvous':
                self.assertTrue(all('No such file or directory' in r['error'] and '/exe' in r['error'] for r in errors),str(out))
            else:self.assertFalse(errors,str(out))
            if case in ('missing_boundary','pending'):
                self.assertFalse([r for r in rows if r['kind']=='backend_ingress_raw'],str(out));self.assertIn('detach',[r['kind'] for r in rows]);return
            ingress=[r for r in rows if r['kind']=='backend_ingress_raw']
            if case=='rendezvous':
                self.assertGreaterEqual(len(ingress),1,str(out));self.assertTrue(all(r['credential_pid_matches'] for r in ingress));self.assertFalse(any(r.get('transaction_join') for r in rows));return
            if case=='credentials':
                self.assertFalse(ingress,str(out));self.assertFalse([r for r in rows if r['kind']=='backend_message_handoff'],str(out));return
            self.assertEqual(len(ingress),2,str(out))
            self.assertEqual(all(r['credential_pid_matches'] for r in ingress),case!='credentials')
            for kind in ['process','reply','destroy','dtape','dtape_return','syscall_return']:
                expected=2
                if kind in ('process','reply','destroy','dtape','dtape_return','syscall_return'):
                    if case=='credentials':expected=0
                    if case=='wrong_thread':expected=0
                    if case=='interleaved':expected=1
                if kind=='reply' and case in ('missing_reply','pending_call'):expected=0
                if kind in ('dtape','dtape_return','syscall_return') and case in ('pending_call','wrong_tls'):expected=0
                self.assertEqual(len([r for r in rows if r['kind']=='backend_'+kind+'_raw']),expected,str(out))
            returns=[r['result'] for r in rows if r['kind']=='backend_dtape_return_raw']
            self.assertEqual(returns,([0]*len(returns) if case=='normal_return' else [-9]*len(returns)))
            if case not in ('credentials','wrong_thread'):
                self.assertTrue([r for r in rows if r['kind']=='backend_message_handoff'],str(out))
                self.assertTrue([r for r in rows if r['kind']=='backend_message_move'],str(out))
            calls=[r for r in rows if r['kind']=='backend_process_raw']
            if len(calls)==2 and case!='shared_worker':
                self.assertEqual(calls[0]['call'],calls[1]['call']);self.assertNotEqual(calls[0]['lifetime']['lifetime'],calls[1]['lifetime']['lifetime'])
            self.assertFalse(any(r.get('transaction_join') for r in rows))
            self.assertIn(11,[r['signal'] for r in rows if r['kind']=='signal'])
            self.assertIn('detach',[r['kind'] for r in rows])
            with self.assertRaisesRegex(ValueError,'already used'):selected_backend_boundary(receiver,child,777,{})
        finally:
            if child:
                try:os.kill(child,9)
                except ProcessLookupError:pass
            p.kill();p.communicate()

@unittest.skipUnless(os.environ.get('XSIM_INSIDE_NATIVE') or os.environ.get('XSIM_OBSERVER_TEST_CONTAINER'),
                     'frozen server GDB type qualification requires explicit native container context')
class ExactDebuggerTests(unittest.TestCase):
    def test_file_only_exact_server_types_and_refusals(self):
        """Real container GDB / frozen ELF; no run, attach or synthetic ABI."""
        from tools.observe_filesystem_identity_receiver import EXACT_SERVER_SHA256
        root=Path(__file__).resolve().parents[1]
        image=Path('/mnt/DATA/xsim-linux-cache/filesystem-identity-recipient-route-20261029-r2/narrow-candidate/darlingserver')
        out=Path(tempfile.mkdtemp(prefix='exact-debugger-',dir='/mnt/DATA/xsim-linux-cache'))
        symbol_names=['_ZN13DarlingServer4CallD2Ev','_ZN13DarlingServer4CallC2ESt10shared_ptrINS_6ThreadEENS_7AddressEP19dserver_rpc_callhdr','_ZN13DarlingServer4Call16MachMsgOverwrite11processCallEv','_ZN13DarlingServer4Call16MachMsgOverwrite10_sendReplyEi','_ZN13DarlingServer6Thread13syscallReturnEi','dtape_mach_msg_overwrite','_ZN13DarlingServer12MessageQueue11receiveManyEi']
        symbol_rows=[row for row in subprocess.check_output(['nm',str(image)],text=True).splitlines() if row.split()[-1] in symbol_names]
        prefix=[] if os.environ.get('XSIM_INSIDE_NATIVE') else ['docker','exec',os.environ.get('XSIM_OBSERVER_TEST_CONTAINER','xsim-native')]
        for case in ['success','name','layout','hash','site']:
            # Production readback implementation is imported into file-only GDB.
            code="""import sys,json,hashlib,subprocess
sys.path.insert(0,'/workspace')
from tools.observe_filesystem_identity_receiver import backend_types,EXACT_SERVER_SHA256
emit=lambda kind,**v:print(json.dumps(dict(kind=kind,**v)))
case=CASE
image=IMAGE
try:
 if hashlib.sha256(open(image,'rb').read()).hexdigest() != ('0'*64 if case=='hash' else EXACT_SERVER_SHA256):raise ValueError('image mismatch')
 gdb.execute('set language c')
 try:gdb.execute('ptype /o DarlingServer::Call::MachMsgOverwrite',to_string=True)
 except gdb.error as e:emit('original_expression_refusal',error=str(e))
 types=backend_types(emit,exact=True,names=['missing::Type'] if case=='name' else None,expected_size=265 if case=='layout' else 264)
 rows=SYMBOL_ROWS
 names=SYMBOL_NAMES
 for n in names:
  address=int(next(l.split()[0] for l in rows if l.split()[-1]==n),16)
  emit('symbol',name=n,address=address,instruction=gdb.execute('x/i '+hex(address),to_string=True))
  if 'D2' not in n and 'C2' not in n:
   source={'_ZN13DarlingServer4Call16MachMsgOverwrite11processCallEv':'DarlingServer::Call::MachMsgOverwrite::processCall()','_ZN13DarlingServer4Call16MachMsgOverwrite10_sendReplyEi':'DarlingServer::Call::MachMsgOverwrite::_sendReply(int)','_ZN13DarlingServer6Thread13syscallReturnEi':'DarlingServer::Thread::syscallReturn(int)','_ZN13DarlingServer12MessageQueue11receiveManyEi':'DarlingServer::MessageQueue::receiveMany(int)'}.get(n,n)
   if int(gdb.parse_and_eval("&'"+source+"'"))!=address:raise ValueError('symbol mismatch')
 entry=gdb.execute('x/i 0x3643d',to_string=True);ret=gdb.execute('x/i 0x36442',to_string=True)
 emit('recvmmsg',entry=entry,returned=ret)
 if 'recvmmsg' not in entry or case=='site':raise ValueError('site mismatch')
 asm=gdb.execute("disassemble 'DarlingServer::Thread::syscallReturn(int)'",to_string=True)
 emit('static_syscall_return',assembly=asm)
 for expression in ["ptype /o 'DarlingServer::Thread'","ptype /o 'DarlingServer::Message'","info address currentThreadVar","disassemble 'DarlingServer::Message::_initWithOther(DarlingServer::Message&&)'","disassemble 'DarlingServer::Call::MachMsgOverwrite::MachMsgOverwrite(std::shared_ptr<DarlingServer::Thread>, dserver_rpc_call_mach_msg_overwrite*, DarlingServer::Message&&)'","disassemble 'DarlingServer::MessageQueue::receiveMany(int)'"]:
  emit('ownership_static',expression=expression,readback=gdb.execute(expression,to_string=True))
 thread=gdb.Value(8192).cast(types['DarlingServer::Thread'].pointer())
 paths={name:int(thread[name].address)-8192 for name in ['_activeCall','_interruptedForSignal','_interrupts']}
 if paths!={'_activeCall':1296,'_interruptedForSignal':1688,'_interrupts':2992}:raise ValueError('TLS ownership layout mismatch')
 emit('ownership_addresses',paths=paths)
 if '%edi,-0x4(%rbp)' not in asm:raise ValueError('static EDI argument mismatch')
 emit('file_only_ready',transaction_join=False)
except Exception as e:
 emit('refusal',error=str(e))
""".replace('case=CASE','case='+repr(case)).replace('image=IMAGE','image='+repr(str(image))).replace('rows=SYMBOL_ROWS','rows='+repr(symbol_rows)).replace('names=SYMBOL_NAMES','names='+repr(symbol_names))
            cmd=prefix+['gdb','-q','-nx','-batch',str(image),'-ex','python '+code]
            start=time.time();r=subprocess.run(cmd,capture_output=True,timeout=30)
            (out/(case+'.stdout')).write_bytes(r.stdout);(out/(case+'.stderr')).write_bytes(r.stderr)
            (out/(case+'.json')).write_text(json.dumps(dict(command=cmd,exit_code=r.returncode,elapsed=time.time()-start,image_sha256=EXACT_SERVER_SHA256)))
            text=r.stdout.decode()
            self.assertEqual(r.returncode,0,str(out)+r.stderr.decode())
            self.assertEqual('"kind": "file_only_ready"' in text,case=='success',str(out)+text)
            self.assertEqual('"kind": "refusal"' in text,case!='success',str(out)+text)
            if case=='success':self.assertIn('original_expression_refusal',text)
