import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import verify_display_backboardd_hid as m
class Lifecycle(unittest.TestCase):
    def test_rebase_keys_and_values(self):
        self.assertEqual(m.rebase({'old':['old/path']},[('old','new')]),{'new':['new/path']})
    def test_private_sockets(self):
        self.assertTrue(str(m.A).startswith('/mnt/DATA/xsim-linux-cache/display-hid-aux-'))

    def test_round_reservation_survives_interrupted_launch(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for i in range(3):
                p=root/('attempt'+str(i));p.mkdir();m.reserve_original(p)
            p=root/'attempt4';p.mkdir()
            with self.assertRaisesRegex(RuntimeError,'three-original'):m.reserve_original(p)

    def test_passive_identity_rejects_wrong_argv_before_memory_read(self):
        from unittest.mock import patch
        import observe_display_backboardd_hid as observer
        with patch.object(observer,'identity',side_effect=AssertionError('wrong argv')):
            with self.assertRaisesRegex(AssertionError,'wrong argv'):
                observer.passive_identity(dict(pid=123,birth='456'))

    def test_initialization_command_uses_qualified_signal_loop(self):
        from observe_display_backboardd_hid import initialization_command
        command=initialization_command(123,456)
        self.assertIn('r.selection_trace([(456, \'backboardd_main\')])',command[-1])
        self.assertIn('handle SIGALRM stop print pass',command)

    def test_early_watcher_ready_before_discovery_and_timeout(self):
        from unittest.mock import patch
        import tempfile
        import observe_display_backboardd_hid as observer
        with tempfile.TemporaryDirectory(dir=str(m.A),prefix='loader-identity-r12-test-') as d:
            ready=Path(d)/'ready'
            def rows():
                self.assertEqual(ready.read_text(),'watching\n')
                return [dict(pid=1,birth='2',argv='/usr/libexec/backboardd')]
            with patch.object(observer,'census',side_effect=rows),patch.object(observer,'initialize',return_value=7) as initialize:
                self.assertEqual(observer.watch_initialization(ready),7)
                initialize.assert_called_once_with(1,'2')
            with patch.object(observer.time,'monotonic',side_effect=[0,411]):
                with self.assertRaises(TimeoutError):observer.watch_initialization(ready)

    def test_proxy_join_requires_parent_namespace_and_mapping(self):
        from observe_display_backboardd_hid import proxy_join
        parent=dict(pid=12,birth='1',namespace='pid:[1]',maps='1000-2000 r-xp 0 00:01 3 /original/RuntimeRoot/sbin/launchd_sim',argv='parent')
        proxy=dict(pid=13,birth='2',namespace='pid:[1]',maps='1000-2000 r-xp 0 00:01 4 /original/RuntimeRoot/usr/libexec/xpcproxy_sim',argv='xpcproxy_sim com.apple.backboardd',status='PPid: 12\nNSpid: 13 7\n')
        self.assertEqual(proxy_join([parent,proxy])['nspid'],['13','7'])
        self.assertIsNone(proxy_join([dict(parent,namespace='pid:[2]'),proxy]))
        self.assertIsNone(proxy_join([parent,dict(proxy,argv='xpcproxy_sim com.apple.logd')]))
        self.assertIsNone(proxy_join([parent,dict(proxy,maps='')]))

    def test_r15_topic_and_phase_isolation(self):
        import tempfile,json
        from unittest.mock import patch
        self.assertEqual(m.topic_paths(False),('display-backboardd-hid-proxy-exec-20261029-r14','proxy-exec-r14-attempt'))
        self.assertEqual(m.topic_paths(True),('display-backboardd-hid-post-read-20261029-r15','post-read-r15-attempt'))
        with tempfile.TemporaryDirectory() as d:
            with patch.object(m,'E',Path(d)):
                for phase in ('registration','post-registration','cleanup'):m.phase_marker(phase)
                rows=[json.loads(l) for l in (Path(d)/'controller-phases.jsonl').read_text().splitlines()]
                self.assertEqual([r['phase'] for r in rows],['registration','post-registration','cleanup'])
                self.assertEqual(sorted(r['monotonic'] for r in rows),[r['monotonic'] for r in rows])
                for topic in (False,True):
                    root=Path(d)/m.topic_paths(topic)[0];root.mkdir()
                    for i in range(3):
                        attempt=root/('attempt'+str(i+1));attempt.mkdir();m.reserve_original(attempt)
                    attempt=root/'attempt4';attempt.mkdir()
                    with self.assertRaisesRegex(RuntimeError,'three-original'):m.reserve_original(attempt)

    def test_r16_selection_and_distinct_budget(self):
        import observe_display_backboardd_hid as observer
        import tempfile
        path='/original'+observer.MEDIA_SUFFIX
        self.assertTrue(observer.parent_read_selected(17,path,7230720,256))
        for args in [(0,path,7230720,256),(17,path+'x',7230720,256),(17,path,0,256),(17,path,7230720,255)]:
            self.assertFalse(observer.parent_read_selected(*args))
        self.assertEqual(m.topic_paths(False,True),('display-backboardd-hid-parent-operation-20261029-r16','parent-operation-r16-attempt'))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for mode in [(False,False),(True,False),(False,True)]:
                topic=root/m.topic_paths(*mode)[0];topic.mkdir()
                for i in range(3):
                    attempt=topic/('attempt'+str(i+1));attempt.mkdir();m.reserve_original(attempt)
                fourth=topic/'attempt4';fourth.mkdir()
                with self.assertRaisesRegex(RuntimeError,'three-original'):m.reserve_original(fourth)

    def test_r16_interrupted_pair_and_stack_refusal(self):
        import observe_display_backboardd_hid as observer
        import types,os,struct,tempfile
        from unittest.mock import patch
        hooks=[];events=[];regs=dict(rax=17,rdi=0,rsi=4096,rdx=256,r10=7230720,r8=0,r9=0,rsp=8192)
        class Hook:
            def __init__(self,*a,**k):self.enabled=True;hooks.append(self)
            def is_valid(self):return True
            def delete(self):self.enabled=False
        fake=types.SimpleNamespace(Breakpoint=Hook,BP_HARDWARE_BREAKPOINT=1,selected_inferior=lambda:types.SimpleNamespace(pid=os.getpid()),selected_thread=lambda:types.SimpleNamespace(ptid=(1,1,0)))
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/observer.MEDIA_SUFFIX.lstrip('/');path.parent.mkdir(parents=True);path.write_bytes(bytes(7230976))
            with path.open('rb') as f,patch.dict(sys.modules,gdb=fake):
                regs['rdi']=f.fileno()
                def read(a,n):
                    if a==8192:return struct.pack('<Q',100)
                    if a==95:return b'\xe8'+struct.pack('<i',200-7-100)
                    if a==193:return bytes.fromhex('8b4424084989ca')
                    return bytes(n)
                finish=observer.arm_parent_read(200,lambda a:dict(address=a),lambda kind,**row:events.append((kind,row)),read,lambda r:regs[r])
                hooks[0].stop()
                regs['rsp']+=1
                with self.assertRaisesRegex(RuntimeError,'stack mismatch'):hooks[1].stop()
                finish()
                final=events[-1][1]
                self.assertFalse(final['completed']);self.assertIsNotNone(final['pending'])
                self.assertEqual(final['pending']['registers']['r10'],7230720)
                self.assertFalse(any(h.enabled for h in hooks))
