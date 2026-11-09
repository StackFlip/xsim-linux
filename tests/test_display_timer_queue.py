import unittest
from tools.observe_display_timer_queue import port_fields

class Addressed(dict):
    def __init__(self, address, **kw):super().__init__(**kw);self.address=address

class TimerQueueTests(unittest.TestCase):
    def test_count_is_read_from_matching_receive_right(self):
        space=Addressed(4096)
        port=Addressed(8192,data={'receiver':4096},ip_object={'io_bits':0x80000000},ip_messages={'data':{'port':dict(receiver_name=777,msgcount=1,qlimit=5,seqno=0)}})
        self.assertEqual(port_fields(port,space,777)['msgcount'],1)
        with self.assertRaisesRegex(ValueError,'name mismatch'):port_fields(port,space,778)
        with self.assertRaisesRegex(ValueError,'space mismatch'):port_fields(port,Addressed(4097),777)

    def test_exact_queue_observer_passes_signals_and_detaches_on_fault(self):
        import hashlib,json,os,signal,subprocess,tempfile,time
        from pathlib import Path
        from tools.observe_display_timer_queue import render
        from tests.test_lsd_registration_observer import SOURCE
        structs=r'''
struct ipc_port {struct {unsigned int io_bits;} ip_object;struct {unsigned long receiver;} data;struct {struct {struct {unsigned int receiver_name;unsigned short msgcount,qlimit;unsigned int seqno;} port;} data;} ip_messages;};
struct entry {void *ie_object;unsigned int ie_bits;};
struct space {unsigned int is_table_size;struct entry *is_table;};
struct space fixture_space;
struct ipc_port fixture_port={.ip_object={0x80000000},.data={(unsigned long)&fixture_space},.ip_messages={{{777,1,5,0}}}};
struct entry entries[4]={{0},{0},{0},{&fixture_port,0x20000}};
struct space fixture_space={4,entries};
'''
        source=SOURCE.replace('extern void registration',structs+'\nextern void registration').replace('*(volatile int*)0=1;','usleep(350000); *(volatile int*)0=1;')
        root=Path(os.environ.get('XSIM_CONTAINER_REPLY_FIXTURE_ROOT','/mnt/DATA/xsim-linux-cache/minutetimer-fixtures'));root.mkdir(exist_ok=True)
        d=Path(tempfile.mkdtemp(dir=root));(d/'fixture.c').write_text(source)
        subprocess.run(['cc','-static','-g','-O0','-o',str(d/'fixture'),str(d/'fixture.c')],check=True,capture_output=True)
        cfg=dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=[],stages={},release_path=str(d/'go'),sample_interval=.1,profile_seconds=5,profile_threads=False,fixture_space='fixture_space',port_name=777)
        (d/'observer.gdb').write_text(render(cfg))
        child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go'),'fault'],stdout=subprocess.PIPE)
        try:
            end=time.monotonic()+5
            while not (d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
            result=subprocess.run(['gdb','-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'observer.gdb')],capture_output=True,text=True,timeout=15)
            (d/'stdout').write_text(result.stdout);(d/'stderr').write_text(result.stderr)
            row=json.loads(next(l.split(' ',1)[1] for l in result.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
            self.assertEqual(row['outcome'],'fault',result.stdout);self.assertIsNone(row['error'])
            events=[r for r in row['events'] if r['kind']=='timer_queue']
            self.assertGreaterEqual(len(events),1,result.stdout)
            self.assertEqual(events[0]['msgcount'],1);self.assertEqual(events[0]['name'],777)
            out,_=child.communicate(timeout=3);self.assertEqual(out,b'handled=2\n');self.assertEqual(child.returncode,-signal.SIGSEGV)
            self.assertEqual(len(row['traps']),1);self.assertIn('detached',row['detach'].lower())
        finally:
            if child.poll() is None:child.kill();child.wait()

    def test_server_capture_pins_identity_and_uses_no_breakpoints(self):
        from tools.observe_display_timer_queue import server_configuration
        cfg=server_configuration({'pid':12,'starttime':'34'},56,777)
        self.assertEqual((cfg['pid'],cfg['start_ticks'],cfg['client_pid'],cfg['port_name']),(12,'34',56,777))
        self.assertEqual(cfg['initial'],[])
        self.assertFalse(cfg['profile_threads'])
