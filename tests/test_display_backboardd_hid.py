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
                initialize.assert_called_once_with(1,'2',False)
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

    def test_registration_first_gate_order_and_refusals(self):
        import tempfile,json,time,hashlib
        from unittest.mock import patch
        from observe_display_hid_parent import registration_guard
        with tempfile.TemporaryDirectory() as d:
            attempt=Path(d)/'attempt1';attempt.mkdir();m.reserve_original(attempt)
            cmd=['docker','exec','xsim-display-aux','register-parent','client','service']
            events=['hosts','early-observer','load','registrar']
            def start():
                registration_guard(attempt/'registration-gate.json','attempt1')
                events.append('parent')
            for code,out in [(1,''),(None,''),(-9,''),(0,''),(0,'actual_managed_services_verified=1 original_endpoints_verified=0')]:
                (attempt/'register-parent.json').write_text(json.dumps(dict(command=cmd,exit_code=code,stdout=out)))
                with patch.object(m.owner,'E',attempt):
                    self.assertFalse(m.open_registration_gate(attempt,cmd,'client','service',time.monotonic(),start))
                self.assertEqual(events,['hosts','early-observer','load','registrar'])
                self.assertFalse((attempt/'registration-gate.json').exists())
            (attempt/'register-parent.json').write_text(json.dumps(dict(command=cmd,exit_code=0,stdout='actual_managed_services_verified=1 original_endpoints_verified=1 mode=register-parent simulator_boot_verified=0\n')))
            self.assertTrue(m.open_registration_gate(attempt,cmd,'client','service',time.monotonic(),start))
            self.assertEqual(events[-1],'parent')
            with self.assertRaises(RuntimeError):registration_guard(attempt/'registration-gate.json','attempt2')
            (attempt/'register-parent.json').write_text('{}')
            with self.assertRaises(RuntimeError):registration_guard(attempt/'registration-gate.json','attempt1')

    def test_registration_first_mixed_modes_refuse_before_launch(self):
        from unittest.mock import patch
        for mode in ('--post-read','--parent-operation','--parent-only','--loader','--receiver','--registrar'):
            with patch.object(sys,'argv',['verify','--registration-first','--attempt','1',mode]),patch.object(m,'current_lifetimes') as lifetime:
                with self.assertRaises(SystemExit):m.main()
                lifetime.assert_not_called()

    def test_fresh_startup_suffix_pid_rotation_and_truncation(self):
        import tempfile
        from unittest.mock import patch
        import observe_display_backboardd_hid as o
        with tempfile.TemporaryDirectory() as d:
            log=Path(d)/'log';log.write_text('backboardd[7:1] startup complete\n')
            before=(log.stat().st_ino,log.stat().st_size)
            row=dict(pid=123,birth='456',status='NSpid: 123 7\n')
            proof=dict(original_backboardd_proof=dict(sha256='f4e3c56c8368e2903fcb032197252e238a0670c716aadc50911b4bd4b0c5a64f'))
            with patch.object(o,'passive_identity',return_value=proof) as auth:
                self.assertFalse(o.startup_suffix(log,before,[row])['matched']);auth.assert_not_called()
                with log.open('a') as f:f.write('backboardd[8:2] startup complete\n')
                self.assertFalse(o.startup_suffix(log,before,[row])['matched'])
                with log.open('a') as f:f.write('backboardd[7:2] startup complete\n')
                self.assertEqual(o.startup_suffix(log,before,[row])['matched'],[123])
                with patch.object(o,'passive_identity',side_effect=AssertionError('lifetime mismatch')):
                    with self.assertRaises(AssertionError):o.startup_suffix(log,before,[row])
                log.rename(Path(d)/'old');log.write_text('backboardd[7] startup complete\n')
                self.assertEqual(o.startup_suffix(log,before,[row])['offset'],0)
                fresh=(log.stat().st_ino,log.stat().st_size);log.write_text('')
                with self.assertRaises(RuntimeError):o.startup_suffix(log,fresh,[row])

    def test_actual_controller_registration_order_and_failed_cleanup(self,selected_header=False,startup_first=False,witness=False,parent_withheld=False,interrupt=False):
        import tempfile,json,io,itertools
        from unittest.mock import patch
        for code,flags in [(0,True),(1,True),(0,False),(-9,False)]:
            with tempfile.TemporaryDirectory() as d:
                root=Path(d);area=root/'area';area.mkdir();config=area/'configuration';config.mkdir()
                (config/'manifest.json').write_text(json.dumps(dict(parent_service='service')))
                baseline=root/'baseline';baseline.touch();receipt=root/'qualification';receipt.touch()
                events=[];self_outer=self
                class Process:
                    pid=123
                    def __init__(self,cmd,stdout=None,**kw):
                        self.args=cmd;self.returncode=0;self.stdout=io.StringIO('1\n');self.polls=0
                        if 'Xvfb' in cmd:events.append('xvfb')
                        if any('observe_display_hid_parent.py' in str(a) for a in cmd):events.append('parent')
                        if parent_withheld:
                            self_outer.assertFalse(any('observe_display_hid_parent.py' in str(a) for a in cmd))
                            self_outer.assertNotIn('gdb',cmd)
                            self_outer.assertNotIn('strace',cmd)
                        if startup_first:
                            self_outer.assertNotIn('--initialization-watch',cmd)
                            self_outer.assertNotIn('--pid',cmd)
                        if '--initialization-watch' in cmd:
                            self_outer.assertEqual('--selected-header' in cmd,selected_header)
                        if '--proxy-watch' in cmd:
                            self_outer.assertNotIn('--selected-header',cmd)
                            self_outer.assertIn('--parent-operation',cmd)
                            events.append('passive-proxy')
                        if 'register-parent' in cmd:
                            events.append('register');self.returncode=code
                            if flags:stdout.write('actual_managed_services_verified=1 original_endpoints_verified=1 mode=register-parent simulator_boot_verified=0\n');stdout.flush()
                        if any('xsim-display'==Path(str(a)).name for a in cmd):(area/'frame.sock').touch()
                    def poll(self):
                        if startup_first and witness and 'register-parent' in self.args and self.polls<3:
                            self.polls+=1;return None
                        return self.returncode
                    def wait(self,**kw):return self.returncode
                    def kill(self):self.returncode=-9
                    def terminate(self):self.returncode=-15
                def record(name,cmd,**kw):
                    if name.startswith('startup-auth-'):
                        events.append('startup-auth');return json.dumps(proof)
                    if parent_withheld and 'cleanup-start' not in events:
                        self_outer.assertFalse(any(x in str(cmd) for x in ('SIGSTOP','/mem','--initialization-watch')))
                    if name=='detach-gdb':events.append('cleanup-start')
                    events.append(name);m.owner.save(name,dict(command=cmd,exit_code=0,stdout='',stderr=''));return ''
                clock=itertools.count(100,10)
                argv=['verify','--registration-first','--attempt','1','--baseline',str(baseline),'--qualification',str(receipt)]+(['--selected-header'] if selected_header else [])+(['--startup-first'] if startup_first else [])+(['--parent-withheld'] if parent_withheld else [])
                row=dict(pid=123,birth='34',namespace='pid:[5]',argv='/usr/libexec/backboardd',status='NSpid: 123 7\n',maps='1000-2000 r-xp 0 00:01 1 /original/RuntimeRoot/usr/libexec/backboardd')
                def census(name):
                    if interrupt and name.startswith('during-registration-'):raise KeyboardInterrupt('synthetic interruption')
                    if witness and (name.startswith('census-') or name.startswith('during-registration-')):
                        log=area/'oslog/com.apple.backboardd.stderr.log';log.parent.mkdir(exist_ok=True);log.write_text('backboardd[7] startup complete\n');return [row]
                    return []
                import observe_display_backboardd_hid as observer
                proof=dict(row,original_backboardd_proof=dict(sha256='f4e3c56c8368e2903fcb032197252e238a0670c716aadc50911b4bd4b0c5a64f'))
                with patch.object(observer,'passive_identity',return_value=proof) as auth,patch.object(sys,'argv',argv),patch.object(m,'ROOT',root),patch.object(m,'A',area),patch.object(m,'C',config),patch.object(m,'current_lifetimes'),patch('observe_display_hid_receiver.validate_qualification'),patch.object(m,'record',side_effect=record),patch.object(m,'census',side_effect=census),patch.object(m,'wait_text'),patch.object(m.subprocess,'Popen',Process),patch.object(m.time,'sleep'),patch.object(m.time,'monotonic',side_effect=lambda:next(clock)):
                    if interrupt:
                        with self.assertRaises(KeyboardInterrupt):m.main()
                    elif witness:m.main()
                    else:
                        with self.assertRaisesRegex(RuntimeError,'startup complete'):m.main()
                    self.assertEqual(events.count('startup-auth'),1 if witness and not interrupt else 0)
                    auth.assert_not_called()
                self.assertLess(events.index('load-original'),events.index('register'))
                self.assertIn('passive-proxy',events)
                self.assertIn('unregister',events);self.assertIn('unload',events)
                if parent_withheld:
                    self.assertNotIn('parent',events)
                    self.assertEqual((root/'.cache/evidence/display-backboardd-hid-parent-withheld-20261029-r20/attempt1/registration-gate.json').exists(),code==0 and flags and not interrupt)
                elif code==0 and flags:self.assertLess(events.index('register'),events.index('parent'))
                else:self.assertNotIn('parent',events)

    def test_selected_controller_registration_order_and_failed_cleanup(self):
        self.test_actual_controller_registration_order_and_failed_cleanup(selected_header=True)

    def test_initialization_join_requires_same_pid_birth_namespace_image(self):
        import json
        from observe_display_backboardd_hid import initialization_join
        candidate=dict(pid=12,birth='34',namespace='pid:[5]')
        boundary=dict(pid=12,name='backboardd_main',proof=dict(sha256='f4e3c56c8368e2903fcb032197252e238a0670c716aadc50911b4bd4b0c5a64f'))
        text='SELECTION_ARMED '+json.dumps(candidate)+'\nSELECTION_BOUNDARY '+json.dumps(boundary)
        self.assertTrue(initialization_join(text,candidate))
        for wrong in (dict(candidate,pid=13),dict(candidate,birth='35'),dict(candidate,namespace='pid:[6]')):
            self.assertIsNone(initialization_join(text,wrong))
        self.assertIsNone(initialization_join(text.replace(boundary['proof']['sha256'],'wrong'),candidate))

class SelectedHeader(unittest.TestCase):
    def test_distinct_topic_and_order_refusal(self):
        from unittest.mock import patch
        self.assertEqual(m.topic_paths(False,False,True,True),('display-backboardd-hid-selected-header-20261029-r18','selected-header-r18-attempt'))
        with patch.object(sys,'argv',['verify','--selected-header','--attempt','1']),patch.object(m,'current_lifetimes') as lifetime:
            with self.assertRaises(SystemExit):m.main()
            lifetime.assert_not_called()
    def test_selected_command_and_frozen_production_predicate(self):
        import observe_display_backboardd_hid as h
        self.assertIn('selected_header=True',str(h.initialization_command(1,2,3,True)))
        self.assertEqual(h.SELECTED_SITES,(960329,1048709,1048714))
        self.assertEqual(len(bytes.fromhex(h.SELECTED_SAMPLE)),64)

class StartupFirst(unittest.TestCase):
    def test_actual_success_and_failure_no_early_observer(self):
        Lifecycle().test_actual_controller_registration_order_and_failed_cleanup(startup_first=True)
        Lifecycle().test_actual_controller_registration_order_and_failed_cleanup(startup_first=True,witness=True)

    def test_topic_and_mode_refusal(self):
        from unittest.mock import patch
        self.assertEqual(m.topic_paths(False,False,True,False,True)[0],'display-backboardd-hid-startup-first-20261029-r19')
        for args in [[],['--registration-first','--selected-header']]:
            with patch.object(sys,'argv',['verify','--startup-first','--attempt','1']+args):
                with self.assertRaises(SystemExit):m.main()

    def test_actual_log_no_read_until_witness_and_lifetime_refusals(self):
        import tempfile
        from unittest.mock import patch
        import observe_display_backboardd_hid as o
        row=dict(pid=12,birth='34',namespace='pid:[5]',status='NSpid: 12 7\n',maps='1000-2000 r-xp 0 00:01 1 /original/RuntimeRoot/usr/libexec/backboardd')
        proof=dict(row,original_backboardd_proof=dict(sha256='f4e3c56c8368e2903fcb032197252e238a0670c716aadc50911b4bd4b0c5a64f'))
        with tempfile.TemporaryDirectory() as d:
            log=Path(d)/'log';log.write_text('backboardd[7] startup complete\n');before=(log.stat().st_ino,log.stat().st_size)
            with patch.object(o,'passive_identity',return_value=proof) as auth:
                self.assertEqual(o.startup_suffix(log,before,[row],strict=True)['matched'],[]);auth.assert_not_called()
                with log.open('a') as f:f.write('backboardd[8] startup complete\n')
                self.assertEqual(o.startup_suffix(log,before,[row],strict=True)['matched'],[]);auth.assert_not_called()
                with log.open('a') as f:f.write('backboardd[7] startup complete\n')
                self.assertEqual(o.startup_suffix(log,before,[row],strict=True)['matched'],[12])
            for wrong in [dict(proof,pid=13),dict(proof,birth='35'),dict(proof,namespace='pid:[6]'),dict(proof,status='NSpid: 12 8\n'),dict(proof,original_backboardd_proof=dict(sha256='wrong'))]:
                with patch.object(o,'passive_identity',return_value=wrong):
                    with self.assertRaises(RuntimeError):o.startup_suffix(log,before,[row],strict=True)

class ParentWithheld(unittest.TestCase):
    def test_actual_absence_and_pre_return_witness(self):
        for witness in (False,True):
            Lifecycle().test_actual_controller_registration_order_and_failed_cleanup(startup_first=True,parent_withheld=True,witness=witness)

    def test_actual_interruption_cleanup(self):
        Lifecycle().test_actual_controller_registration_order_and_failed_cleanup(startup_first=True,parent_withheld=True,interrupt=True,witness=True)

    def test_distinct_topic_and_missing_flags_refuse_before_launch(self):
        from unittest.mock import patch
        self.assertEqual(m.topic_paths(False,False,True,False,True,True)[0],'display-backboardd-hid-parent-withheld-20261029-r20')
        for flags in ([],['--registration-first'],['--startup-first']):
            with patch.object(sys,'argv',['verify','--parent-withheld','--attempt','1']+flags),patch.object(m.subprocess,'Popen') as launch:
                with self.assertRaises(SystemExit):m.main()
                launch.assert_not_called()

def _mkdir(path):
    path.mkdir();return path

def startup_fixture_context(case,attempt,birth_floor,namespace,registered=None):
    import json,time,hashlib
    import observe_display_backboardd_hid as h
    import os
    gatecase=case/attempt;gatecase.mkdir()
    command=['fixture','register-parent','client','service']
    (gatecase/'register-parent.json').write_text(json.dumps(dict(command=command,exit_code=0,
        stdout='actual_managed_services_verified=1 original_endpoints_verified=1 mode=register-parent simulator_boot_verified=0\n')))
    (gatecase/'original-reserved.json').write_text('{}')
    now=time.monotonic()
    gate=dict(attempt=attempt,command=command,client='client',service='service',phase='post-registration',
              completed_monotonic=now if registered is None else registered,
              receipt_sha256=hashlib.sha256((gatecase/'register-parent.json').read_bytes()).hexdigest(),
              reservation_sha256=hashlib.sha256((gatecase/'original-reserved.json').read_bytes()).hexdigest())
    (gatecase/'registration-gate.json').write_text(json.dumps(gate))
    return dict(registration_gate=str(gatecase/'registration-gate.json'),
                prefix=str(m.P),census_monotonic=time.monotonic(),
                baseline=dict(attempt=attempt,originals=[],prefix=str(m.P),namespace=namespace,
                              monotonic=gate['completed_monotonic']-.01,birth_floor=birth_floor,owner_host=h.process_lifetime(os.getpid())))


class PostMarker(unittest.TestCase):
    def test_real_multithread_gate_snapshot_refusals_signals_detach_fault(self):
        import tempfile,subprocess,hashlib,json,os,time,signal
        import observe_display_backboardd_hid as h
        # Small synthetic streams participate in a real sub-three-second
        # deadline; keep their writes off the busy runtime cache disk. The
        # image retains the /mnt/DATA identity required by the fixture gate.
        with tempfile.TemporaryDirectory(dir='/dev/shm', prefix='hid-post-marker-') as d, \
             tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/display-backboardd-hid-container-deadline-20261030-r24', prefix='hid-fixture-image-') as images:
            p=Path(d);src=Path(images)/'fixture.c';exe=Path(images)/'fixture';log=p/'log';release=p/'release'
            src.write_text(CONTAINER_FIXTURE)
            subprocess.run(['cc','-g','-O0','-pthread','-o',str(exe),str(src)],check=True,capture_output=True)
            log.write_text('backboardd[1] StartWindowServer: main display info: stale\n')
            cursor=h.MarkerCursor(log,'attempt1')
            subprocess.run([sys.executable,str(m.ROOT/'tools/disk_floor.py')],check=True,capture_output=True)
            baseline_time=time.monotonic()
            birth_floor=int(float(Path('/proc/uptime').read_text().split()[0])*os.sysconf('SC_CLK_TCK'))
            time.sleep(.02)  # Distinct kernel birth tick after the before-launch baseline.
            with log.open('ab') as writer:
                proc=subprocess.Popen([str(exe),str(release)],stdout=subprocess.PIPE,stderr=writer)
                try:
                    for _ in range(500):
                        if b'synthetic' in log.read_bytes():break
                        time.sleep(.01)
                    expected=h.process_lifetime(proc.pid);suffix=str(exe);digest=hashlib.sha256(exe.read_bytes()).hexdigest()
                    for wrong in (dict(expected,birth='0'),dict(expected,namespace='pid:[0]'),dict(expected,argv='00'),dict(expected,pid=os.getpid())):
                        with self.assertRaises((RuntimeError,ValueError,StopIteration)):h.marker_gate(cursor,'attempt1',wrong,suffix,digest)
                    with self.assertRaises(ValueError):h.marker_gate(cursor,'attempt1',expected,suffix,'0'*64)
                    with self.assertRaisesRegex(RuntimeError,'wrong attempt'):h.marker_gate(cursor,'attempt2',expected,suffix,digest)
                    self.assertIsNone(h.marker_gate(cursor,'attempt1',dict(expected,nspid=['0']),suffix,digest))
                    gate=h.marker_gate(cursor,'attempt1',expected,suffix,digest)
                    self.assertTrue(any(r.get('matches_log') and r['fd']==2 for r in gate['descriptors']))
                    stale=h.MarkerCursor(log,'attempt1')
                    self.assertIsNone(h.marker_gate(stale,'attempt1',expected,suffix,digest))
                    with self.assertRaisesRegex(RuntimeError,'fresh same-PID marker absent'):
                        h.post_marker_snapshot(stale,'attempt1',expected,suffix,digest,evidence=p/'no-marker')
                    self.assertNotIn('command',json.loads((p/'no-marker/result.json').read_text()));stale.close()
                    duplicate=p/'unrouted';duplicate.write_bytes(log.read_bytes()[:cursor.offset])
                    other=h.MarkerCursor(duplicate,'attempt1')
                    with duplicate.open('ab') as f:f.write(log.read_bytes()[cursor.offset:])
                    with self.assertRaisesRegex(RuntimeError,'descriptor route absent'):h.marker_gate(other,'attempt1',expected,suffix,digest)
                    other.close()
                    original=log.read_bytes()
                    log.write_bytes(b'X'+original[1:])
                    with self.assertRaisesRegex(RuntimeError,'prefix rewritten'):h.marker_gate(cursor,'attempt1',expected,suffix,digest)
                    log.write_bytes(original+b'x'*1048577)
                    with self.assertRaisesRegex(RuntimeError,'exceeds bound'):h.marker_gate(cursor,'attempt1',expected,suffix,digest)
                    log.write_bytes(original)
                    with self.assertRaisesRegex(RuntimeError,'shared deadline exhausted'):
                        h.post_marker_snapshot(cursor,'attempt1',expected,suffix,digest,
                            deadline=time.monotonic()-.01,evidence=p/'expired')
                    self.assertNotIn('command',json.loads((p/'expired/result.json').read_text()))
                    with self.assertRaisesRegex(RuntimeError,'shared clock mismatch'):
                        h.post_marker_snapshot(cursor,'attempt1',expected,suffix,digest,
                            clock={},evidence=p/'clock-refusal')
                    with self.assertRaisesRegex(RuntimeError,'shared deadline exhausted'):
                        h.post_marker_snapshot(cursor,'attempt1',expected,suffix,digest,
                            deadline=time.monotonic()+.1,reserve=.2,evidence=p/'insufficient-reserve')
                    from unittest.mock import patch
                    replace=Path.replace
                    def slow_dispatch(path,target):
                        if path.name=='result.pending' and json.loads(path.read_text())['phases'][-1]['phase']=='dispatch':time.sleep(.3)
                        return replace(path,target)
                    with patch.object(Path,'replace',slow_dispatch),patch.object(h.subprocess,'Popen') as launch:
                        with self.assertRaisesRegex(RuntimeError,'shared deadline exhausted'):
                            h.post_marker_snapshot(cursor,'attempt1',expected,suffix,digest,
                                deadline=time.monotonic()+.25,reserve=.1,evidence=p/'publication-crossing')
                        launch.assert_not_called()
                    crossing=json.loads((p/'publication-crossing/result.json').read_text())
                    self.assertFalse(crossing['success']);self.assertGreater(crossing['phases'][-1]['monotonic'],crossing['deadline'])
                    result=h.post_marker_snapshot(cursor,'attempt1',expected,suffix,digest,
                        deadline=time.monotonic()+2.817838347,clock=h.clock_identity(),evidence=p/'success')
                    frames=[json.loads(l.split(' ',1)[1]) for l in result['stdout'].splitlines() if l.startswith('RAW_PC ')]
                    assert_known_read(frames,log.read_text())
                    self.assertGreaterEqual(len(frames),2);self.assertGreaterEqual(len(result['untraced_tasks']),2)
                    self.assertTrue(all(r['tracer']=='0' for r in result['untraced_tasks']))
                    self.assertTrue(all(r['registers']['rip'] and r['registers']['rsp'] for r in frames))
                    marker_bytes=log.read_bytes();log.write_bytes(cursor.prefix+b'host census fixture without display marker\n')
                    context=startup_fixture_context(p,'attempt1',birth_floor,expected['namespace'])
                    context['baseline']['monotonic']=baseline_time
                    early=dict(context)
                    reservation=Path(context['registration_gate']).parent/'original-reserved.json'
                    early.pop('registration_gate')
                    early['registration_launch']=dict(command=['fixture','register-parent','client','service'],
                        monotonic=context['baseline']['monotonic'],reservation=str(reservation),
                        reservation_sha256=hashlib.sha256(reservation.read_bytes()).hexdigest())
                    self.assertEqual(h.startup_census_gate(early,'attempt1',expected,suffix,digest)['registration']['phase'],'registration-in-flight')
                    reservation.write_text('changed')
                    with self.assertRaisesRegex(RuntimeError,'reservation mismatch'):
                        h.startup_census_gate(early,'attempt1',expected,suffix,digest)
                    reservation.write_text('{}')
                    # No main-display marker: actual new gate, same live authored process.
                    for label,change in [('birth',dict(birth='0')),('namespace',dict(namespace='pid:[0]'))]:
                        from unittest.mock import patch
                        with patch.object(h.subprocess,'Popen') as launch:
                            with self.assertRaises(RuntimeError):
                                h.post_marker_snapshot(None,'attempt1',dict(expected,**change),suffix,digest,
                                    evidence=p/('startup-wrong-'+label),startup_context=context)
                            launch.assert_not_called()
                    import copy
                    for label in ('pre-registration','stale','image','deadline','observer-namespace','owner-host'):
                        bad=copy.deepcopy(context)
                        if label=='pre-registration':bad['census_monotonic']=0
                        if label=='stale':bad['baseline']['birth_floor']=int(expected['birth'])
                        if label=='observer-namespace':bad['baseline']['observer_namespace']='pid:[0]'
                        if label=='owner-host':bad['baseline']['owner_host']['birth']='0'
                        with patch.object(h.subprocess,'Popen') as launch:
                            with self.assertRaises(RuntimeError):
                                h.post_marker_snapshot(None,'attempt1',expected,suffix,'0'*64 if label=='image' else digest,
                                    deadline=time.monotonic()+(.01 if label=='deadline' else 10),
                                    evidence=p/('startup-refuse-'+label),startup_context=bad)
                            launch.assert_not_called()
                    started=h.post_marker_snapshot(None,'attempt1',expected,suffix,digest,
                        deadline=time.monotonic()+10,evidence=p/'startup-success',startup_context=context)
                    self.assertIn('RAW_PC ',started['stdout'])
                    exe.chmod(0o555)
                    request=dict(mode='startup-census',attempt='attempt1',lifetime=expected,
                        startup_context=context,synthetic_image=dict(path=str(exe),size=exe.stat().st_size,sha256=digest),
                        deadline=time.monotonic()+10,clock=h.clock_identity(),evidence=str(p/'startup-request-result'),reserve=1.)
                    (p/'request.json').write_text(json.dumps(request))
                    route=subprocess.run([sys.executable,str(m.ROOT/'tools/observe_display_backboardd_hid.py'),
                        '--post-marker-request',str(p/'request.json'),'--absolute-deadline',str(request['deadline'])],
                        capture_output=True,text=True,timeout=12)
                    (p/'request-route.json').write_text(json.dumps(dict(exit_code=route.returncode,stdout=route.stdout,stderr=route.stderr)))
                    self.assertEqual(route.returncode,0,route.stderr)
                    self.assertIn('RAW_PC ',route.stdout)
                    sent=[]
                    def pending(evidence,debugger):
                        raw=(evidence/'raw.stdout').read_text()
                        if 'RAW_SAMPLE_COMPLETE ' in raw and not sent:
                            self.assertIn('ATTACHED_READY ',raw)
                            statuses=[(t/'status').read_text() for t in (Path('/proc')/str(proc.pid)/'task').iterdir()]
                            self.assertTrue(all('TracerPid:\t'+str(debugger.pid) in st for st in statuses))
                            os.kill(proc.pid,signal.SIGRTMIN+1);os.kill(proc.pid,signal.SIGTRAP);sent.append(True)
                    with self.assertRaisesRegex(RuntimeError,'snapshot incomplete') as timeout_failure:
                        h.post_marker_snapshot(None,'attempt1',expected,suffix,digest,
                            deadline=time.monotonic()+2.817838347,hold=True,evidence=p/'attached-timeout',on_stream=pending,startup_context=context)
                    partial=json.loads((p/'attached-timeout/result.json').read_text())
                    self.assertTrue(sent);self.assertTrue(partial['timed_out'])
                    self.assertIn('ATTACHED_READY ',partial['stdout']);self.assertIn('RAW_PC ',partial['stdout'])
                    self.assertTrue(all(r['tracer']=='0' for r in partial['untraced_tasks']))
                    self.assertTrue(any(r['phase']=='live-detach-verified' for r in partial['phases']))
                    log.write_bytes(marker_bytes)
                    changed=[]
                    def fail_postcheck(evidence,debugger):
                        if 'RAW_SAMPLE_COMPLETE ' in (evidence/'raw.stdout').read_text() and not changed:
                            log.rename(p/'rotated');log.write_text('replacement');changed.append(True)
                    with self.assertRaisesRegex(RuntimeError,'rotated'):
                        h.post_marker_snapshot(cursor,'attempt1',expected,suffix,digest,
                            deadline=time.monotonic()+4,reserve=1.5,hold=True,evidence=p/'postcheck-refusal',on_stream=fail_postcheck)
                    self.assertIn('RAW_PC ',(p/'postcheck-refusal/raw.stdout').read_text())
                    self.assertIn('rotated',json.loads((p/'postcheck-refusal/result.json').read_text())['error'])
                    log.unlink();(p/'rotated').rename(log)
                    log.rename(p/'old');log.write_text('replacement')
                    with self.assertRaisesRegex(RuntimeError,'rotated'):h.marker_gate(cursor,'attempt1',expected,suffix,digest)
                    log.unlink();(p/'old').rename(log)
                    log.write_bytes(b'')
                    with self.assertRaisesRegex(RuntimeError,'truncated'):h.marker_gate(cursor,'attempt1',expected,suffix,digest)
                    release.touch();out=proc.communicate(timeout=10)[0]
                    (p/'fixture.stdout').write_bytes(out)
                    (p/'fixture-exit.json').write_text(json.dumps(dict(exit_code=proc.returncode)))
                    self.assertEqual(proc.returncode,-signal.SIGSEGV);self.assertIn(b'HANDLERS 3 3',out)
                finally:
                    if os.environ.get('HID_QUALIFICATION_EVIDENCE'):
                        import shutil
                        shutil.copytree(p,Path(os.environ['HID_QUALIFICATION_EVIDENCE'])/p.name)
                    cursor.close()
                    if proc.poll() is None:proc.kill();proc.wait()
                    proc.stdout.close()


class DeadlineDispatch(unittest.TestCase):
    def test_actual_dispatch_nonempty_timeout_and_success(self):
        import tempfile,time
        from unittest.mock import patch
        # This checks dispatch behavior; the separate container qualification
        # measures the production budget. Keep receipts even if an assertion fails.
        root=Path(tempfile.mkdtemp(dir='/mnt/DATA/xsim-linux-cache',prefix='hid-dispatch-unit-'))
        with patch.object(m,'E',root),patch.object(m.owner,'E',root):
            self.assertIn('sentinel',m.deadline_record('success',[sys.executable,'-c',"print('sentinel',flush=True)"],time.monotonic()+10))
            with self.assertRaisesRegex(RuntimeError,'durable output retained'):
                m.deadline_record('timeout',[sys.executable,'-c',"import time;print('sentinel',flush=True);time.sleep(5)"],time.monotonic()+.5)
            self.assertIn('sentinel',(root/'timeout.stdout').read_text())
            with self.assertRaises(TimeoutError):m.deadline_record('expired',[sys.executable,'-c',"raise Exception('must not launch')"],time.monotonic()-.1)

def assert_known_read(frames,log):
    expected=next(l.split()[1:] for l in log.splitlines() if l.startswith('EXPECTED_RECVMSG '))
    fd,buffer,pc=map(int,expected)
    row=next(r for r in frames if r['registers']['orig_rax']==47 and r['registers']['rdi']==fd)
    regs=row['registers']
    assert regs['rsi']==buffer and regs['rdx']==0 and regs['rip']==pc,(regs,expected)
    assert all(k in regs for k in __import__('observe_display_backboardd_hid').SNAPSHOT_REGISTERS)
    assert row['recvmsg']['decoded'] and 'metadata_error' not in row['recvmsg']
    assert row['recvmsg']['iovlen']==1 and row['recvmsg']['control_capacity']==128
    assert row['recvmsg']['fd_identity'].startswith('socket:[')

class SyscallState(unittest.TestCase):
    def test_unavailable_register_and_invalid_extents(self):
        import observe_display_backboardd_hid as h
        def evaluate(name):
            if name=='$orig_rax':raise ValueError('unavailable test register')
            return 1
        regs,errors=h.sample_registers(evaluate)
        self.assertIsNone(regs['orig_rax']);self.assertIn('unavailable',errors['orig_rax'])
        def forbidden(a,n):raise AssertionError('invalid pointer read')
        self.assertFalse(h.recvmsg_metadata(regs,forbidden,'',0)['decoded'])
        for pointer in (0,-1,2**64-8):
            with self.assertRaises(ValueError):h.bounded_read(forbidden,'',pointer,56)
        bad=h.recvmsg_metadata(dict(orig_rax=47,rdi=-1,rsi=0,rdx=0),forbidden,'',0)
        self.assertIn('metadata_error',bad);self.assertEqual(bad['fd'],-1)

    def test_dyld_candidate_segment_translation_and_stale_stack_image(self):
        import observe_display_backboardd_hid as h
        import struct,copy,hashlib
        data=Path('/mnt/DATA/xsim-linux-cache/display-host-bridge-installable-v3/provider/dyld').read_bytes()
        slide=0x700000000000;caller=slide+0x10508c
        raw=dict(registers=dict(rip=slide+0xea74b,rsp=0x1000,rbp=0x1048),
                 rip_bytes=data[0xea74b:0xea74b+32].hex(),rsp_bytes=struct.pack('<QQ',caller,47).hex(),
                 rbp_bytes='00'*32,stack_candidate=dict(address=caller,call_bytes=data[0x105087:0x105087+21].hex()))
        module=dict(sha256=hashlib.sha256(data).hexdigest(),file_offset=0xea74b)
        proof=h.validate_dyld_candidate(raw,module,data)
        self.assertEqual(proof['slide'],slide);self.assertEqual(proof['return_vm'],0x10508c)
        stale=copy.deepcopy(raw);stale['rsp_bytes']=struct.pack('<QQ',caller+1,47).hex()
        with self.assertRaisesRegex(ValueError,'stale stack'):h.validate_dyld_candidate(stale,module,data)
        stale=copy.deepcopy(raw);stale['stack_candidate']['call_bytes']='00'*21
        with self.assertRaisesRegex(ValueError,'code mismatch'):h.validate_dyld_candidate(stale,module,data)
        with self.assertRaisesRegex(ValueError,'pin mismatch'):h.validate_dyld_candidate(raw,dict(module,sha256='0'*64),data)

    def test_recvmsg_header_capacity_and_count_bounds(self):
        import observe_display_backboardd_hid as h
        import struct,os
        maps='1000-2000 rw-p 0 00:00 0 test'
        header=struct.pack('<QI4xQQQQi4x',0,0,0x1100,17,0,4096,0)
        calls=[]
        def read(a,n):calls.append((a,n));return header
        row=h.recvmsg_metadata(dict(orig_rax=47,rdi=-1,rsi=0x1000,rdx=-1),read,maps,os.getpid())
        self.assertEqual(calls,[(0x1000,56)]);self.assertIn('exceeds 16',row['metadata_error'])
        self.assertEqual(row['flags'],-1);self.assertIn('not received',row['scope'])

CONTAINER_FIXTURE = '\n#include <pthread.h>\n#include <signal.h>\n#include <stdio.h>\n#include <unistd.h>\n#include <sys/socket.h>\n#include <sys/prctl.h>\n#include <sys/resource.h>\nvolatile sig_atomic_t rt,tr,done;\nint pipes[2];char sample_byte;char control[128];struct iovec iov={&sample_byte,1};struct msghdr message={.msg_iov=&iov,.msg_iovlen=1,.msg_control=control,.msg_controllen=128};\nextern char fixture_after_syscall;\nvoid handler(int s){if(s==SIGTRAP)tr++;else rt++;}\nvoid *worker(void *x){while(!done){long result;asm volatile("syscall\\n.globl fixture_after_syscall\\nfixture_after_syscall:" : "=a"(result) : "a"(47L),"D"((long)pipes[0]),"S"(&message),"d"(0L) : "rcx","r11","memory");}return 0;}\nint main(int c,char **v){if(c>2 && !freopen(v[2],"a",stderr))return 2;struct rlimit r={0,0};setrlimit(RLIMIT_CORE,&r);\nprctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);\nsocketpair(AF_UNIX,SOCK_DGRAM,0,pipes);pthread_t t;pthread_create(&t,0,worker,0);raise(SIGRTMIN+1);raise(SIGTRAP);\ndprintf(2,"EXPECTED_RECVMSG %d %lu %lu\\n",pipes[0],(unsigned long)&message,(unsigned long)&fixture_after_syscall);\ndprintf(2,"backboardd[%d] StartWindowServer: main display info: synthetic\\n",getpid());\nwhile(access(v[1],F_OK))usleep(1000);\nraise(SIGRTMIN+1);raise(SIGTRAP);done=1;write(pipes[1],"x",1);pthread_join(t,0);\nprintf("HANDLERS %d %d\\n",rt,tr);fflush(stdout);*(volatile int*)0=1;\n}\n'

def qualify_container_path(evidence,startup=False):
    """Explicit live qualification, invoked separately from the ordinary hook."""
    import json,os,subprocess,time,hashlib,signal
    import observe_display_backboardd_hid as h
    root=Path('/mnt/DATA/xsim-linux-cache/display-backboardd-hid-container-deadline-20261030-r24')/evidence.name
    root.mkdir(parents=True,exist_ok=False)
    fixture=root/'fixture';src=root/'fixture.c';src.write_text(CONTAINER_FIXTURE.replace('StartWindowServer: main display info:', 'startup census fixture:') if startup else CONTAINER_FIXTURE)
    m.E=evidence;m.owner.E=evidence;evidence.mkdir(parents=True,exist_ok=False)
    def run(name,command,timeout=20):
        started=time.monotonic()
        r=subprocess.run(command,capture_output=True,text=True,timeout=timeout)
        m.save(name,dict(command=command,exit_code=r.returncode,stdout=r.stdout,stderr=r.stderr,elapsed_seconds=time.monotonic()-started))
        if r.returncode:raise RuntimeError(name+' failed')
        return r.stdout
    if fixture.exists():fixture.chmod(0o755)
    run('compile',['cc','-static','-g','-O0','-pthread','-o',str(fixture),str(src)])
    # Pad our ELF, never Apple data. Authenticate every byte at the original size.
    size=int(run('original-size',m.D+['stat','-Lc','%s',str(m.O/'usr/libexec/backboardd')]).strip())
    with fixture.open('ab') as out:out.truncate(size)
    fixture.chmod(0o555)
    image=dict(path=str(fixture),size=size,sha256=hashlib.sha256(fixture.read_bytes()).hexdigest())
    imagepath=root/'image.json';imagepath.write_text(json.dumps(image));imagepath.chmod(0o444)
    m.save('synthetic-image',dict(image=image,source_sha256=hashlib.sha256(src.read_bytes()).hexdigest()))
    results=[]
    for label,hold in [('success',False),('attached-timeout',True),('supervisor-cancel',True)]:
        case=evidence/label;case.mkdir();m.E=case;m.owner.E=case
        release=root/(label+'-release');log=root/(label+'-log');log.write_text('stale\n')
        cursor=h.MarkerCursor(log,label)
        run('disk-floor',[sys.executable,str(m.ROOT/'tools/disk_floor.py')])
        baseline=json.loads(run('startup-prelaunch-baseline',m.D+['python3','-c',"import os,time,json;print(json.dumps(dict(namespace=os.readlink('/proc/self/ns/pid'),monotonic=time.monotonic(),birth_floor=int(float(open('/proc/uptime').read().split()[0])*os.sysconf('SC_CLK_TCK')))))"]))
        assert not json.loads(run('startup-originals-before',m.D+['python3','/workspace/tools/observe_display_backboardd_hid.py']))
        with log.open('ab') as writer,(case/'fixture.stdout').open('wb') as out:
            proc=subprocess.Popen(m.D+[str(fixture),str(release),str(log)],stdout=out,stderr=writer)
            expected=None
            try:
                # Simulated registration+240, late marker remainder; no refreshed clock.
                registered=time.monotonic()-(240-2.817838347);deadline=registered+240
                started=time.monotonic();rows=[]
                while time.monotonic()<deadline:
                    rows=json.loads(m.deadline_record('census-'+str(time.monotonic_ns()),m.D+['python3','/workspace/tools/observe_display_backboardd_hid.py','--synthetic-census',str(imagepath)],deadline))
                    raw=bytes.fromhex(cursor.suffix(label)['raw_hex'])
                    if rows and (startup or b'main display info:' in raw):break
                    time.sleep(.005)
                if len(rows)!=1:raise RuntimeError('synthetic census not unique')
                expected=h.process_lifetime(proc.pid) # local docker client only, not target ownership
                target=rows[0]
                import threading
                stop=threading.Event();pending=[]
                def queue_pending():
                    raw=case/'post-marker-durable/raw.stdout'
                    while not stop.is_set() and time.monotonic()<deadline:
                        if raw.exists() and 'RAW_SAMPLE_COMPLETE ' in raw.read_text():
                            command="import sys,os,signal,json,pathlib;sys.path.insert(0,'/workspace/tools');import observe_display_backboardd_hid as h;p=int(sys.argv[1]);assert h.process_lifetime(p)['birth']==sys.argv[2];tasks=[(t/'status').read_text() for t in (pathlib.Path('/proc')/str(p)/'task').iterdir()];tracers={int(next(l.split()[1] for l in s.splitlines() if l.startswith('TracerPid:'))) for s in tasks};assert len(tracers)==1 and 0 not in tracers;print(json.dumps(h.process_lifetime(tracers.pop())),flush=True);os.kill(p,signal.SIGRTMIN+1);os.kill(p,signal.SIGTRAP)"
                            try:
                                pending.append(run('pending-signals',m.D+['python3','-c',command,str(target['pid']),target['birth']]))
                                if label=='supervisor-cancel':
                                    ownership=json.loads(next(l.split(' ',1)[1] for l in (case/'post-marker-snapshot.stderr').read_text().splitlines() if l.startswith('REMOTE_OWNERSHIP ')))
                                    worker=ownership['worker']
                                    run('stop-attached-worker',m.D+['python3','-c',"import sys,os,signal;sys.path.insert(0,'/workspace/tools');import observe_display_backboardd_hid as h;p=int(sys.argv[1]);assert h.process_lifetime(p)['birth']==sys.argv[2];os.kill(p,signal.SIGSTOP)",str(worker['pid']),worker['birth']])
                                    # Kill only this dispatch's local Docker client, by exact
                                    # child argv/path from /proc, never a container process name.
                                    children=Path('/proc/self/task/'+str(os.getpid())+'/children').read_text().split()
                                    matches=[int(p) for p in children if b'--post-marker-request' in Path('/proc',p,'cmdline').read_bytes()]
                                    assert len(matches)==1
                                    os.kill(matches[0],signal.SIGKILL)
                                    pending.append(dict(local_client=matches[0],ownership=ownership))
                            except Exception as ex:pending.append(str(ex))
                            return
                        stop.wait(.005)
                thread=threading.Thread(target=queue_pending)
                if hold:thread.start()
                context=None
                if startup:
                    context=startup_fixture_context(_mkdir(root/label),label,baseline['birth_floor'],baseline['namespace'],registered)
                    context['baseline']['owner_host']=json.loads(run('startup-fixture-owner',m.D+['python3','-c',"import json,sys;sys.path.insert(0,'/workspace/tools');from observe_display_backboardd_hid import process_lifetime;print(json.dumps(process_lifetime(int(sys.argv[1]))))",str(target['pid'])]))
                    context['baseline']['monotonic']=baseline['monotonic']
                    # Fixture registration is placed after the genuine before-launch baseline.
                    gatepath=Path(context['registration_gate']);gate=json.loads(gatepath.read_text());gate['completed_monotonic']=started;gatepath.write_text(json.dumps(gate))
                try:m.dispatch_fresh_marker(cursor,target,deadline,synthetic_image=image,hold=hold,startup_context=context)
                except Exception as ex:failure=str(ex)
                else:failure=None
                finally:
                    stop.set()
                    if hold:thread.join(timeout=2)
                m.save('pending-result',dict(pending=pending,thread_alive=thread.is_alive()))
                if not hold:
                    assert failure is None,failure
                    captured=json.loads((case/'post-marker-durable/result.json').read_text())
                    assert captured['success'] and 'RAW_PC ' in captured['stdout']
                    assert_known_read([json.loads(l.split(' ',1)[1]) for l in captured['stdout'].splitlines() if l.startswith('RAW_PC ')],log.read_text())
                    if startup:assert captured['post_detach_pc_modules']
                results.append(dict(case=label,started=started,deadline=deadline,finished=time.monotonic(),error=failure))
                # Supervisor continues after local client loss; keep the SAME deadline.
                supervision=case/'post-marker-request.supervision.json'
                while label=='supervisor-cancel' and not supervision.exists() and time.monotonic()<deadline:time.sleep(.005)
                if label=='supervisor-cancel':
                    sr=json.loads(supervision.read_text())
                    assert sr['cancelled'] and sr['group_reaped']
                # Independent remote lifetime + every task census before releasing target.
                code="import sys,json,pathlib;sys.path.insert(0,'/workspace/tools');import observe_display_backboardd_hid as h;p=int(sys.argv[1]);print(json.dumps(dict(lifetime=h.process_lifetime(p),tasks=[(t/'status').read_text() for t in (pathlib.Path('/proc')/str(p)/'task').iterdir()])))"
                check=json.loads(run('independent-live-detach',m.D+['python3','-c',code,str(target['pid'])]))
                assert all(next(l.split()[1] for l in s.splitlines() if l.startswith('TracerPid:'))=='0' for s in check['tasks'])
                assert check['lifetime']['birth']==target['birth']
                sr=json.loads(supervision.read_text())
                absent="import sys,pathlib; pairs=zip(sys.argv[1::2],sys.argv[2::2]);assert all(not (pathlib.Path('/proc')/p).exists() or (pathlib.Path('/proc')/p/'stat').read_text().rsplit(')',1)[1].split()[19]!=b for p,b in pairs)"
                identities=[sr['worker'],sr['supervisor']]
                if hold and pending:
                    identities.append(json.loads(pending[0]))
                run('independent-observer-reap',m.D+['python3','-c',absent,*[str(v) for r in identities for v in (r['pid'],r['birth'])]])
                complete=time.monotonic()
                results[-1].update(independent_complete=complete,total_seconds=complete-started,within_deadline=complete<=deadline,supervision=sr)
                assert complete<=deadline,'independent critical path crossed unchanged deadline'
                release.touch();proc.wait(timeout=10)
                m.save('fixture-exit',dict(exit_code=proc.returncode))
                assert proc.returncode==139
                assert ('HANDLERS 3 3' if hold else 'HANDLERS 2 2') in (case/'fixture.stdout').read_text()
            finally:
                cursor.close()
                if proc.poll() is None:
                    # Authenticated exact synthetic image/lifetime only. Never original cleanup.
                    if rows:
                        row=rows[0]
                        run('owned-synthetic-stop',m.D+['python3','-c',"import sys,os,signal;sys.path.insert(0,'/workspace/tools');import observe_display_backboardd_hid as h;p=int(sys.argv[1]);assert h.process_lifetime(p)['birth']==sys.argv[2];assert os.readlink('/proc/%d/exe'%p)==sys.argv[3];fd=os.pidfd_open(p);signal.pidfd_send_signal(fd,signal.SIGKILL)",str(row['pid']),row['birth'],str(fixture)])
                    proc.wait(timeout=10)
        m.E=evidence;m.owner.E=evidence;m.save('complete-path',results)
    return results

class RemoteSupervision(unittest.TestCase):
    def test_identity_failure_always_drains_owned_child(self):
        import subprocess,tempfile,json
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as d:
            request=Path(d)/'request.json'
            script="import sys,time;from pathlib import Path;sys.path.insert(0,'tools');import observe_display_backboardd_hid as h;h.process_lifetime=lambda p: (_ for _ in ()).throw(RuntimeError('deterministic identity race'));raise SystemExit(h.supervise_marker_request(Path(sys.argv[1]),time.monotonic()+1))"
            r=subprocess.run([sys.executable,'-c',script,str(request)],capture_output=True,text=True,timeout=3)
            self.assertEqual(r.returncode,1,r.stderr)
            row=json.loads(request.with_suffix('.supervision.json').read_text())
            self.assertIn('deterministic identity race',row['error'])
            self.assertTrue(row['group_reaped']);self.assertTrue(row['reaped'])

    def test_blocked_request_io_cancelled_and_reaped(self):
        import os,json,subprocess,tempfile,time
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as d:
            request=Path(d)/'blocked.json';os.mkfifo(request)
            deadline=time.monotonic()+1
            result=subprocess.run([sys.executable,str(m.ROOT/'tools/observe_display_backboardd_hid.py'),'--post-marker-request',str(request),'--absolute-deadline',str(deadline)],capture_output=True,text=True,timeout=3)
            self.assertEqual(result.returncode,124,result.stderr)
            receipt=json.loads(request.with_suffix('.supervision.json').read_text())
            self.assertTrue(receipt['cancelled']);self.assertFalse(receipt['overrun'])
            self.assertIn(receipt['worker']['pid'],[r['pid'] for r in receipt['reaped']])
            self.assertFalse(Path('/proc',str(receipt['worker']['pid'])).exists())

    def test_request_cannot_reset_absolute_deadline(self):
        import json,subprocess,tempfile,time
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as d:
            request=Path(d)/'request.json';request.write_text(json.dumps(dict(deadline=time.monotonic()+100)))
            result=subprocess.run([sys.executable,str(m.ROOT/'tools/observe_display_backboardd_hid.py'),'--post-marker-request',str(request),'--absolute-deadline',str(time.monotonic()+2)],capture_output=True,text=True,timeout=3)
            self.assertEqual(result.returncode,1);self.assertIn('request deadline mismatch',result.stderr)
            receipt=json.loads(request.with_suffix('.supervision.json').read_text())
            self.assertFalse(receipt['cancelled']);self.assertEqual(len(receipt['reaped']),1)

def qualify_remote_blocked_io(evidence):
    """Real remote cancellation proof after intentionally losing the local client."""
    import os,subprocess,json,time
    evidence.mkdir(parents=True,exist_ok=False)
    root=Path('/mnt/DATA/xsim-linux-cache/display-backboardd-hid-container-deadline-20261030-r24')
    request=root/'blocked-remote.json';os.mkfifo(request)
    deadline=time.monotonic()+2
    command=m.D+['python3','/workspace/tools/observe_display_backboardd_hid.py','--post-marker-request',str(request),'--absolute-deadline',str(deadline)]
    started=time.monotonic()
    with (evidence/'stdout').open('wb') as out,(evidence/'stderr').open('wb') as err:
        client=subprocess.Popen(command,stdout=out,stderr=err)
        while time.monotonic()<deadline-.5:
            if 'REMOTE_OWNERSHIP ' in (evidence/'stderr').read_text():break
            time.sleep(.005)
        assert 'REMOTE_OWNERSHIP ' in (evidence/'stderr').read_text()
        client.kill();client.wait(timeout=1)
        receipt=request.with_suffix('.supervision.json')
        while not receipt.exists() and time.monotonic()<deadline:time.sleep(.005)
        row=json.loads(receipt.read_text())
        assert row['cancelled'] and row['worker']['pid'] in [r['pid'] for r in row['reaped']]
        # Independent query through a new client; retained PID birth must be absent.
        code="import pathlib,sys; p=pathlib.Path('/proc')/sys.argv[1];assert not p.exists() or (p/'stat').read_text().rsplit(')',1)[1].split()[19]!=sys.argv[2]"
        checkcmd=m.D+['python3','-c',code,str(row['worker']['pid']),row['worker']['birth']]
        check=subprocess.run(checkcmd,capture_output=True,text=True,timeout=2)
        assert check.returncode==0
        (evidence/'result.json').write_text(json.dumps(dict(command=command,started=started,deadline=deadline,finished=time.monotonic(),supervision=row,independent_command=checkcmd,independent_exit=check.returncode,local_client_exit=client.returncode),indent=2))

SELECTED_FIXTURE = r'''
#define _GNU_SOURCE
#include <pthread.h>
#include <sys/socket.h>
#include <sys/uio.h>
#include <stddef.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <stdlib.h>
volatile int rt=0,tr=0;
char *release,*fault;
int pipefd[2],blocked=0,pending_mode=0;
void handler(int s){if(s==SIGTRAP)tr++;else rt++;}
void *worker(void *x){while(access(fault,F_OK)){if(blocked && !pending_mode && !access(release,F_OK)){write(pipefd[1],"x",1);blocked=0;}usleep(1000);} *(volatile int*)0=1;return 0;}
extern long invoke(long,long,long,long,long,long,long);
__asm__(".text\n.global invoke,selected_call,selected_entry,selected_return,selected_branch,selected_target,selected_fallthrough,selected_length_branch,selected_length_short,selected_length_ok,selected_consumer,selected_consumed,selected_equal,selected_unequal,selected_epilogue,selected_ret\n"
"invoke:\n push %rbp\n mov %rsp,%rbp\n sub $48,%rsp\n mov %rsi,-24(%rbp)\n"
"mov 16(%rbp),%eax\n mov %eax,(%rsp)\n"
"selected_call: call selected_stub\n"
"selected_return: mov %rax,-32(%rbp)\n cmpq $0,-32(%rbp)\nselected_branch: .byte 0x0f,0x8d\n .long selected_target-.-4\nselected_fallthrough: nop\n jmp selected_done\nselected_target: cmpq $8,-32(%rbp)\nselected_length_branch: .byte 0x0f,0x82\n .long selected_length_short-.-4\nselected_length_ok: mov -24(%rbp),%rax\n mov 16(%rax),%rax\n mov (%rax),%rax\n mov %rax,-40(%rbp)\n mov -40(%rbp),%rax\nselected_consumer: cmpl $0x052cca11,(%rax)\nselected_consumed: .byte 0x0f,0x85\n .long selected_unequal-.-4\nselected_equal: nop\n jmp selected_done\nselected_unequal: nop\n jmp selected_done\nselected_length_short: nop\nselected_done:\nselected_epilogue: mov -32(%rbp),%rax\n leave\nselected_ret: ret\n"
"selected_stub: mov 8(%rsp),%eax\n mov %rcx,%r10\n"
"selected_entry: syscall\n ret\n");

extern long rpc_invoke(long,long,long,long,long,long,long);
__asm__(".text\n.global rpc_invoke,rpc_start,rpc_id,rpc_length,rpc_output,rpc_result,rpc_epilogue,rpc_ret\n"
"rpc_invoke: push %rbp\n mov %rsp,%rbp\n sub $0x150,%rsp\n"
"lea -0x140(%rbp),%rax\n mov %rax,-0x30(%rbp)\n mov %rsi,-0x48(%rbp)\n"
"mov 16(%rbp),%eax\n mov %eax,(%rsp)\n call invoke\n"
"rpc_start: mov %rax,-0x118(%rbp)\n"
"mov -0x48(%rbp),%rax\n mov 16(%rax),%rax\n mov (%rax),%rax\n"
"mov (%rax),%rcx\n mov %rcx,-0x70(%rbp)\n mov 8(%rax),%ecx\n mov %ecx,-0x68(%rbp)\n"
"rpc_id: cmpl $0x21,-0x70(%rbp)\n"
"rpc_length: cmpq $12,-0x118(%rbp)\n"
"rpc_output: cmpq $0,-0x30(%rbp)\n"
"mov -0x68(%rbp),%ecx\n mov -0x30(%rbp),%rax\n mov %ecx,(%rax)\n"
"rpc_result: mov -0x6c(%rbp),%eax\n mov %eax,-0x24(%rbp)\n"
"rpc_epilogue: mov -0x24(%rbp),%eax\n add $0x150,%rsp\n pop %rbp\nrpc_ret: ret\n");
int main(int n,char **v){
 prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);setbuf(stdout,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 release=v[1];fault=v[2];if(n>4 && v[4][0]=='p'){pipe(pipefd);pending_mode=1;}if(n>4 && v[4][0]=='b'){pipe(pipefd);blocked=1;}pthread_t t;pthread_create(&t,0,worker,0);
 printf("READY %d\n",getpid());
 if(blocked){char b;printf("BLOCKING\n");long r=invoke(pipefd[0],(long)&b,1,44,55,66,0);printf("RELEASED %ld\n",r);while(1)pause();}
 if(n>4 && !pending_mode){long r=invoke(-1,22,33,44,55,66,3);printf("EARLY %ld\n",r);}
 while(access(release,F_OK))usleep(1000);
 pthread_t late;pthread_create(&late,0,worker,0);
 long r;
 if(atol(v[3])==52 || atol(v[3])==47 || atol(v[3])==48 || atol(v[3])==49 || atol(v[3])==50 || atol(v[3])==51){
  int sv[2];socketpair(AF_UNIX,SOCK_DGRAM,0,sv);char bytes[64]={0};struct iovec iov={bytes,sizeof(bytes)};struct msghdr msg={0};msg.msg_iov=&iov;msg.msg_iovlen=1;
  printf("ABI %zu %zu %zu %zu %zu\n",sizeof(msg),sizeof(iov),offsetof(struct msghdr,msg_iov),offsetof(struct msghdr,msg_iovlen),offsetof(struct msghdr,msg_flags));
  if(atol(v[3])==52){write(sv[0],"\x21\0\0\0\0\0\0\0\x03\x01\0\0",12);r=rpc_invoke(sv[1],(long)&msg,0,44,55,66,47);}else {write(sv[0],atol(v[3])==51?"\x11\xca\x2c\x05ijklmnop":"abcdefghijkl",atol(v[3])==47 || atol(v[3])==51?12:atol(v[3])==49?8:atol(v[3])==50?7:3);r=invoke(sv[1],(long)&msg,0,44,55,66,47);}
 }else if(pending_mode){char b;r=invoke(pipefd[0],(long)&b,1,44,55,66,0);}else r=invoke(-1,22,33,44,55,66,atol(v[3]));
 printf("RESULT %ld SIGNALS %d %d\n",r,rt,tr);
 while(1)pause();
}
'''

class AttachContinuation(unittest.TestCase):
    def test_cells_direct_call_and_refusals(self):
        import struct
        import observe_display_backboardd_hid as h
        memory=bytearray(4096);maps='1000-2000 rwxp 00000000 00:00 1 /fixture'
        stub=0x1100;continuation=0x1205
        memory[0x200:0x215]=b'\xe8'+struct.pack('<i',stub-continuation)+bytes(16)
        memory[0x800:0x808]=struct.pack('<Q',continuation)
        memory[0x900:0x910]=struct.pack('<QQ',0x1a00,0x1300)
        read=lambda a,n:memory[a-0x1000:a-0x1000+n]
        prove=lambda a:dict(address=a,sha256='fixture')
        regs=dict(rip=stub+9,rsp=0x1800,rbp=0x1900)
        selected=h.attach_continuation(regs,read,maps,prove,{'return':continuation},stub)
        self.assertEqual(selected['relation'],'selected');self.assertFalse(selected['observed_call'])
        self.assertEqual(h.attach_continuation(regs,read,maps,prove,{'return':0x1400},stub)['relation'],'unrelated')
        for altered in (dict(regs,rsp=0x3000),dict(regs,rip=stub),dict(regs,rsp=None)):
            self.assertEqual(h.attach_continuation(altered,read,maps,prove,{'return':continuation},stub)['relation'],'unavailable')
        memory[0x200]=0x90
        self.assertEqual(h.attach_continuation(regs,read,maps,prove,{'return':continuation},stub)['relation'],'unavailable')
        def refuse(a):raise ValueError('mapping changed')
        self.assertIn('mapping changed',h.attach_continuation(regs,read,maps,refuse,{'return':continuation},stub)['unavailable'])


class SelectedHardware(unittest.TestCase):
    def test_actual_host_module_site_constants_and_segments(self):
        import observe_display_backboardd_hid as h
        import hashlib,struct
        from xsim.macho import MachO
        self.assertEqual(h.HOST_RECEIVE_SITES,dict(call=0x105087,entry=0xea749,**{'return':0x10508c}))
        data=Path('/mnt/DATA/xsim-linux-cache/display-host-bridge-installable-v3/provider/dyld').read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(),h.HOST_DYLD_SHA)
        image=MachO(data)
        call=image.file_offset(h.HOST_RECEIVE_SITES['call'])
        self.assertEqual(data[call:call+5],bytes.fromhex('e8b656feff'))
        stub=h.HOST_RECEIVE_SITES['call']+5+struct.unpack_from('<i',data,call+1)[0]
        self.assertEqual(stub+7,h.HOST_RECEIVE_SITES['entry'])
        self.assertEqual(data[image.file_offset(stub):image.file_offset(stub)+10],bytes.fromhex('8b4424084989ca0f05c3'))
        self.assertEqual(data[image.file_offset(h.HOST_RECEIVE_SITES['return']):][:15],bytes.fromhex('488945e048837de0000f8d0d000000'))
        self.assertEqual(h.HOST_BRANCH_SITES,dict(branch=0x105095,target=0x1050a8,fallthrough=0x10509b))

    def test_state_join_refusals(self):
        import observe_display_backboardd_hid as h
        import struct
        sites=dict(call=100,entry=200,return_=105);sites['return']=sites.pop('return_')
        life=dict(birth='1');base={k:0 for k in h.SNAPSHOT_REGISTERS};base.update(rip=100,rsp=1000,rbp=1100)
        state=h.SelectedCall(life,sites)
        read=lambda a,n:struct.pack('<QQ',2000,3000) if n==16 else struct.pack('<Q',105)
        with self.assertRaisesRegex(ValueError,'unobserved'):state.hit('entry',dict(base,rip=200,rsp=992),[1],life,read)
        state.hit('call',base,[1],life,read)
        for change,thread,lifetime,reader,reason in [({'rip':201},[1],life,read,'site'),({},[2],life,read,'thread'),({},[1],{},read,'lifetime'),({'rax':None},[1],life,read,'unavailable'),({'rsp':991},[1],life,read,'frame'),({},[1],life,lambda a,n:read(a,n) if n==16 else bytes(8),'stack')]:
            with self.assertRaisesRegex(ValueError,reason):state.hit('entry',dict(dict(base,rip=200,rsp=992),**change),thread,lifetime,reader)
        with self.assertRaisesRegex(ValueError,'before entry'):state.hit('return',dict(base,rip=105),[1],life,read)
        state.hit('entry',dict(base,rip=200,rsp=992,rax=47),[1],life,read)
        result=state.hit('return',dict(base,rip=105,rax=-4),[1],life,read)
        self.assertEqual(result['registers']['rax'],-4)

    def test_fat_original_entry_mapping_offset(self):
        import struct
        import observe_display_backboardd_hid as h
        data=bytearray(256)
        struct.pack_into('<8I',data,0,0xfeedfacf,0x1000007,3,2,2,96,0,0)
        struct.pack_into('<II16s4Q4I',data,32,0x19,72,b'__TEXT',0x100000000,256,0,256,7,5,0,0)
        struct.pack_into('<IIQQ',data,104,0x80000028,24,200,0)
        fat=struct.pack('>7I',0xcafebabe,1,0x1000007,3,4096,256,12)+bytes(4096-28)+data
        r=h.resolve_original_entry(fat,0x100000000,4096)
        self.assertEqual((r['address'],r['whole_file_offset'],r['slide']),(0x1000000c8,4296,0))

    def test_real_selected_hardware_route(self):
        import tempfile,subprocess,hashlib,json,os,time,signal
        import observe_display_backboardd_hid as h
        root=Path('/mnt/DATA/xsim-linux-cache/display-backboardd-hid-container-deadline-20261030-r24')
        with tempfile.TemporaryDirectory(dir=root,prefix='selected-r28-') as d:
            p=Path(d);src=p/'fixture.c';exe=p/'fixture';src.write_text(SELECTED_FIXTURE)
            subprocess.run(['cc','-g','-O0','-no-pie','-pthread','-o',str(exe),str(src)],check=True,capture_output=True)
            exe.chmod(0o555);digest=hashlib.sha256(exe.read_bytes()).hexdigest()
            nm=subprocess.check_output(['nm','-n',str(exe)],text=True)
            sites={phase:int(next(l.split()[0] for l in nm.splitlines() if l.endswith(' selected_'+symbol)),16) for phase,symbol in [('call','call'),('entry','entry'),('return','return'),('branch','branch'),('target','target'),('fallthrough','fallthrough')]+[(k,k) for k in h.HOST_CONSUMER_SITES]}
            fixture=dict(path=str(exe),sha256=digest,sites=sites,slide=0)
            (p/'pins.json').write_text(json.dumps(dict(fixture=fixture,source_sha256=hashlib.sha256(src.read_bytes()).hexdigest())))
            try:
                for label,number in [('operation-pending',24),('operation-fault',24),('operation-watch',24),('entry-stop',24),('entry-watch',24),('entry-fault',39),('entry-timeout',39),('positive',24),('negative',3),('matched',47),('rpc',52),('equal',51),('short',48),('eight',49),('seven',50),('fault',39),('timeout',39),('completed-attach',39),('blocked-attach',39),('pending-coverage',39)]:
                    case=p/label;case.mkdir();release=case/'release';fault=case/'fault-trigger'
                    floor=subprocess.run([sys.executable,str(m.ROOT/'tools/disk_floor.py')],capture_output=True,text=True)
                    (case/'disk.json').write_text(json.dumps(dict(exit_code=floor.returncode,stdout=floor.stdout,stderr=floor.stderr)))
                    self.assertEqual(floor.returncode,0)
                    before=time.monotonic();birth_floor=int(float(Path('/proc/uptime').read_text().split()[0])*os.sysconf('SC_CLK_TCK'));time.sleep(.02)
                    with (case/'fixture.stdout').open('w') as out:
                        proc=subprocess.Popen([str(exe),str(release),str(fault),str(number)]+(['pending'] if label in ('operation-pending','operation-fault') else ['early'] if label=='completed-attach' else ['blocked'] if label in ('blocked-attach','pending-coverage') else []),stdout=out)
                        try:
                            until=time.monotonic()+5
                            while 'READY' not in (case/'fixture.stdout').read_text() and time.monotonic()<until:time.sleep(.005)
                            if label in ('blocked-attach','pending-coverage','completed-attach'):
                                marker='BLOCKING' if label in ('blocked-attach','pending-coverage') else 'EARLY'
                                while marker not in (case/'fixture.stdout').read_text() and time.monotonic()<until:time.sleep(.005)
                                self.assertIn(marker,(case/'fixture.stdout').read_text())
                                time.sleep(.02)
                            life=h.process_lifetime(proc.pid)
                            context=startup_fixture_context(case,label,birth_floor,life['namespace']);context['baseline']['monotonic']=before
                            if label=='positive':
                                import copy
                                for badlabel in ('caller','module','slide'):
                                    bad=copy.deepcopy(fixture)
                                    if badlabel=='caller':bad['sites']['call']+=1
                                    if badlabel=='module':bad['sha256']='0'*64
                                    if badlabel=='slide':bad['slide']=1
                                    with self.assertRaisesRegex(RuntimeError,'snapshot incomplete'):
                                        h.post_marker_snapshot(None,label,life,str(exe),digest,deadline=time.monotonic()+5,
                                            evidence=case/('bad-'+badlabel),startup_context=context,selected=True,selected_fixture=bad)
                                    self.assertNotIn('SELECTED_ARMED ',(case/('bad-'+badlabel)/'raw.stdout').read_text())
                            action=[]
                            def on_stream(e,debugger):
                                raw=(e/'raw.stdout').read_text()
                                if label=='operation-fault' and 'INITIALIZATION_DISPLAY_CONTINUATION ' in raw:fault.touch()
                                if 'SELECTED_ARMED ' in raw and not action:
                                    os.kill(proc.pid,signal.SIGRTMIN+1);os.kill(proc.pid,signal.SIGTRAP)
                                    if label=='entry-stop':pass  # exercise the production absolute-deadline stop
                                    elif label in ('fault','entry-fault'):fault.touch()
                                    elif label not in ('timeout','entry-timeout','completed-attach'):release.touch()
                                    action.append(True)
                            started=time.monotonic()
                            try:
                                result=h.post_marker_snapshot(None,label,life,str(exe),digest,deadline=started+5,
                                    evidence=case/'capture',startup_context=context,selected=True,selected_fixture=dict(fixture,entry_only=True,deadline_stop=label=='entry-stop') if label.startswith('entry-') else dict(fixture,entry_only=True,operation=True,deadline_stop=label=='operation-pending',operation_sites=dict(entry=int(next(l.split()[0] for l in nm.splitlines() if l.endswith(' selected_stub')),16),marker=sites['entry'])) if label.startswith('operation-') else dict(fixture,coverage_only=True) if label=='pending-coverage' else dict(fixture,rpc={k:int(next(l.split()[0] for l in nm.splitlines() if l.endswith(' '+k)),16) for k in h.HOST_RPC_SITES},rpc_start=int(next(l.split()[0] for l in nm.splitlines() if l.endswith(' rpc_start')),16)) if label=='rpc' else fixture,on_stream=on_stream)
                            except RuntimeError as ex:
                                if label not in ('operation-fault','entry-fault','entry-timeout','fault','timeout','completed-attach','blocked-attach'):raise
                                result=json.loads((case/'capture/result.json').read_text())
                            self.assertTrue(action,result)
                            raw=(case/'capture/raw.stdout').read_text()
                            if label in ('operation-pending','operation-fault'):
                                self.assertIn('INITIALIZATION_PENDING ',raw);self.assertNotIn('INITIALIZATION_RETURN ',raw)
                                self.assertEqual(result['success'],label=='operation-pending')
                                continue
                            if label=='operation-watch':
                                self.assertTrue(result['success']);self.assertIn('INITIALIZATION_RETURN ',raw);self.assertIn('INITIALIZATION_DISPLAY_CONTINUATION ',raw)
                                continue
                            if label.startswith('entry-'):
                                self.assertEqual('ORIGINAL_ENTRY_HIT ' in raw,label=='entry-watch')
                                if label=='entry-watch':self.assertTrue(result['success']);self.assertIn('SIGNALS 1 1',(case/'fixture.stdout').read_text())
                                if label=='entry-fault':self.assertIn('ORIGINAL_LOADER_STOP ',raw);self.assertFalse(result['success'])
                                if label=='entry-timeout':self.assertTrue(result['timed_out'])
                                if label=='entry-stop':
                                    self.assertTrue(result['success']);self.assertIn('ORIGINAL_LOADER_STOP ',raw)
                                    stop=result['bounded_entry_stop']
                                    self.assertEqual(stop['scheduled'],result['deadline']-2*result['reserve'])
                                    self.assertGreaterEqual(stop['monotonic'],stop['scheduled'])
                                    self.assertLess(stop['armed'],stop['scheduled'])
                                continue
                            attach=json.loads(next(l.split(' ',1)[1] for l in raw.splitlines() if l.startswith('SELECTED_ATTACH_CONTINUATION ')))
                            self.assertEqual(attach['lifetime'],life)
                            self.assertEqual(attach['thread'][0],proc.pid)
                            self.assertFalse(attach['observed_call']);self.assertFalse(attach['entry_observed'])
                            self.assertEqual(len(bytes.fromhex(attach['cells']['rsp']['raw_hex'])),8)
                            self.assertEqual(len(bytes.fromhex(attach['cells']['rbp']['raw_hex'])),16)
                            if label=='blocked-attach':
                                self.assertEqual(attach['relation'],'selected',attach)
                                self.assertEqual(attach['continuation'],sites['return'])
                            if label=='completed-attach':self.assertNotEqual(attach['relation'],'selected')
                            if label in ('positive','negative','matched','equal','short','eight','seven'):
                                events={k:json.loads(next(l.split(' ',1)[1] for l in raw.splitlines() if l.startswith('SELECTED_'+k.upper()+' '))) for k in ('call','entry','return')}
                                r=events['entry']['registers']
                                if label in ('matched','equal','short','eight','seven'):
                                    reply=events['return']['reply'];self.assertEqual(reply['status'],'short')
                                    self.assertEqual(reply['chunks'][0]['raw_hex'],(bytes.fromhex('11ca2c05')+b'ijklmnop' if label=='equal' else b'abcdefghijkl')[:{'equal':12,'matched':12,'short':3,'eight':8,'seven':7}[label]].hex())
                                    self.assertIn('ABI 56 16 16 24 48',(case/'fixture.stdout').read_text())
                                    self.assertEqual(r['rax'],47)
                                else:self.assertEqual([r[k] for k in ('rax','rdi','rsi','rdx','r10','r8','r9')],[number,-1,22,33,44,55,66])
                                self.assertEqual(events['return']['registers']['rax'],0 if label=='positive' else -9 if label=='negative' else {'equal':12,'matched':12,'short':3,'eight':8,'seven':7}[label])
                                self.assertIn('SELECTED_BRANCH ',raw)
                                if label in ('matched','equal','short','eight','seven'):
                                    self.assertIn('SELECTED_LENGTH_BRANCH ',raw)
                                    self.assertIn('SELECTED_LENGTH_'+('OK' if label in ('matched','equal','eight') else 'SHORT')+' ',raw)
                                if label in ('matched','equal','eight'):
                                    operand=json.loads(next(l.split(' ',1)[1] for l in raw.splitlines() if l.startswith('SELECTED_CONSUMER ')))['operand']
                                    self.assertEqual(operand['raw_hex'],('11ca2c05' if label=='equal' else b'abcd'.hex()));self.assertEqual(operand['status'],'matched')
                                    self.assertIn('SELECTED_CONSUMED ',raw)
                                    self.assertIn('SELECTED_'+('EQUAL' if label=='equal' else 'UNEQUAL')+' ',raw)
                                self.assertIn('SELECTED_'+('FALLTHROUGH' if label=='negative' else 'TARGET')+' ',raw)
                                self.assertEqual(len(bytes.fromhex(events['entry']['entry_sp_hex'])),8)
                                self.assertEqual(events['entry']['decoded_return'],sites['return'])
                                self.assertIn('SELECTED_SAVED_CALLER ',raw)
                                self.assertIn('SELECTED_RET ',raw)
                                self.assertIn('SIGNALS 1 1',(case/'fixture.stdout').read_text())
                            elif label=='rpc':
                                rpc_events=[json.loads(l.split(' ',1)[1]) for l in raw.splitlines() if l.startswith('SELECTED_RPC_') and not l.startswith('SELECTED_RPC_ARMED ')]
                                self.assertEqual([x['phase'] for x in rpc_events],[*h.HOST_RPC_SITES,'rpc_caller'])
                                self.assertEqual(rpc_events[-1]['registers']['rax'],0)
                                self.assertEqual(rpc_events[-1]['output_hex'],'03010000')
                                self.assertIn('SIGNALS 1 1',(case/'fixture.stdout').read_text())
                            elif label=='pending-coverage':
                                self.assertIn('ATTACH_CONTINUATION_HIT ',raw)
                                self.assertNotIn('SELECTED_CALL ',raw)
                                self.assertIn('\"attach_coverage\": true',raw)
                            elif label=='fault':
                                proc.wait(timeout=5);self.assertEqual(proc.returncode,-signal.SIGSEGV);self.assertIn('"signo": 11',raw)
                            else:
                                self.assertNotIn('SELECTED_ENTRY ',raw);self.assertTrue(result['timed_out'])
                            if label!='fault':
                                self.assertEqual(h.process_lifetime(proc.pid),life)
                                statuses=[(t/'status').read_text() for t in Path('/proc',str(proc.pid),'task').iterdir()]
                                self.assertTrue(statuses);self.assertTrue(all(next(l.split()[1] for l in st.splitlines() if l.startswith('TracerPid:'))=='0' for st in statuses))
                        finally:
                            if proc.poll() is None:proc.kill();proc.wait()
                            (case/'fixture-exit.json').write_text(json.dumps(dict(exit_code=proc.returncode)))
            finally:
                if os.environ.get('HID_QUALIFICATION_EVIDENCE'):
                    import shutil
                    shutil.copytree(p,Path(os.environ['HID_QUALIFICATION_EVIDENCE'])/p.name)

def qualify_selected_container(evidence):
    """Actual supervised production route on the owned container, no Apple launch."""
    import subprocess,time,json,os,hashlib,threading,signal
    import observe_display_backboardd_hid as h
    evidence=Path(evidence);evidence.mkdir(parents=True,exist_ok=False)
    root=Path('/mnt/DATA/xsim-linux-cache/display-backboardd-hid-container-deadline-20261030-r24')/evidence.name
    root.mkdir(exist_ok=False);src=root/'fixture.c';exe=root/'fixture';src.write_text(SELECTED_FIXTURE)
    m.E=evidence;m.owner.E=evidence
    def run(name,cmd,check=True):
        t=time.monotonic();r=subprocess.run(cmd,capture_output=True,text=True,timeout=20)
        m.save(name,dict(command=cmd,exit_code=r.returncode,stdout=r.stdout,stderr=r.stderr,elapsed_seconds=time.monotonic()-t))
        if check and r.returncode:raise RuntimeError(name+': '+r.stderr)
        return r
    run('compile',['cc','-static','-no-pie','-g','-O0','-pthread','-o',str(exe),str(src)])
    exe.chmod(0o555);digest=hashlib.sha256(exe.read_bytes()).hexdigest()
    nm=run('nm',['nm','-n',str(exe)]).stdout
    sites={phase:int(next(l.split()[0] for l in nm.splitlines() if l.endswith(' selected_'+phase)),16) for phase in ('call','entry','return','branch','target','fallthrough',*h.HOST_CONSUMER_SITES)}
    fixture=dict(entry_only=True,operation=True,operation_sites=dict(entry=int(next(l.split()[0] for l in nm.splitlines() if l.endswith(' selected_stub')),16),marker=sites['entry']),path=str(exe),sha256=digest,sites=sites,slide=0,rpc={k:int(next(l.split()[0] for l in nm.splitlines() if l.endswith(' '+k)),16) for k in h.HOST_RPC_SITES},rpc_start=int(next(l.split()[0] for l in nm.splitlines() if l.endswith(' rpc_start')),16))
    m.save('fixture-pins',dict(fixture=fixture,source_sha256=hashlib.sha256(src.read_bytes()).hexdigest()))
    for label in ('success','signals','fault','timeout','client-loss'):
        case=evidence/label;case.mkdir();m.E=case;m.owner.E=case
        release=root/(label+'-release');fault=root/(label+'-fault');log=root/(label+'-log');log.touch()
        run('disk-floor',[sys.executable,str(m.ROOT/'tools/disk_floor.py')])
        before=time.monotonic();baseline=json.loads(run('baseline',m.D+['python3','-c',"import os,json;print(json.dumps(dict(namespace=os.readlink('/proc/self/ns/pid'),birth_floor=int(float(open('/proc/uptime').read().split()[0])*os.sysconf('SC_CLK_TCK')))))"]).stdout)
        time.sleep(.02)
        out=(case/'fixture.stdout').open('w');proc=subprocess.Popen(m.D+[str(exe),str(release),str(fault),'52'],stdout=out)
        target=None;thread=None;stop=threading.Event();actions=[]
        try:
            limit=time.monotonic()+10
            while 'READY' not in (case/'fixture.stdout').read_text() and time.monotonic()<limit:time.sleep(.005)
            pid=int((case/'fixture.stdout').read_text().split()[1])
            code="import sys,json;sys.path.insert(0,'/workspace/tools');import observe_display_backboardd_hid as h;print(json.dumps(h.process_lifetime(int(sys.argv[1]))))"
            target=json.loads(run('target',m.D+['python3','-c',code,str(pid)]).stdout)
            context=startup_fixture_context(case,label,baseline['birth_floor'],baseline['namespace']);context['baseline'].update(monotonic=before,owner_host=target)
            context['registration_gate']='/workspace/'+str(Path(context['registration_gate']).relative_to(m.ROOT))
            deadline=time.monotonic()+6
            request=dict(mode='selected-hardware',attempt=label,lifetime=target,startup_context=context,
                synthetic_image=dict(path=str(exe),sha256=digest,size=exe.stat().st_size),selected_fixture=fixture,
                deadline=deadline,clock=h.clock_identity(),evidence='/workspace/'+str((case/'capture').relative_to(m.ROOT)),reserve=1.)
            req=case/'request.json';req.write_text(json.dumps(request))
            def act():
                try:
                    while not stop.is_set() and time.monotonic()<deadline:
                        raw=case/'capture/raw.stdout'
                        if raw.exists() and 'SELECTED_ARMED ' in raw.read_text():
                            if label in ('signals','fault'):
                                run('ordinary-signals',m.D+['python3','-c',"import os,sys,signal;sys.path.insert(0,'/workspace/tools');import observe_display_backboardd_hid as h;p=int(sys.argv[1]);assert h.process_lifetime(p)['birth']==sys.argv[2];os.kill(p,signal.SIGRTMIN+1);os.kill(p,signal.SIGTRAP)",str(target['pid']),target['birth']])
                                if label=='fault':fault.touch()
                                else:release.touch()
                            elif label=='success':release.touch()
                            elif label=='client-loss':
                                ownership=json.loads(next(l.split(' ',1)[1] for l in (case/'client.stderr').read_text().splitlines() if l.startswith('REMOTE_OWNERSHIP ')))
                                run('stop-worker',m.D+['python3','-c',"import os,signal,sys;sys.path.insert(0,'/workspace/tools');import observe_display_backboardd_hid as h;p=int(sys.argv[1]);assert h.process_lifetime(p)['birth']==sys.argv[2];os.kill(p,signal.SIGSTOP)",str(ownership['worker']['pid']),ownership['worker']['birth']])
                                client.kill()
                                run('resume-owned-worker-after-client-loss',m.D+['python3','-c',"import os,signal,sys;sys.path.insert(0,'/workspace/tools');import observe_display_backboardd_hid as h;p=int(sys.argv[1]);assert h.process_lifetime(p)['birth']==sys.argv[2];signal.pidfd_send_signal(os.pidfd_open(p),signal.SIGCONT)",str(ownership['worker']['pid']),ownership['worker']['birth']])
                            actions.append(True);return
                        stop.wait(.005)
                except Exception as ex:actions.append(str(ex))
            cmd=m.D+['python3','/workspace/tools/observe_display_backboardd_hid.py','--post-marker-request','/workspace/'+str(req.relative_to(m.ROOT)),'--absolute-deadline',str(deadline)]
            t=time.monotonic()
            with (case/'client.stdout').open('w') as cout,(case/'client.stderr').open('w') as cerr:
                client=subprocess.Popen(cmd,stdout=cout,stderr=cerr);thread=threading.Thread(target=act);thread.start();client.wait(timeout=8)
            thread.join(timeout=2);assert actions and actions==[True],actions
            m.save('client',dict(command=cmd,exit_code=client.returncode,elapsed_seconds=time.monotonic()-t))
            supervision=req.with_suffix('.supervision.json')
            while not supervision.exists() and time.monotonic()<deadline:time.sleep(.005)
            sr=json.loads(supervision.read_text());assert sr['group_reaped']
            raw=(case/'capture/raw.stdout').read_text();assert 'SELECTED_ARMED ' in raw
            if label in ('success','signals'):
                assert 'ORIGINAL_ENTRY_HIT ' in raw and 'INITIALIZATION_RETURN ' in raw and 'INITIALIZATION_DISPLAY_CONTINUATION ' in raw and client.returncode==0
                if label=='signals':
                    assert 'SIGNALS 1 1' in (case/'fixture.stdout').read_text()
                    assert '"signo": 5' in raw
            elif label=='fault':
                assert '"signo": 11' in raw and client.returncode!=0
                proc.wait(timeout=2)
                assert proc.returncode==139
            else:assert 'SELECTED_ENTRY ' not in raw and client.returncode!=0
            check="import sys,json,pathlib;sys.path.insert(0,'/workspace/tools');import observe_display_backboardd_hid as h;p=int(sys.argv[1]);r=h.process_lifetime(p);assert r['birth']==sys.argv[2];s=[(t/'status').read_text() for t in pathlib.Path('/proc',str(p),'task').iterdir()];assert s and all(next(l.split()[1] for l in x.splitlines() if l.startswith('TracerPid:'))=='0' for x in s);print(json.dumps(dict(lifetime=r,tasks=s)))"
            if label!='fault':run('independent-detach',m.D+['python3','-c',check,str(pid),target['birth']])
            absence="import sys,pathlib;assert all(not pathlib.Path('/proc',p).exists() or pathlib.Path('/proc',p,'stat').read_text().rsplit(')',1)[1].split()[19]!=b for p,b in zip(sys.argv[1::2],sys.argv[2::2]))"
            run('independent-reap',m.D+['python3','-c',absence,*[str(v) for r in [sr['worker'],sr['supervisor']] for v in (r['pid'],r['birth'])]])
            m.save('complete',dict(deadline=deadline,completed=time.monotonic(),actions=actions))
            assert time.monotonic()<deadline
        finally:
            stop.set()
            if thread:thread.join(timeout=2)
            if target and proc.poll() is None:
                run('fixture-owned-stop',m.D+['python3','-c',"import os,sys,signal;sys.path.insert(0,'/workspace/tools');import observe_display_backboardd_hid as h;p=int(sys.argv[1]);assert h.process_lifetime(p)['birth']==sys.argv[2];signal.pidfd_send_signal(os.pidfd_open(p),signal.SIGKILL)",str(target['pid']),target['birth']],False)
            proc.wait(timeout=10);out.close();m.save('fixture-exit',dict(exit_code=proc.returncode))
    m.E=evidence;m.owner.E=evidence


class SelectedReplyBounds(unittest.TestCase):
    def test_matched_short_negative_missing_changed_and_unreadable(self):
        import observe_display_backboardd_hid as h
        import struct
        maps='1000-2000 rw-p 0 00:00 0'
        memory={0x1000:struct.pack('<QI4xQQQQi4x',0,0,0x1100,1,0,0,0),0x1100:struct.pack('<QQ',0x1200,64),0x1200:b'abcdefghijkl'}
        read=lambda a,n:memory[a][:n]
        entry=h.selected_header(dict(rsi=0x1000),read,maps)
        self.assertEqual(entry['raw_hex'],memory[0x1000].hex())
        self.assertEqual(h.selected_reply(entry,entry,12,read,maps)['chunks'][0]['raw_hex'],memory[0x1200].hex())
        self.assertEqual(h.selected_reply(entry,entry,3,read,maps)['retained'],3)
        self.assertEqual(h.selected_reply(entry,entry,-9,read,maps)['status'],'raw-negative')
        self.assertEqual(h.selected_reply(None,entry,12,read,maps)['status'],'metadata-unavailable')
        self.assertEqual(h.selected_reply(entry,dict(entry,count=2),12,read,maps)['status'],'changed-pointers-counts-or-capacities')
        self.assertEqual(h.selected_reply(entry,entry,65,read,maps)['status'],'returned-exceeds-capacity')
        self.assertEqual(h.selected_reply(entry,entry,12,lambda a,n:b'',maps)['status'],'unavailable')


class SelectedConsumerBounds(unittest.TestCase):
    def test_operand_join_and_refusals(self):
        import observe_display_backboardd_hid as h
        import struct,copy
        entry=dict(address=0x1000,iov=0x2000,count=1,iovecs=[dict(base=0x3000,capacity=48)])
        msg=struct.pack('<QI4xQQQQi4x',0,0,0x2000,1,0,0,0)
        memory={0x4000-24:struct.pack('<Q',0x1000),0x1000:msg,0x2000:struct.pack('<QQ',0x3000,48),0x3000:b'abcd'}
        reads=[]
        def read(a,n):reads.append((a,n));return memory[a][:n]
        maps='1000-5000 rw-p 00000000 00:00 0 synthetic'
        regs=dict(rbp=0x4000,rax=0x3000)
        self.assertEqual(h.selected_operand(regs,entry,entry,12,read,maps)['raw_hex'],'61626364')
        for count in (-1,0,3,None):
            reads.clear();self.assertEqual(h.selected_operand(regs,entry,entry,count,read,maps)['status'],'boundary');self.assertNotIn((0x3000,4),reads)
        for field,value in [('address',0x1008),('count',2),('iov',0x2010),('iovecs',[dict(base=0x3000,capacity=3)])]:
            post=copy.deepcopy(entry);post[field]=value;reads.clear()
            self.assertEqual(h.selected_operand(regs,entry,post,12,read,maps)['status'],'boundary');self.assertNotIn((0x3000,4),reads)
        self.assertEqual(h.selected_operand(dict(regs,rax=0x3010),entry,entry,12,read,maps)['status'],'boundary')
        self.assertEqual(h.selected_operand(regs,None,entry,12,read,maps)['status'],'boundary')


class EnclosingReturnGuards(unittest.TestCase):
    def test_saved_frame_order_lifetime_and_restoration(self):
        import struct
        import observe_display_backboardd_hid as h
        sites={k:100+i*10 for i,k in enumerate(('call','entry','return','branch','target','length_branch','length_ok','consumer','consumed','unequal','equal','epilogue','ret'))}
        life={'birth':'1','namespace':'private'}
        base={k:0 for k in h.SNAPSHOT_REGISTERS};base.update(rbp=1000,rsp=900)
        frame=struct.pack('<QQ',2000,3000)
        def read(a,n):return frame if n==16 else struct.pack('<Q',sites['return'])
        state=h.SelectedCall(life,sites)
        def hit(phase,**changes):
            r=dict(base,rip=sites[phase]);r.update(changes)
            return state.hit(phase,r,[1],life,read)
        hit('call')
        for phase in ('ret','saved_caller','epilogue'):
            with self.assertRaises(ValueError):hit(phase)
        hit('entry',rsp=892);hit('return');hit('branch');hit('target');hit('length_branch');hit('length_ok');hit('consumer');hit('consumed');hit('unequal');hit('epilogue')
        with self.assertRaisesRegex(ValueError,'frame'):hit('ret')
        hit('ret',rbp=2000,rsp=1008,rax=12)
        for changes,reason in [({'rsp':1008},'frame'),({'rbp':1000},'frame'),({'rax':11},'RAX'),({'rip':3001},'site')]:
            values=dict(rbp=2000,rsp=1016,rax=12);values.update(changes)
            with self.assertRaisesRegex(ValueError,reason):hit('saved_caller',**values)
        with self.assertRaisesRegex(ValueError,'lifetime'):
            state.hit('saved_caller',dict(base,rip=3000,rsp=1016,rbp=2000),[1],{},read)
        with self.assertRaisesRegex(ValueError,'saved frame changed'):
            state.hit('saved_caller',dict(base,rip=3000,rsp=1016,rbp=2000),[1],life,lambda a,n:bytes(n))
        hit('saved_caller',rbp=2000,rsp=1016,rax=12)
        with self.assertRaisesRegex(ValueError,'order'):hit('call')

OPENAT_FIXTURE = r'''
#define _GNU_SOURCE
#include <sys/prctl.h>
#include <pthread.h>
#include <unistd.h>
#include <stdio.h>
#include <signal.h>
int pipes[2];char *release;
void *writer(void *unused){while(access(release,F_OK))usleep(1000);write(pipes[1],"x",1);return 0;}
extern long wrapper(int);
__asm__(".text\n.global wrapper,o_continuation,o_stored,o_branch,o_negative,o_positive,o_epilogue,o_ret,o_caller,o_wrapper_ret,o_stub\n"
"wrapper: push %rbp\n mov %rsp,%rbp\n sub $16,%rsp\n call callee\n"
"o_caller: add $16,%rsp\n pop %rbp\no_wrapper_ret: ret\n"
"callee: push %rbp\n mov %rsp,%rbp\n sub $0x1050,%rsp\n lea -0x1010(%rbp),%rsi\n movq $120,(%rsi)\n mov $1,%edx\n movl $0,(%rsp)\n call o_stub\n"
"o_continuation: mov %eax,-0x1034(%rbp)\n"
"o_stored: cmpl $0,-0x1034(%rbp)\n"
"o_branch: .byte 0x0f,0x8d\n .long o_positive-.-4\n"
"o_negative: mov -0x1034(%rbp),%edi\n .space 11,0x90\n"
"o_positive: movslq -0x1034(%rbp),%rax\n mov %rax,-0x1048(%rbp)\n"
"o_epilogue: mov -0x1048(%rbp),%rax\n add $0x1050,%rsp\n pop %rbp\no_ret: ret\n"
"o_stub: mov 8(%rsp),%eax\n mov %rcx,%r10\n syscall\n ret\n");
int main(int n,char **v){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);setbuf(stdout,0);pipe(pipes);release=v[1];pthread_t t;pthread_create(&t,0,writer,0);printf("READY\n");long r=wrapper(pipes[0]);printf("RESULT %ld\n",r);while(1)pause();}
'''

class OpenatCoverage(unittest.TestCase):
    def test_bounded_path_and_descriptor(self):
        import observe_display_backboardd_hid as h
        import os
        maps='1000-2000 rw-p 0 00:00 0'
        data=b'x\0'+bytes(254)
        read=lambda a,n:data[a-0x1000:a-0x1000+n]
        self.assertEqual(h.stable_pathname(0x1000,read,maps)['status'],'nul-terminated')
        self.assertEqual(h.stable_pathname(0x1000,lambda a,n:b'x'*n,maps)['status'],'truncated')
        self.assertEqual(h.stable_pathname(0x3000,read,maps)['status'],'unavailable')
        calls=[]
        def changed(a,n):
            calls.append(1);return b'\0' if len(calls)==1 else b'x'
        self.assertEqual(h.stable_pathname(0x1000,changed,maps)['status'],'unavailable')
        life=h.process_lifetime(os.getpid())
        self.assertEqual(h.descriptor_object(os.getpid(),-9,life)['status'],'raw-negative')
        self.assertEqual(h.descriptor_object(os.getpid(),9999999,life)['status'],'unavailable')
        self.assertEqual(h.descriptor_object(os.getpid(),1,{})['status'],'unavailable')
        self.assertEqual(h.descriptor_object(os.getpid(),1,life)['status'],'stable')

    def test_real_continuation_to_outer(self):
        import tempfile,subprocess,hashlib,json,time,os
        import observe_display_backboardd_hid as h
        root=Path('/mnt/DATA/xsim-linux-cache/display-backboardd-hid-container-deadline-20261030-r24')
        with tempfile.TemporaryDirectory(dir=root,prefix='openat-r34-') as d:
            p=Path(d);src=p/'fixture.c';src.write_text(OPENAT_FIXTURE);exe=p/'fixture'
            try:
                build=subprocess.run(['cc','-g','-O0','-no-pie','-pthread','-o',str(exe),str(src)],capture_output=True,text=True)
                (p/'build.json').write_text(json.dumps(dict(command=build.args,exit_code=build.returncode,stdout=build.stdout,stderr=build.stderr)))
                self.assertEqual(build.returncode,0,build.stderr)
                nm=subprocess.check_output(['nm','-n',str(exe)],text=True)
                addr=lambda k:int(next(l.split()[0] for l in nm.splitlines() if l.endswith(' o_'+k)),16)
                fixture=dict(openat=True,path=str(exe),sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),stub=addr('stub'),sites={k:addr(k) for k in h.HOST_OPENAT_SITES})
                (p/'pins.json').write_text(json.dumps(fixture))
                floor=subprocess.run([sys.executable,str(m.ROOT/'tools/disk_floor.py')],capture_output=True,text=True)
                (p/'disk.json').write_text(json.dumps(dict(exit_code=floor.returncode,stdout=floor.stdout,stderr=floor.stderr)));self.assertEqual(floor.returncode,0)
                before=time.monotonic();birth_floor=int(float(Path('/proc/uptime').read_text().split()[0])*os.sysconf('SC_CLK_TCK'));time.sleep(.02)
                with (p/'target.stdout').open('w') as out:
                    proc=subprocess.Popen([str(exe),str(p/'release')],stdout=out)
                    try:
                        until=time.monotonic()+3
                        while 'READY' not in (p/'target.stdout').read_text() and time.monotonic()<until:time.sleep(.005)
                        time.sleep(.03);life=h.process_lifetime(proc.pid)
                        context=startup_fixture_context(p,'openat',birth_floor,life['namespace']);context['baseline']['monotonic']=before
                        import copy
                        for badlabel in ('module','caller','frame'):
                            bad=copy.deepcopy(fixture)
                            if badlabel=='module':bad['sha256']='0'*64
                            elif badlabel=='caller':bad['sites']['caller']+=1
                            else:bad['sites']['continuation']+=1
                            with self.assertRaisesRegex(RuntimeError,'snapshot incomplete'):
                                h.post_marker_snapshot(None,'openat',life,str(exe),fixture['sha256'],deadline=time.monotonic()+5,evidence=p/('bad-'+badlabel),startup_context=context,selected=True,selected_fixture=bad)
                            self.assertNotIn('OPENAT_ARMED ',(p/('bad-'+badlabel)/'raw.stdout').read_text())
                        action=[]
                        def on_stream(e,g):
                            if 'OPENAT_ARMED ' in (e/'raw.stdout').read_text() and not action:(p/'release').touch();action.append(True)
                        result=h.post_marker_snapshot(None,'openat',life,str(exe),fixture['sha256'],deadline=time.monotonic()+6,evidence=p/'capture',startup_context=context,selected=True,selected_fixture=fixture,on_stream=on_stream)
                        self.assertTrue(result['success'])
                        raw=(p/'capture/raw.stdout').read_text();self.assertIn('"openat_outer_caller": true',raw)
                        phases=[json.loads(l.split(' ',1)[1])['phase'] for l in raw.splitlines() if l.startswith('OPENAT_HIT ')]
                        self.assertEqual(phases,['continuation','stored','branch','positive','epilogue','ret','caller','wrapper_ret','outer'])
                        self.assertEqual(h.process_lifetime(proc.pid),life)
                        tasks=[(t/'status').read_text() for t in Path('/proc',str(proc.pid),'task').iterdir()]
                        self.assertTrue(tasks);self.assertTrue(all('TracerPid:\t0' in t for t in tasks))
                        (p/'independent-detach.json').write_text(json.dumps(dict(lifetime=life,tasks=tasks)))
                    finally:
                        if proc.poll() is None:proc.kill()
                        proc.wait();(p/'exit.json').write_text(json.dumps(dict(exit_code=proc.returncode)))
            finally:
                if os.environ.get('HID_QUALIFICATION_EVIDENCE'):
                    import shutil
                    shutil.copytree(p,Path(os.environ['HID_QUALIFICATION_EVIDENCE'])/p.name)

class ContinuedServiceStartup(unittest.TestCase):
    def test_resume_then_fresh_marker_or_existing_bound(self):
        import tempfile,json
        from unittest.mock import patch
        import observe_display_backboardd_hid as h
        expected=dict(pid=12,birth='34',nspid=['12','7'])
        for fresh in (True,False):
            with self.subTest(fresh=fresh),tempfile.TemporaryDirectory() as d:
                log=Path(d)/'log';log.write_text('backboardd[7] startup complete old\n')
                cursor=h.MarkerCursor(log,'attempt1');clock=[0.];actions=[]
                def sleep(t):
                    self.assertEqual(actions,['resume'])
                    clock[0]+=t
                    if fresh:
                        with log.open('a') as out:out.write('backboardd[7:1] startup complete fresh\n')
                task=__import__('unittest.mock',fromlist=['Mock']).Mock()
                task.__truediv__=lambda _,name:task
                task.read_text.return_value='TracerPid: 0\n'
                with patch.object(h,'process_lifetime',return_value=expected),patch.object(h,'descriptor_routes',return_value=[dict(fd=2,matches_log=True)]),patch.object(h.Path,'iterdir',return_value=iter([task])),patch.object(h.os,'pidfd_open',return_value=99),patch.object(h.os,'close'),patch.object(h.signal,'pidfd_send_signal',side_effect=lambda *a:actions.append('resume')),patch.object(h.time,'monotonic',side_effect=lambda:clock[0]),patch.object(h.time,'sleep',side_effect=sleep),patch.object(h,'identity',return_value={}),patch.object(h,'startup_suffix',return_value=dict(matched=[12])):
                    result=h.observe_service_startup(cursor,expected,2.,1.)
                self.assertEqual(result['matched'],fresh)
                self.assertNotIn('old',bytes.fromhex(result['raw']['raw_hex']).decode())
                self.assertEqual(result['resumed'],0.)
                if not fresh:self.assertEqual(result['finished'],1.)
                cursor.close()

    def test_changed_birth_refused_before_resume(self):
        from unittest.mock import patch
        import observe_display_backboardd_hid as h
        with patch.object(h,'process_lifetime',return_value={}),patch.object(h.signal,'pidfd_send_signal') as resume:
            with self.assertRaisesRegex(RuntimeError,'birth changed'):h.observe_service_startup(None,dict(pid=12),2.)
            resume.assert_not_called()

    def test_real_stopped_child_resumes_and_survives_absence_bound(self):
        import tempfile,subprocess,time,os,signal
        import observe_display_backboardd_hid as h
        with tempfile.TemporaryDirectory() as d:
            log=Path(d)/'stderr';log.touch();cursor=h.MarkerCursor(log,'host')
            with log.open('a') as output:
                child=subprocess.Popen([sys.executable,'-c',"import os,signal,time,sys;os.kill(os.getpid(),signal.SIGSTOP);print('fresh resumed child',file=sys.stderr,flush=True);time.sleep(10)"],stderr=output)
                try:
                    until=time.monotonic()+2
                    while 'State:\tT' not in Path('/proc',str(child.pid),'status').read_text():
                        self.assertLess(time.monotonic(),until);time.sleep(.005)
                    expected=h.process_lifetime(child.pid)
                    result=h.observe_service_startup(cursor,expected,time.monotonic()+.5,.1)
                    self.assertFalse(result['matched']);self.assertIsNone(child.poll())
                    self.assertIn(b'fresh resumed child',bytes.fromhex(result['raw']['raw_hex']))
                    self.assertTrue(any(r['fd']==2 and r.get('matches_log') for r in result['descriptors_after']))
                    self.assertEqual(h.process_lifetime(child.pid),expected)
                finally:child.kill();child.wait();cursor.close()


class ContinuedController(unittest.TestCase):
    def test_absolute_keyword_deadline_reaches_remote_observation(self):
        import time,json
        from unittest.mock import patch
        with patch.object(m,'E',m.ROOT/'.cache/evidence/host-fixture'),patch.object(m,'deadline_record',return_value=json.dumps(dict(matched=False))) as record,patch.object(m,'save'):
            deadline=time.monotonic()+1
            self.assertEqual(m.continue_service_startup(deadline=deadline),dict(matched=False))
            self.assertEqual(record.call_args.args[2],deadline)
            self.assertIn('h.service_startup_request',record.call_args.args[1][-3])


class LiveOperationTrigger(unittest.TestCase):
    def test_fresh_display_and_gap_each_sample_once(self):
        import observe_display_backboardd_hid as h
        import tempfile
        from unittest.mock import patch,Mock
        expected=dict(pid=12,birth='34',nspid=['12','7'])
        for fresh in (True,False):
            with self.subTest(fresh=fresh),tempfile.TemporaryDirectory() as d:
                log=Path(d)/'log';log.touch();cursor=h.MarkerCursor(log,'attempt1')
                with log.open('a') as out:out.write('backboardd[7:1] StartWindowServer: main display info:\n' if fresh else 'unrelated\n')
                task=Mock();task.__truediv__=lambda _,name:task;task.read_text.return_value='TracerPid: 0\n'
                capture=Mock(return_value={'sampled':True})
                with patch.object(h,'process_lifetime',return_value=expected),patch.object(h,'descriptor_routes',return_value=[]),patch.object(h.Path,'iterdir',return_value=iter([task])),patch.object(h.os,'pidfd_open',return_value=99),patch.object(h.os,'close'),patch.object(h.signal,'pidfd_send_signal'):
                    import time
                    result=h.observe_service_startup(cursor,expected,time.monotonic()+20,1,capture=capture)
                self.assertEqual(result['display_matched'],fresh)
                self.assertEqual(result['current_operation'],{'sampled':True})
                capture.assert_called_once();self.assertEqual(capture.call_args.args[0],fresh)
                self.assertFalse(result['matched']);cursor.close()



def native_lifetime_fixture():
    import tempfile,subprocess
    root=Path('/mnt/DATA/xsim-linux-cache/display-backboardd-hid-container-deadline-20261030-r24')
    area=tempfile.TemporaryDirectory(dir=root,prefix='lifetime-ready-');directory=Path(area.name);src=directory/'fixture.c';exe=directory/'fixture'
    src.write_text('#include <stdio.h>\n#include <unistd.h>\nint main(void){puts("READY");fflush(stdout);for(;;)pause();}\n')
    subprocess.run(['cc','-static','-no-pie','-o',str(exe),str(src)],check=True,capture_output=True)
    subprocess.run([sys.executable,str(m.ROOT/'tools/disk_floor.py')],check=True,capture_output=True)
    proc=subprocess.Popen([str(exe)],stdout=subprocess.PIPE,text=True)
    if proc.stdout.readline()!='READY\n':
        proc.kill();proc.wait();proc.stdout.close();area.cleanup();raise RuntimeError('native lifetime fixture failed its ready handshake')
    return proc,area

class GenuineInputSelection(unittest.TestCase):
    def test_selection_requires_original_mapping_and_matching_fresh_audit(self):
        import observe_display_backboardd_hid as h
        maps='1000-2000 r-xp 00000000 00:00 1 /runtime/SimulatorHID.framework/SimulatorHID'
        log='Indigo registration provenance: host_pid=10 destination_port=90 audit_available=1 audit_pid=42 audit_generation=3'
        self.assertEqual(h.consumer_input_selection(maps,log,42)['missing'],[])
        for other_maps,other_log in [('',log),(maps,''),(maps,log.replace('pid=42','pid=43')),(maps,log.replace('available=1','available=0')),(maps+'\n'+maps,log)]:
            result=h.consumer_input_selection(other_maps,other_log,42)
            self.assertTrue(result['missing']);self.assertFalse(result['input_authorized'])

    def test_native_process_mapping_absence_and_same_birth_refusal(self):
        import subprocess,time,json,tempfile,os
        import observe_display_backboardd_hid as h
        from unittest.mock import patch
        # A live native process supplies real /proc maps, birth and namespace.
        proc,lifetime_area=native_lifetime_fixture()
        try:
            lifetime=h.process_lifetime(proc.pid)
            maps=Path('/proc',str(proc.pid),'maps').read_text()
            self.assertEqual(len(h.consumer_input_selection(maps,'',lifetime['nspid'][-1])['missing']),2)
            with tempfile.TemporaryDirectory() as d:
                p=Path(d);capture=p/'capture';capture.mkdir()
                request=dict(lifetime=dict(lifetime,birth='wrong'),evidence=str(capture))
                (capture/'raw.stdout').write_text('ORIGINAL_ENTRY_HIT '+json.dumps(dict(lifetime=request['lifetime']))+'\n')
                path=p/'request.json';path.write_text(json.dumps(request))
                with patch.object(h.signal,'pidfd_send_signal') as send:
                    with self.assertRaisesRegex(RuntimeError,'birth changed'):h.measure_input_readiness(path,time.monotonic()+2)
                    send.assert_not_called()
                request['lifetime']=lifetime;request.update(input_log=str(p/'hid.log'),reserve=.05)
                log=p/'hid.log';log.write_text('historical registration is excluded\n');st=log.stat()
                request['input_log_before']=dict(device=st.st_dev,inode=st.st_ino,offset=st.st_size)
                (capture/'raw.stdout').write_text('ORIGINAL_ENTRY_HIT '+json.dumps(dict(lifetime=lifetime))+'\n')
                path.write_text(json.dumps(request))
                with patch.object(h,'present_image',return_value={}):
                    result=h.measure_input_readiness(path,time.monotonic()+.15)
                self.assertFalse(result['pointer_generated']);self.assertEqual(len(result['final']['selection']['missing']),2)
                self.assertEqual((p/'input-readiness-log.raw').read_bytes(),b'')
                with patch.object(h,'present_image',return_value={}):
                    with self.assertRaises(TimeoutError):h.measure_input_readiness(path,time.monotonic()-.1)
                request['input_log_before']['inode']+=1;path.write_text(json.dumps(request))
                with patch.object(h,'present_image',return_value={}):
                    with self.assertRaisesRegex(RuntimeError,'rotated'):h.measure_input_readiness(path,time.monotonic()+1)
        finally:proc.terminate();proc.wait();proc.stdout.close();lifetime_area.cleanup()


INPUT_FIXTURE=r"""
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static volatile int rt,trap;
void handler(int s){if(s==SIGTRAP)trap++;else rt++;}
__attribute__((noinline)) void fixture_dispatch(void *p){asm volatile(""::"r"(p):"memory");}
__attribute__((noinline)) void fixture_service(void *p){fixture_dispatch(p);}
__attribute__((noinline)) void fixture_decode(void *p){fixture_service(p);}
__attribute__((noinline)) void fixture_entry(void){asm volatile("":::"memory");}
int main(int argc,char **argv){
 prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 printf("READY %d\n",getpid());fflush(stdout);
 while(access(argv[2],F_OK))usleep(1000);
 fixture_entry();
 int fd=socket(AF_UNIX,SOCK_STREAM,0);struct sockaddr_un a={.sun_family=AF_UNIX};strcpy(a.sun_path,argv[1]);
 if(connect(fd,(void*)&a,sizeof(a)))return 4;
 printf("Indigo registration provenance: host_pid=%d destination_port=123 audit_available=1 audit_pid=%d audit_generation=1\n",getpid(),getpid());
 printf("Qt input socket connected after actual Indigo guest send-right registration: 123\n");fflush(stdout);
 unsigned char b[48];
 while(1){int used=0;while(used<48){int n=read(fd,b+used,48-used);if(n<=0)return 0;used+=n;}
 if(!strcmp(argv[3],"fault"))raise(SIGSEGV);
 if(!strcmp(argv[3],"signals")&&!rt){raise(SIGRTMIN+1);raise(SIGTRAP);}
 if(strcmp(argv[3],"timeout"))fixture_decode(b);
 printf("NATIVE_PACKET type=%u state=%u signals=%d,%d\n",*(unsigned*)(b+12),*(unsigned*)(b+44),rt,trap);fflush(stdout);
 }
}
"""


# Three-argument method ABI and an actual fixed saved-caller boundary. RAX is
# deliberately nonzero at normal void return, never a success status.
COMPLETION_FIXTURE=INPUT_FIXTURE.replace(
    '__attribute__((noinline)) void fixture_dispatch(void *p){asm volatile(""::"r"(p):"memory");}\n__attribute__((noinline)) void fixture_service(void *p){fixture_dispatch(p);}\n__attribute__((noinline)) void fixture_decode(void *p){fixture_service(p);}',r'''static const char *dispatch_mode;
static unsigned char receiver[128];
__attribute__((noinline)) void fixture_dispatch(void *r,const char *s,void *e){
 if(!strcmp(dispatch_mode,"fault"))raise(SIGSEGV);
 if(!strcmp(dispatch_mode,"timeout"))for(;;)pause();
 asm volatile("mov $0x12345678,%%eax":::"rax","memory");
}
__attribute__((naked,noinline)) void fixture_call(void *r,const char *s,void *e){
 asm volatile("push %rbp; mov %rsp,%rbp; push %r13; push %r14; mov %rdx,%r13; mov %rdi,%r14; call fixture_dispatch; .global fixture_return; fixture_return: pop %r14; pop %r13; leave; ret");
}
__attribute__((noinline)) void fixture_other_call(void *r,const char *s,void *e){fixture_dispatch(r,s,e);}
__attribute__((noinline)) void fixture_service(void *r,const char *s,void *e){asm volatile("":::"memory");}
__attribute__((noinline)) void fixture_decode(void *p){asm volatile(""::"r"(p):"memory");}''').replace(' prctl(PR_SET_PTRACER,',' dispatch_mode=argv[3];\n prctl(PR_SET_PTRACER,').replace(' if(!strcmp(argv[3],"fault"))raise(SIGSEGV);','').replace(' if(strcmp(argv[3],"timeout"))fixture_decode(b);',r''' printf("NATIVE_SOURCE packet_hex=");for(int i=0;i<48;i++)printf("%02x",b[i]);printf("\n");fflush(stdout);
 if(!strcmp(argv[3],"unrelated-event"))b[24]^=1;
 fixture_decode(b);fixture_service(receiver,"serviceForIndigoHIDData:",b);
 if(!strcmp(argv[3],"wrong-caller"))fixture_other_call(receiver,"dispatchEvent:",b);
 else fixture_call(receiver,"dispatchEvent:",b);''')

class ComposedGenuineInput(unittest.TestCase):
    def test_native_qt_endpoint_consumer_click_signals_fault_timeout_and_refusals(self,passive=False,whole=False,completion=False):
        import tempfile,subprocess,os,time,json,hashlib,shutil
        import observe_display_backboardd_hid as h
        from unittest.mock import patch
        root=Path('/mnt/DATA/xsim-linux-cache/display-backboardd-hid-container-deadline-20261030-r24')
        with tempfile.TemporaryDirectory(dir=root,prefix='balanced-completion-input-' if completion else 'whole-startup-input-' if whole else 'composed-passive-input-' if passive else 'composed-input-') as d:
            area=Path(d);src=area/'fixture.c';exe=area/'fixture';src.write_text(COMPLETION_FIXTURE if completion else INPUT_FIXTURE)
            subprocess.run(['cc','-g','-O0','-no-pie','-o',str(exe),str(src)],check=True,capture_output=True);exe.chmod(0o555)
            digest=hashlib.sha256(exe.read_bytes()).hexdigest();nm=subprocess.check_output(['nm','-n',str(exe)],text=True)
            symbols={name:int(next(l.split()[0] for l in nm.splitlines() if l.endswith(' '+name)),16) for name in ('fixture_entry','fixture_decode','fixture_service','fixture_dispatch')}
            image=dict(path=str(exe),sha256=digest,size=exe.stat().st_size)
            (area/'fixture-pins.json').write_text(json.dumps(dict(source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),image=image,symbols=symbols,compile_command=['cc','-g','-O0','-no-pie','-o',str(exe),str(src)])))
            fixture=dict(path=str(exe),sha256=digest,sites=dict(call=symbols['fixture_entry']),entry_only=True,deadline_stop=True,
                consumer_sites={k:symbols['fixture_'+k] for k in h.SITES})
            if completion:fixture['dispatch_caller']=int(next(l.split()[0] for l in nm.splitlines() if l.endswith(' fixture_return')),16)
            try:
                for label in (('success','signals','timeout','fault','wrong-site','click-failure','wrong-caller','unrelated-event') if completion else ('success','signals','timeout','fault','wrong-site','click-failure')):
                    case=area/label;case.mkdir();frame=Path('/mnt/DATA/xsim-linux-cache')/(area.name+'-'+label+'-f');inp=Path('/mnt/DATA/xsim-linux-cache')/(area.name+'-'+label+'-i');release=case/'release';log=case/'input.log';log.touch()
                    subprocess.run([sys.executable,str(m.ROOT/'tools/disk_floor.py')],check=True,capture_output=True)
                    xerr=(case/'xvfb.stderr').open('w');xv=subprocess.Popen(['Xvfb','-displayfd','1','-screen','0','800x1000x24','-nolisten','tcp'],stdout=subprocess.PIPE,stderr=xerr,text=True)
                    display=':'+xv.stdout.readline().strip();env=dict(os.environ,DISPLAY=display,QT_QPA_PLATFORM='xcb',QT_XCB_NO_XI2='1')
                    verr=(case/'viewer.stderr').open('w');viewer=subprocess.Popen([str(m.HAND/'xsim-display'),'--socket',str(frame),'--input-socket',str(inp),'--report',str(case/'frame.json'),'--timeout','60'],env=env,stdout=verr,stderr=verr)
                    proc=None
                    try:
                        limit=time.monotonic()+5
                        while not frame.exists() and time.monotonic()<limit:time.sleep(.01)
                        with patch.object(m,'E',case),patch.object(m.owner,'E',case),patch.object(m,'D',[]):
                            geometry=m.prepare_qt_input(display,viewer,frame,time.monotonic()+5,label_fixture=whole)
                            before=time.monotonic();birth_floor=int(float(Path('/proc/uptime').read_text().split()[0])*os.sysconf('SC_CLK_TCK'));time.sleep(.02)
                            out=log.open('ab');proc=subprocess.Popen([str(exe),str(inp),str(release),label],stdout=out,stderr=out)
                            until=time.monotonic()+5
                            while 'READY' not in log.read_text() and time.monotonic()<until:time.sleep(.005)
                            expected=h.process_lifetime(proc.pid);context=startup_fixture_context(case,label,birth_floor,expected['namespace']);context['baseline']['monotonic']=before
                            st=log.stat();input_before=dict(device=st.st_dev,inode=st.st_ino,offset=st.st_size)
                            def advance(ev,debugger):
                                if (ev/'raw.stdout').exists() and 'SELECTED_ARMED ' in (ev/'raw.stdout').read_text():release.touch()
                            if passive:
                                request_path=m.prepare_passive_input(expected,context,time.monotonic()+5)
                                request=json.loads(request_path.read_text())
                            else:
                                capture=h.post_marker_snapshot(None,label,expected,str(exe),digest,deadline=time.monotonic()+6,evidence=case/'main',startup_context=context,selected=True,selected_fixture=fixture,on_stream=advance)
                                request_path=case/'main-request.json'
                                request=dict(evidence=str(case/'main'),lifetime=expected,attempt=label,startup_context=context,clock=h.clock_identity(),reserve=1.)
                            request.update(synthetic_image=image,input_log=str(log),input_log_before=input_before,input_socket=str(inp))
                            if whole:request.update(whole_startup=True,old_checkpoint=time.monotonic()+.2)
                            if completion:request['dispatch_completion']=True
                            request_path.write_text(json.dumps(request))
                            if passive:
                                import threading
                                timer=threading.Timer(.8 if whole else .15,release.touch);timer.start()
                                with patch.object(h.subprocess,'Popen',side_effect=AssertionError('debugger before readiness')),patch.object(h.signal,'pidfd_send_signal',side_effect=AssertionError('signal during passive startup')):
                                    ready=h.measure_input_readiness(request_path,time.monotonic()+5)
                                timer.join()
                                self.assertIsNone(ready['main']);self.assertTrue(ready['passive_selection'])
                                if whole:
                                    checkpoint=json.loads((case/'old-240-checkpoint.json').read_text());self.assertTrue(checkpoint['continued_same_original']);self.assertEqual(checkpoint['lifetime'],expected);self.assertGreater(ready['finished'],checkpoint['planned'])
                                self.assertFalse((case/'main').exists())
                                observations=[json.loads(l) for l in (case/'input-readiness-samples.jsonl').read_text().splitlines()]
                                self.assertGreaterEqual(len(observations),2)
                                self.assertTrue(all(s['untraced_tasks'] and all(t['tracer']=='0' for t in s['untraced_tasks']) for s in observations))
                            else:ready=h.measure_input_readiness(request_path,time.monotonic()+5)
                            self.assertTrue(ready['ready']);self.assertEqual(ready['endpoint']['port'],123)
                            if label=='success':
                                fresh=log.read_text()[input_before['offset']:]
                                for bad in (fresh.replace('audit_pid='+str(proc.pid),'audit_pid=0'),fresh.replace('destination_port=123','destination_port=0'),fresh.replace('registration: 123','registration: 124')):
                                    with self.assertRaises(RuntimeError):h.authenticate_input_endpoint(expected,request,bad)
                                changed=dict(expected,birth='0')
                                with self.assertRaises(RuntimeError):h.authenticate_input_endpoint(changed,request,fresh)
                            selected=dict(fixture)
                            if label=='wrong-site':selected=dict(fixture,consumer_sites=dict(fixture['consumer_sites'],dispatch=1))
                            deadline=time.monotonic()+8
                            if label in ('fault','wrong-site','click-failure','wrong-caller'):
                                from contextlib import nullcontext
                                original_command=m.input_command
                                def refuse_up(name,*args,**kwargs):
                                    if name=='qt-up':raise RuntimeError('authored post-down refusal')
                                    return original_command(name,*args,**kwargs)
                                with patch.object(m,'input_command',side_effect=refuse_up) if label=='click-failure' else nullcontext():
                                    with self.assertRaises(RuntimeError):m.run_input_consumer(request_path,ready,geometry,deadline,selected)
                                if label=='click-failure':
                                    self.assertTrue((case/'qt-emergency-up.json').exists())
                                    self.assertEqual(h.process_lifetime(proc.pid),expected)
                                    os.kill(proc.pid,__import__('signal').SIGCONT)
                                    until=time.monotonic()+2
                                    while 'state=2' not in log.read_text() and time.monotonic()<until:time.sleep(.005)
                                    self.assertIn('state=2',log.read_text())
                                if label=='wrong-site':self.assertFalse((case/'qt-down.json').exists())
                            else:
                                result=m.run_input_consumer(request_path,ready,geometry,deadline,selected)
                                self.assertEqual(result['dispatch_hit'],completion or label!='timeout');self.assertTrue(result['event']['balanced'])
                                pending=label in ('timeout','unrelated-event')
                                if whole and not pending:self.assertIn('completed_input_stop',result['capture'])
                                if whole and pending:self.assertNotIn('completed_input_stop',result['capture'])
                                if completion:
                                    self.assertEqual(result['balanced_dispatch_completed'],not pending)
                                    if not pending:
                                        self.assertEqual([r['packet']['state'] for r in result['dispatch_returns']],[1,2])
                                        self.assertTrue(all(r['return_abi']=='void' and r['result_status'] is None for r in result['dispatch_returns']))
                                        self.assertTrue(all(r['registers']['rax']==0x12345678 for r in result['dispatch_returns']))
                                if passive:self.assertGreater(result['capture']['started'],ready['finished'])
                                if not (completion and label=='timeout'):self.assertIn('state=1',log.read_text());self.assertIn('state=2',log.read_text())
                                if label=='signals':self.assertIn('signals=1,1',log.read_text());self.assertIn('"signo": 5',result['capture']['stdout'])
                            if proc.poll() is None:
                                for task in Path('/proc',str(proc.pid),'task').iterdir():self.assertIn('TracerPid:\t0', (task/'status').read_text())
                            if label not in ('wrong-site','click-failure'):self.assertTrue((case/'qt-up.json').exists())
                            self.assertTrue(json.loads((case/'consumer-request.supervision.json').read_text())['group_reaped'])
                    finally:
                        if proc is not None:
                            if proc.poll() is None:proc.kill()
                            proc.wait(timeout=5);out.close()
                        for child in (viewer,xv):
                            if child.poll() is None:child.terminate()
                            child.wait(timeout=5)
                        verr.close();xerr.close();xv.stdout.close();frame.unlink(missing_ok=True);inp.unlink(missing_ok=True)
            finally:
                if os.environ.get('HID_QUALIFICATION_EVIDENCE'):shutil.copytree(area,Path(os.environ['HID_QUALIFICATION_EVIDENCE'])/area.name)


    def test_passive_startup_composed_input_signals_fault_timeout_and_refusals(self):
        self.test_native_qt_endpoint_consumer_click_signals_fault_timeout_and_refusals(passive=True)

    def test_passive_controller_replay_refuses_before_launch(self):
        from unittest.mock import patch
        with patch.object(sys,'argv',['verify','--passive-input','--attempt','2']),patch.object(m.subprocess,'Popen') as launch:
            with self.assertRaises(SystemExit):m.main()
            launch.assert_not_called()


class StartupCurrentOperation(unittest.TestCase):
    def test_actual_pending_read_continuations_signals_fault_and_refusal(self):
        import tempfile,subprocess,hashlib,json,os,time,signal,shutil
        import observe_display_backboardd_hid as h
        root=Path('/mnt/DATA/xsim-linux-cache/display-backboardd-hid-container-deadline-20261030-r24')
        with tempfile.TemporaryDirectory(dir=root,prefix='startup-operation-') as d:
            area=Path(d);src=area/'fixture.c';exe=area/'fixture';src.write_text(SELECTED_FIXTURE)
            subprocess.run(['cc','-g','-O0','-no-pie','-pthread','-o',str(exe),str(src)],check=True,capture_output=True);exe.chmod(0o555)
            digest=hashlib.sha256(exe.read_bytes()).hexdigest();nm=subprocess.check_output(['nm','-n',str(exe)],text=True)
            symbols={name:int(next(l.split()[0] for l in nm.splitlines() if l.endswith(' '+name)),16) for name in ('invoke','selected_entry')}
            fixture=dict(path=str(exe),sha256=digest,stub=symbols['selected_entry']-7,callee=symbols['invoke'],deadline_stop=True)
            (area/'pins.json').write_text(json.dumps(dict(fixture=fixture,source_sha256=hashlib.sha256(src.read_bytes()).hexdigest())))
            try:
                for label in ('returned','signals','pending','fault','refusal'):
                    case=area/label;case.mkdir();release=case/'release';fault=case/'fault-trigger'
                    subprocess.run([sys.executable,str(m.ROOT/'tools/disk_floor.py')],check=True,capture_output=True)
                    before=time.monotonic();birth_floor=int(float(Path('/proc/uptime').read_text().split()[0])*os.sysconf('SC_CLK_TCK'));time.sleep(.02)
                    with (case/'fixture.stdout').open('w') as out:
                        proc=subprocess.Popen([str(exe),str(release),str(fault),'3','blocked'],stdout=out)
                        try:
                            until=time.monotonic()+5
                            while 'BLOCKING' not in (case/'fixture.stdout').read_text() and time.monotonic()<until:time.sleep(.005)
                            self.assertIn('BLOCKING',(case/'fixture.stdout').read_text());time.sleep(.03)
                            life=h.process_lifetime(proc.pid);self.assertTrue(h.passive_input_tasks(life))
                            context=startup_fixture_context(case,label,birth_floor,life['namespace']);context['baseline']['monotonic']=before
                            selected=dict(fixture)
                            if label=='refusal':selected['stub']+=1
                            log=case/'input.log';log.write_text('Continuous Indigo registration listener ready\n');st=log.stat()
                            absence=dict(log=str(log),before=dict(device=st.st_dev,inode=st.st_ino,offset=0))
                            actions=[]
                            def act(ev,debugger):
                                raw=ev/'raw.stdout'
                                if actions or not raw.exists() or 'SELECTED_ARMED ' not in raw.read_text():return
                                actions.append(True)
                                if label=='signals':os.kill(proc.pid,signal.SIGRTMIN+1);os.kill(proc.pid,signal.SIGTRAP)
                                if label in ('returned','signals'):release.touch()
                                if label=='fault':fault.touch()
                            kwargs=dict(deadline=time.monotonic()+8,evidence=case/'capture',startup_context=context,selected=True,selected_fixture=selected,current_operation=True,absence=absence,on_stream=act)
                            if label=='fault':
                                with self.assertRaises(RuntimeError):h.post_marker_snapshot(None,label,life,str(exe),digest,**kwargs)
                                raw=(case/'capture/raw.stdout').read_text();self.assertIn('"signo": 11',raw)
                            else:
                                result=h.post_marker_snapshot(None,label,life,str(exe),digest,**kwargs);raw=result['stdout']
                                op=next(json.loads(l.split(' ',1)[1]) for l in raw.splitlines() if l.startswith('CURRENT_OPERATION '))
                                self.assertEqual(op['linux_call']['number'],0);self.assertEqual(op['linux_call']['arguments']['rdx'],1)
                                self.assertFalse(op['entry_observed'])
                                if label=='refusal':self.assertIn('coverage_refusal',op);self.assertNotIn('SELECTED_ARMED ',raw)
                                elif label=='pending':
                                    pending=next(json.loads(l.split(' ',1)[1]) for l in raw.splitlines() if l.startswith('CURRENT_PENDING '));self.assertTrue(pending['same_initial_syscall_frame']);self.assertNotIn('CURRENT_CALLER_HIT ',raw)
                                else:
                                    self.assertIn('CURRENT_CONTINUATION_HIT ',raw);self.assertIn('CURRENT_CALLER_HIT ',raw)
                                    if label=='signals':
                                        self.assertIn('"signo": 5',raw)
                                for task in Path('/proc',str(proc.pid),'task').iterdir():self.assertIn('TracerPid:\t0',(task/'status').read_text())
                        finally:
                            if proc.poll() is None:proc.kill()
                            proc.wait(timeout=5)
            finally:
                if os.environ.get('HID_QUALIFICATION_EVIDENCE'):shutil.copytree(area,Path(os.environ['HID_QUALIFICATION_EVIDENCE'])/area.name)




def native_ready_pid(text):
    """One complete readiness record; leading diagnostic output is not identity."""
    import re
    rows=[line for line in text.splitlines(keepends=True) if line.startswith('READY')]
    if len(rows)!=1 or not re.fullmatch(r'READY [1-9][0-9]*\n',rows[0]):
        raise ValueError('missing, malformed or duplicate native READY record')
    return int(rows[0].split(' ')[1])



def wait_native_ready(log,proc,deadline,evidence):
    """Acquire and parse the same complete snapshot; record exact refusal bytes."""
    import time,json,hashlib
    raw=b'';started=time.monotonic();attempts=0
    try:
        while True:
            raw=log.read_bytes();attempts+=1
            rows=[line for line in raw.splitlines(keepends=True) if line.startswith(b'READY') and line.endswith(b'\n')]
            if rows:
                pid=native_ready_pid(raw.decode('utf-8',errors='strict'))
                (evidence/'native-ready-acquired.raw').write_bytes(raw)
                (evidence/'native-ready-acquired.json').write_text(json.dumps(dict(pid=pid,sha256=hashlib.sha256(raw).hexdigest(),started=started,finished=time.monotonic(),samples=attempts,child_process=proc.pid)))
                return pid
            if proc.poll() is not None:raise RuntimeError('native fixture launcher exited before complete READY: '+str(proc.returncode))
            if time.monotonic()>=deadline:raise TimeoutError('native fixture did not publish a complete READY before its existing deadline')
            time.sleep(min(.005,max(0,deadline-time.monotonic())))
    except BaseException as ex:
        (evidence/'native-ready-rejected.raw').write_bytes(raw)
        (evidence/'native-ready-rejected.json').write_text(json.dumps(dict(error=repr(ex),sha256=hashlib.sha256(raw).hexdigest(),started=started,finished=time.monotonic(),samples=attempts,child_process=proc.pid,child_exit=proc.poll())))
        raise


class NativeReadyRecord(unittest.TestCase):
    def test_exact_record_after_noise_and_all_ambiguous_records_refuse(self):
        self.assertEqual(native_ready_pid('Observer check deterministic leading noise\nREADY 12345\n'),12345)
        for text in ('Observer check only\n','READY x\n','READY 1','READY 0\n','READY 1 extra\n','READY 1\nREADY 1\n','READY 1\nREADY malformed\n'):
            with self.subTest(text=text),self.assertRaises(ValueError):native_ready_pid(text)


class WholeStartup(unittest.TestCase):
    def test_late_readiness_complete_click_timeout_emergency_up_and_detach(self):
        ComposedGenuineInput().test_native_qt_endpoint_consumer_click_signals_fault_timeout_and_refusals(passive=True,whole=True)

    def test_limits_and_conflicting_intermediate_mode_refuse(self):
        from unittest.mock import patch
        self.assertEqual(m.startup_window(10)['deadline'],250)
        self.assertEqual(m.startup_window(10)['outer_seconds'],410)
        self.assertEqual(m.startup_window(10,True),dict(deadline=670,old_checkpoint=250,startup_seconds=660,outer_seconds=830,viewer_seconds=1020,reserve=1.))
        for flags in (['--startup-operation'],['--startup-verifier']):
            with patch.object(sys,'argv',['verify','--whole-startup','--attempt','1']+flags),patch.object(m.subprocess,'Popen') as launch:
                with self.assertRaises(SystemExit):m.main()
                launch.assert_not_called()

    def test_actual_expiry_and_original_exit_prevent_input(self):
        import tempfile,time,json,subprocess,os,signal
        from unittest.mock import patch
        import observe_display_backboardd_hid as h
        with tempfile.TemporaryDirectory() as d:
            area=Path(d);log=area/'input.log';log.touch();st=log.stat();proc,lifetime_area=native_lifetime_fixture()
            try:
                life=h.process_lifetime(proc.pid)
                req=dict(lifetime=life,evidence=str(area/'selection'),passive_startup=True,whole_startup=True,startup_context={},attempt='fixture',reserve=.05,input_log=str(log),input_log_before=dict(device=st.st_dev,inode=st.st_ino,offset=0))
                path=area/'request.json';path.write_text(json.dumps(req))
                with patch.object(h,'startup_census_gate',return_value={}),patch.object(h,'present_image',return_value={}),patch.object(h.signal,'pidfd_send_signal',side_effect=AssertionError('signal in passive readiness')),patch.object(h.subprocess,'Popen',side_effect=AssertionError('debugger before readiness')):
                    with self.assertRaises(TimeoutError):h.measure_input_readiness(path,time.monotonic()-.1)
                    import threading
                    killer=threading.Timer(.1,lambda:os.kill(proc.pid,signal.SIGKILL));killer.start()
                    result=h.measure_input_readiness(path,time.monotonic()+2)
                    killer.join();self.assertFalse(result['ready']);self.assertIn('original process',result['outcome']);self.assertFalse(result['pointer_generated']);self.assertIn('current_proc',result)
            finally:
                if proc.poll() is None:proc.kill()
                proc.wait();proc.stdout.close();lifetime_area.cleanup()


    def test_whole_consumer_client_loss_reaps_remote_group_after_balanced_click(self,completion=False):
        import tempfile,subprocess,hashlib,json,os,time,threading,signal,shutil,ctypes
        from unittest.mock import patch
        import observe_display_backboardd_hid as h
        root=Path('/mnt/DATA/xsim-linux-cache/display-backboardd-hid-container-deadline-20261030-r24')
        # Authored host child and a separate real relay client avoid using an
        # owner's container from the staged hook. No operation is mocked.
        with patch.object(m,'D',[]),tempfile.TemporaryDirectory(dir=root,prefix='completion-client-loss-' if completion else 'whole-client-loss-') as d:
            area=Path(d);case=area/'client-loss';case.mkdir();alias=case;src=area/'fixture.c';exe=area/'fixture';src.write_text((COMPLETION_FIXTURE if completion else INPUT_FIXTURE).replace(' printf("READY %d\\n",getpid());fflush(stdout);',' printf("Observer check native pre-READY noise\\n");fflush(stdout);usleep(150000); printf("READY %d\\n",getpid());fflush(stdout);'))
            subprocess.run(['cc','-static','-g','-O0','-no-pie','-o',str(exe),str(src)],check=True,capture_output=True);exe.chmod(0o555)
            digest=hashlib.sha256(exe.read_bytes()).hexdigest();nm=subprocess.check_output(['nm','-n',str(exe)],text=True)
            fixture=dict(path=str(exe),sha256=digest,deadline_stop=True,consumer_sites={k:int(next(l.split()[0] for l in nm.splitlines() if l.endswith(' fixture_'+k)),16) for k in h.SITES})
            if completion:fixture['dispatch_caller']=int(next(l.split()[0] for l in nm.splitlines() if l.endswith(' fixture_return')),16)
            image=dict(path=str(exe),sha256=digest,size=exe.stat().st_size)
            frame=m.B/(area.name+'-f');inp=m.B/(area.name+'-i');release=case/'release';log=case/'input.log';log.write_text('Observer check deterministic leading noise\n');st=log.stat()
            subprocess.run([sys.executable,str(m.ROOT/'tools/disk_floor.py')],check=True,capture_output=True)
            xerr=(case/'xvfb.stderr').open('w');xv=subprocess.Popen(['Xvfb','-displayfd','1','-screen','0','800x1000x24','-nolisten','tcp'],stdout=subprocess.PIPE,stderr=xerr,text=True);display=':'+xv.stdout.readline().strip()
            verr=(case/'viewer.stderr').open('w');viewer=subprocess.Popen([str(m.HAND/'xsim-display'),'--socket',str(frame),'--input-socket',str(inp),'--report',str(case/'frame.json'),'--timeout','60'],stdout=verr,stderr=verr,env=dict(os.environ,DISPLAY=display,QT_QPA_PLATFORM='xcb',QT_XCB_NO_XI2='1'))
            proc=None;life=None;thread=None;worker_stopped=threading.Event();stop=threading.Event();actions=[];clients=[];supervisors=[];libc=ctypes.CDLL(None);previous_reaper=ctypes.c_int();self.assertEqual(libc.prctl(37,ctypes.byref(previous_reaper),0,0,0),0);self.assertEqual(libc.prctl(36,1,0,0,0),0);module=str(m.ROOT/'tools')
            def run(name,cmd,check=True):
                cmd=[arg.replace('/workspace/tools',module) for arg in cmd];t=time.monotonic();r=subprocess.run(cmd,capture_output=True,text=True,timeout=15);(case/(name+'.json')).write_text(json.dumps(dict(command=cmd,exit_code=r.returncode,stdout=r.stdout,stderr=r.stderr,elapsed_seconds=time.monotonic()-t)))
                if check:self.assertEqual(r.returncode,0,r.stderr)
                return r
            try:
                limit=time.monotonic()+5
                while not frame.exists() and time.monotonic()<limit:time.sleep(.005)
                with patch.object(m,'E',alias),patch.object(m.owner,'E',alias):
                    geometry=m.prepare_qt_input(display,viewer,frame,time.monotonic()+5,label_fixture=True)
                    before=time.monotonic();floor=int(float(Path('/proc/uptime').read_text().split()[0])*os.sysconf('SC_CLK_TCK'));time.sleep(.02)
                    out=log.open('ab');proc=subprocess.Popen(m.D+[str(exe),str(inp),str(release),'success'],stdout=out,stderr=out)
                    pid=wait_native_ready(log,proc,time.monotonic()+5,case);code="import sys,json;sys.path.insert(0,'/workspace/tools');import observe_display_backboardd_hid as h;print(json.dumps(h.process_lifetime(int(sys.argv[1]))))"
                    life=json.loads(run('target-lifetime',m.D+['python3','-c',code,str(pid)]).stdout)
                    context=startup_fixture_context(case,'client-loss',floor,life['namespace']);context['baseline'].update(monotonic=before,owner_host=life)
                    request=dict(passive_startup=True,whole_startup=True,synthetic_image=image,lifetime=life,attempt='client-loss',startup_context=context,clock=h.clock_identity(),reserve=1.,evidence=str(case/'selection'),input_log=str(log),input_log_before=dict(device=st.st_dev,inode=st.st_ino,offset=0),input_socket=str(inp))
                    if completion:request['dispatch_completion']=True
                    path=alias/'passive-input-request.json';path.write_text(json.dumps(request));release.touch()
                    cmd=m.D+['python3','-c',"import sys,json;sys.path.insert(0,'/workspace/tools');import observe_display_backboardd_hid as h;print(json.dumps(h.measure_input_readiness(sys.argv[1],float(sys.argv[2]))))",str(case/'passive-input-request.json'),str(time.monotonic()+6)]
                    ready=json.loads(run('actual-readiness',cmd).stdout);self.assertTrue(ready['ready'])
                    fdcode="import pathlib,os,json,sys;p=pathlib.Path('/proc',sys.argv[1]);out={};\nfor f in (p/'fd').iterdir():\n try:out[f.name]=dict(link=os.readlink(f),fdinfo=(p/'fdinfo'/f.name).read_text())\n except OSError:pass\nout['netns']=os.readlink(p/'ns/net');print(json.dumps(out))"
                    run('native-fds',m.D+['python3','-c',fdcode,str(pid)])
                    run('viewer-fds',['python3','-c',fdcode,str(viewer.pid)])
                    deadline=time.monotonic()+10;real_popen=m.subprocess.Popen;real_click=m.qt_pointer_click
                    def capture_client(cmd,*args,**kwargs):
                        if '--post-marker-request' in cmd:
                            relay="import os,sys;pid=os.fork();\nif pid==0:os.execvp(sys.argv[1],sys.argv[1:])\nos.waitpid(pid,0)"
                            child=real_popen([sys.executable,'-c',relay,*cmd],*args,**kwargs);clients.append(child)
                        else:child=real_popen(cmd,*args,**kwargs)
                        return child
                    def gated_click(*args,**kwargs):
                        if not worker_stopped.wait(4):raise RuntimeError('client-loss fixture worker not stopped')
                        return real_click(*args,**kwargs)
                    def lose_client():
                        try:
                            while not stop.is_set() and time.monotonic()<deadline:
                                raw=case/'consumer-capture/raw.stdout';err=case/'consumer-observer.stderr'
                                if clients and raw.exists() and 'SELECTED_ARMED ' in raw.read_text() and err.exists() and 'REMOTE_OWNERSHIP ' in err.read_text():
                                    ownership=json.loads(next(l.split(' ',1)[1] for l in err.read_text().splitlines() if l.startswith('REMOTE_OWNERSHIP ')))
                                    supervisors.append(ownership['supervisor']);worker=ownership['worker'];killcode="import os,sys,signal;sys.path.insert(0,'/workspace/tools');import observe_display_backboardd_hid as h;p=int(sys.argv[1]);assert h.process_lifetime(p)['birth']==sys.argv[2];signal.pidfd_send_signal(os.pidfd_open(p),signal.SIGSTOP)"
                                    run('freeze-owned-worker',m.D+['python3','-c',killcode,str(worker['pid']),worker['birth']]);worker_stopped.set()
                                    while not (case/'qt-controlled-event.json').exists() and time.monotonic()<deadline:stop.wait(.005)
                                    self.assertTrue((case/'qt-controlled-event.json').exists());clients[0].kill();actions.append(True)
                                    # The freeze establishes loss before completion. Release only
                                    # this owned worker so independent completion/reap has the
                                    # existing deadline, rather than spending it artificially stopped.
                                    resume=killcode.replace('signal.SIGSTOP','signal.SIGCONT');run('resume-owned-worker-after-client-loss',m.D+['python3','-c',resume,str(worker['pid']),worker['birth']]);return
                                stop.wait(.005)
                        except Exception as ex:actions.append(repr(ex));worker_stopped.set()
                    with patch.object(m.subprocess,'Popen',side_effect=capture_client),patch.object(m,'qt_pointer_click',side_effect=gated_click):
                        thread=threading.Thread(target=lose_client);thread.start()
                        with self.assertRaises(RuntimeError):m.run_input_consumer(path,ready,geometry,deadline,fixture)
                        thread.join(timeout=2)
                    self.assertEqual(actions,[True]);self.assertTrue((case/'qt-up.json').exists())
                    supervision=case/'consumer-request.supervision.json'
                    while not supervision.exists() and time.monotonic()<deadline+.2:time.sleep(.005)
                    sr=json.loads(supervision.read_text());self.assertTrue(sr['group_reaped'])
                    waited,status=os.waitpid(sr['supervisor']['pid'],0);self.assertEqual(waited,sr['supervisor']['pid']);self.assertTrue(os.WIFEXITED(status));supervisors.clear();(case/'actual-supervisor-parent-wait.json').write_text(json.dumps(dict(pid=waited,status=status,exit=os.waitstatus_to_exitcode(status))))
                    check="import sys,json,pathlib;sys.path.insert(0,'/workspace/tools');import observe_display_backboardd_hid as h;p=int(sys.argv[1]);r=h.process_lifetime(p);assert r['birth']==sys.argv[2];ss=[t.read_text() for t in pathlib.Path('/proc',str(p),'task').glob('*/status')];assert ss and all('TracerPid:\\t0' in s for s in ss);print(json.dumps(r))"
                    # Use parsed field values rather than relying on status indentation.
                    check=check.replace("'TracerPid:\\t0' in s", "next(l.split()[1] for l in s.splitlines() if l.startswith('TracerPid:'))=='0'")
                    run('independent-live-detach',m.D+['python3','-c',check,str(pid),life['birth']])
                    (case/'client-loss-complete.json').write_text(json.dumps(dict(actions=actions,supervision=sr,balanced_click=json.loads((case/'qt-controlled-event.json').read_text()))))
            finally:
                stop.set();worker_stopped.set()
                if thread:thread.join(timeout=2)
                if life and proc and proc.poll() is None:
                    run('owned-native-stop',m.D+['python3','-c',"import os,sys,signal;sys.path.insert(0,'/workspace/tools');import observe_display_backboardd_hid as h;p=int(sys.argv[1]);assert h.process_lifetime(p)['birth']==sys.argv[2];signal.pidfd_send_signal(os.pidfd_open(p),signal.SIGKILL)",str(life['pid']),life['birth']],False)
                if proc:
                    if proc.poll() is None:proc.kill()
                    proc.wait(timeout=10);out.close()
                for supervisor in supervisors:
                    try:os.waitpid(supervisor['pid'],0)
                    except ChildProcessError:pass
                self.assertEqual(libc.prctl(36,previous_reaper.value,0,0,0),0)
                for child in (viewer,xv):
                    if child.poll() is None:child.terminate()
                    child.wait(timeout=5)
                verr.close();xerr.close();xv.stdout.close();frame.unlink(missing_ok=True);inp.unlink(missing_ok=True)
                destination=os.environ.get('HID_QUALIFICATION_EVIDENCE') or os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE')
                if destination:shutil.copytree(area,Path(destination)/area.name)

class BalancedDispatchCompletion(unittest.TestCase):
    def test_whole_qt_down_up_actual_void_caller_returns_and_refusals(self):
        ComposedGenuineInput.test_native_qt_endpoint_consumer_click_signals_fault_timeout_and_refusals(self,passive=True,whole=True,completion=True)

    def test_actual_client_loss_balanced_up_and_consumer_reap(self):
        WholeStartup.test_whole_consumer_client_loss_reaps_remote_group_after_balanced_click(self,completion=True)


class DispatchAppleProfile(unittest.TestCase):
    def test_exact_pinned_apple_entry_layout_void_metadata_and_refusals(self):
        import struct
        from unittest.mock import patch
        import observe_display_backboardd_hid as h
        from xsim.macho import MachO
        image=MachO.open('/mnt/DATA/xsim-linux-cache/apple-system26/Library/Developer/PrivateFrameworks/CoreSimulator.framework/Versions/A/Resources/Platforms/iphoneos/Library/Frameworks/SimulatorHID.framework/SimulatorHID')
        base=0x10000000;memory=bytearray(0x60000);start=0x20000000;frame=start+0x10000;data=start+0x20000;event=start+0x30000;selector=start+0x50000
        maps=f'{base:x}-{base+0x30000:x} r--p 00000000 00:00 0 image\n{start:x}-{start+len(memory):x} rw-p 00000000 00:00 0 stack\n'
        def put(address,value):memory[address-start:address-start+len(value)]=value
        put(frame-0x1878,struct.pack('<Q',base+0x5c34));put(frame-0x1850,struct.pack('<Q',data));put(selector,b'dispatchEvent:\0')
        changes={}
        def read(address,size):
            if start<=address<start+len(memory):return bytes(memory[address-start:address-start+size])
            offset=image.file_offset(address-base);result=bytearray(image.data[offset:offset+size])
            for a,value in changes.items():
                if address<=a<address+size:result[a-address]=value
            return bytes(result)
        regs=dict(rsp=frame-0x1878,rbp=frame,rdi=start+0x40000,rdx=event,rsi=selector);extra=dict(rbx=1,r12=2,r13=event,r14=regs['rdi'],r15=3);packet=dict(data=data)
        # The material native tests execute the call/return observer. This unit
        # separately exercises every original-only byte/layout relation on the
        # immutable actual Apple image, with authored stack/argument memory.
        with patch('observer_mapped_image.checked_image_site',return_value={'unit_image':'pinned Apple bytes'}):
            result=h.dispatch_entry_profile(123,read,maps,base,regs,extra,packet)
            self.assertEqual(result['return_abi'],'void');self.assertIsNone(result['result_status'])
            for bad in (dict(regs,rsp=regs['rsp']+8),dict(regs,rdx=event+8)):
                with self.assertRaises(ValueError):h.dispatch_entry_profile(123,read,maps,base,bad,extra,packet)
            with self.assertRaises(ValueError):h.dispatch_entry_profile(123,read,maps,base,regs,extra,dict(data=data+8))
            for address in (base+0x814d,base+0x5883,base+0x5bf6,base+0xe84c,base+0x1187c):
                changes[address]=0
                with self.assertRaises(ValueError):h.dispatch_entry_profile(123,read,maps,base,regs,extra,packet)
                changes.clear()
            put(selector,b'wrongSelector:\0')
            with self.assertRaisesRegex(ValueError,'selector'):h.dispatch_entry_profile(123,read,maps,base,regs,extra,packet)

    def test_actual_apple_touch_payload_hash_endpoint_and_order_join(self):
        import tempfile,json,struct,hashlib
        import observe_display_backboardd_hid as h
        with tempfile.TemporaryDirectory() as d:
            log=Path(d)/'hid.log';log.touch();st=log.stat();endpoint=dict(registration=dict(host_pid='10',audit_pid='20'),port=30,generation=40,input_transport=dict(log=str(log),before=dict(device=st.st_dev,inode=st.st_ino,offset=0)))
            for state in (1,2):
                payload=bytearray(328);payload[:8]=bytes.fromhex('a000000002000000');struct.pack_into('<I',payload,8,11);struct.pack_into('<Q',payload,12,1234+state);struct.pack_into('<I',payload,76,int(state==1));digest=hashlib.sha256(payload).hexdigest()
                text=f'Indigo input provenance: host_pid=10 destination_port=30 registration_audit_pid=20 registration_audit_generation=40 send_result=0 cleanup_release=0 type=1 payload_bytes=328 message_bytes=352 payload_sha256={digest} input_sequence={state} state={state} timestamp={1234+state}\n'
                log.write_text(text);read=lambda a,n:bytes(payload[a-0x1000:a-0x1000+n]);maps='1000-2000 rw-p 0 00:00 0 fixture\n'
                result=h.dispatch_packet(read,maps,0x1008,endpoint);self.assertEqual((result['sequence'],result['state']),(state,state))
                log.write_text(text.replace('registration_audit_generation=40','registration_audit_generation=41'))
                with self.assertRaisesRegex(ValueError,'endpoint'):h.dispatch_packet(read,maps,0x1008,endpoint)
                log.write_text(text.replace(digest,'0'*64));self.assertIsNone(h.dispatch_packet(read,maps,0x1008,endpoint))


CATALOGUE_NATIVE_FIXTURE=r"""
#define _GNU_SOURCE
#include <sys/prctl.h>
#include <sys/resource.h>
#include <signal.h>
#include <stdint.h>
#include <unistd.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
static const char *release,*finish,*mode;static volatile int rt,tr;
void catalogue_signal(int n){if(n==SIGTRAP)tr++;else rt++;}
__attribute__((noinline)) int native_lookup(void *domain,int routine,int pid,void *uuid,const char *name,unsigned long flags,void *instance,unsigned *port,unsigned char *kind){
 if(!strcmp(name,"com.apple.lsd.mapdb")){
  if(!strcmp(mode,"signals")){raise(SIGRTMIN+1);raise(SIGTRAP);}
  if(!strcmp(mode,"fault")){prctl(PR_SET_DUMPABLE,0,0,0,0);raise(SIGSEGV);}
  if(!strcmp(mode,"pending"))while(access(finish,F_OK))usleep(1000);
 }
 *port=!strcmp(mode,"failure")?0:12345;*kind=1;return !strcmp(mode,"failure")?3:0;
}
__attribute__((noinline)) int native_caller(const char *name){unsigned port=0;unsigned char kind=0;int result=native_lookup(0,5,getpid(),0,name,0,0,&port,&kind);printf("LOOKUP %s STATUS %d PORT %u SIGNALS %d %d\n",name,result,port,rt,tr);return result;}
int main(int n,char **v){struct rlimit limit={0,0};setrlimit(RLIMIT_CORE,&limit);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);setbuf(stdout,0);signal(SIGRTMIN+1,catalogue_signal);signal(SIGTRAP,catalogue_signal);release=v[1];finish=v[2];mode=v[3];printf("READY %d\n",getpid());while(access(release,F_OK))usleep(1000);native_caller("com.apple.unrelated");native_caller("com.apple.lsd.mapdb");while(1)pause();}
"""


class CataloguePrerequisite(unittest.TestCase):
    def test_actual_daemon_terminal_during_lookup_keeps_identity_and_detaches(self):
        import tempfile,subprocess,time,os,json,signal,hashlib,shutil
        import observe_display_backboardd_hid as h
        root=Path('/mnt/DATA/xsim-linux-cache/display-backboardd-hid-container-deadline-20261030-r24')
        with tempfile.TemporaryDirectory(dir=root,prefix='catalogue-daemon-') as d:
            area=Path(d);children=[];streams=[]
            try:
                src=area/'lookup.c';src.write_text(CATALOGUE_NATIVE_FIXTURE.replace('#include <stdlib.h>','#include <stdlib.h>\n#include <pthread.h>\nstatic void *background(void *unused){for(;;)pause();return 0;}').replace('release=v[1];','pthread_t worker;pthread_create(&worker,0,background,0);release=v[1];'));exe=area/'lookup'
                native=area/'daemon.c';native.write_text(UI_NATIVE_FIXTURE.replace('UI_NATIVE_READY','READY'));daemon_exe=area/'daemon-native'
                for source,binary in ((src,exe),(native,daemon_exe)):
                    subprocess.run(['cc','-g','-O0','-no-pie','-o',str(binary),str(source)],check=True,capture_output=True);binary.chmod(0o555)
                def image(binary):return dict(path=str(binary),sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),size=binary.stat().st_size)
                def launch(name,command):
                    case=area/name;case.mkdir();log=case/'native.log';out=log.open('wb',buffering=0);streams.append(out)
                    child=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=out,stderr=out);children.append(child)
                    self.assertEqual(wait_native_ready(log,child,time.monotonic()+3,case),child.pid);time.sleep(.03)
                    return child,h.process_lifetime(child.pid)
                parent,parent_life=launch('parent',[str(daemon_exe)])
                release=area/'release';finish=area/'finish';target,life=launch('target',[str(exe),str(release),str(finish),'pending'])
                daemon,daemon_life=launch('daemon',[str(daemon_exe)])
                namespace=life['namespace'];baseline=dict(namespace=namespace,birth_floor=int(parent_life['birth']))
                daemon_log=area/'daemon/native.log';stat=daemon_log.stat();logs={'com.apple.lsd.fixture.stderr.log':dict(path=str(daemon_log),device=stat.st_dev,inode=stat.st_ino,offset=0,prefix_sha256=hashlib.sha256(b'').hexdigest())}
                monitor=dict(request=dict(baseline=dict(namespace=namespace,birth_floor=int(daemon_life['birth'])),known={'lsd':daemon_life},logs=logs,fixture_image=image(daemon_exe),fixture_role='lsd'),parent=parent_life,parent_baseline=baseline,parent_fixture_image=image(daemon_exe))
                probe=area/'preflight';probe.mkdir();state=h.catalogue_daemon_progress(monitor,probe,fixture=True)
                self.assertEqual(state['original']['lifetime'],daemon_life);self.assertEqual(state['original']['image']['sha256'],image(daemon_exe)['sha256']);self.assertIsNone(state['terminal'])
                target_proof=h.present_image(life,str(exe),image(exe)['sha256']);sb=dict(lifetime=life,image=target_proof,catalogue_xpc=target_proof,tasks=h.passive_input_tasks(life))
                self.assertGreater(len(sb['tasks']),1);self.assertTrue(m.catalogue_lookup_ready(sb,state['original'],True))
                self.assertFalse(m.catalogue_lookup_ready(sb,dict(state['original'],image=None),True));self.assertFalse(m.catalogue_lookup_ready(sb,dict(state['original'],log_routes=[]),True));self.assertFalse(m.catalogue_lookup_ready(sb,state['original'],False));self.assertFalse(m.catalogue_lookup_ready(dict(sb,catalogue_xpc=None),state['original'],True))
                import copy
                bad=copy.deepcopy(monitor);bad['request']['known']['lsd']['birth']=str(int(daemon_life['birth'])+1)
                with self.assertRaises(ValueError):h.catalogue_daemon_progress(bad,probe,fixture=True)
                bad=copy.deepcopy(monitor);bad['parent_baseline']['namespace']='pid:[wrong]'
                with self.assertRaises(ValueError):h.catalogue_daemon_progress(bad,probe,fixture=True)
                with self.assertRaises(ValueError):h.catalogue_daemon_progress(monitor,probe)
                nm={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm','-n',str(exe)],text=True).splitlines() if len(l.split())==3};entry=nm['native_lookup']
                dis=subprocess.check_output(['objdump','-d','--disassemble=native_caller',str(exe)],text=True);line=next(l for l in dis.splitlines() if 'call' in l and '<native_lookup>' in l);caller=int(line.strip().split(':')[0],16)+5
                fixture=dict(path=str(exe),sha256=image(exe)['sha256'],entry=entry,caller=caller,prefix=exe.read_bytes()[entry-0x400000:entry-0x400000+16].hex(),deadline_stop=True)
                context=startup_fixture_context(area,'daemon-loss',int(parent_life['birth']),namespace);context['baseline'].update(owner_host=life);context['catalogue_monitor']=monitor
                triggered=set()
                def act(evidence,debugger):
                    raw=(evidence/'raw.stdout').read_text()
                    if 'SELECTED_ARMED ' in raw and 'release' not in triggered:release.touch();triggered.add('release')
                    if 'CATALOGUE_ENTRY ' in raw and 'fault' not in triggered:
                        daemon.stdin.write(b'f');daemon.stdin.flush();triggered.add('fault')
                deadline=time.monotonic()+8
                result=h.post_marker_snapshot(None,'daemon-loss',life,str(exe),image(exe)['sha256'],deadline=deadline,evidence=area/'capture',startup_context=context,selected=True,selected_fixture=fixture,catalogue=True,on_stream=act)
                self.assertTrue(result['success']);self.assertLess(time.monotonic(),deadline-1);self.assertIn('CATALOGUE_PENDING ',result['stdout']);self.assertNotIn('CATALOGUE_RETURN ',result['stdout']);self.assertTrue(result['catalogue_daemon']['parent_held']);self.assertEqual(result['catalogue_daemon']['terminal']['lifetime'],daemon_life)
                self.assertEqual(Path('/proc',str(parent.pid),'stat').read_text().rsplit(')',1)[1].split()[0],'T');self.assertTrue(all(t['tracer']=='0' for t in result['untraced_tasks']));self.assertFalse(Path('/proc',str(result['debugger']['pid'])).exists());self.assertIn('catalogue_daemon_terminal_stop',result)
                samples=[json.loads(p.read_text()) for p in (area/'capture').glob('catalogue-daemon-*.json')];self.assertTrue(any(s['state']['original'] for s in samples));self.assertTrue(any(s['state']['terminal'] for s in samples))
                daemon.wait(timeout=2);self.assertEqual(daemon.returncode,-signal.SIGSEGV);finish.touch()
                # The composed remote client-loss route keeps the daemon
                # census and the existing bounded debugger/group cleanup.
                parent2,parent_life2=launch('parent2',[str(daemon_exe)])
                release2=area/'release2';finish2=area/'finish2';target2,life2=launch('target2',[str(exe),str(release2),str(finish2),'pending'])
                daemon2,daemon_life2=launch('daemon2',[str(daemon_exe)])
                monitor2=copy.deepcopy(monitor);monitor2.update(parent=parent_life2,parent_baseline=dict(namespace=namespace,birth_floor=int(parent_life2['birth'])))
                monitor2['request'].update(baseline=dict(namespace=namespace,birth_floor=int(daemon_life2['birth'])),known={'lsd':daemon_life2},logs={})
                context2=startup_fixture_context(area,'daemon-client-loss',int(parent_life2['birth']),namespace);context2['baseline'].update(owner_host=life2);context2['catalogue_monitor']=monitor2
                deadline2=time.monotonic()+8;path=area/'client-request.json';path.write_text(json.dumps(dict(mode='catalogue',attempt='daemon-client-loss',lifetime=life2,startup_context=context2,synthetic_image=image(exe),selected_fixture=fixture,deadline=deadline2,clock=h.clock_identity(),evidence=str(area/'client-capture'),reserve=1.)))
                command=[sys.executable,str(m.ROOT/'tools/observe_display_backboardd_hid.py'),'--post-marker-request',str(path),'--absolute-deadline',str(deadline2)]
                import ctypes
                libc=ctypes.CDLL(None);previous=ctypes.c_int();self.assertEqual(libc.prctl(37,ctypes.byref(previous),0,0,0),0);self.assertEqual(libc.prctl(36,1,0,0,0),0)
                relay="import os,sys;pid=os.fork();\nif pid==0:os.execvp(sys.argv[1],sys.argv[1:])\nos.waitpid(pid,0)"
                client=None;supervisor=None;lost=False
                try:
                    with (area/'client.stdout').open('w') as out,(area/'client.stderr').open('w') as err:client=subprocess.Popen([sys.executable,'-c',relay,*command],stdout=out,stderr=err)
                    while time.monotonic()<deadline2:
                        raw=(area/'client-capture/raw.stdout').read_text() if (area/'client-capture/raw.stdout').exists() else ''
                        if 'SELECTED_ARMED ' in raw:release2.touch()
                        if 'CATALOGUE_ENTRY ' in raw and not lost:
                            supervisor=json.loads(next(l.split(' ',1)[1] for l in (area/'client.stderr').read_text().splitlines() if l.startswith('REMOTE_OWNERSHIP ')))['supervisor'];client.kill();client.wait(timeout=1);self.assertEqual(client.returncode,-signal.SIGKILL);lost=True
                        if path.with_suffix('.supervision.json').exists():break
                        time.sleep(.005)
                    sr=json.loads(path.with_suffix('.supervision.json').read_text());self.assertTrue(lost);self.assertTrue(sr['group_reaped']);self.assertFalse(sr['overrun'])
                    waited,status=os.waitpid(supervisor['pid'],os.WNOHANG)
                    while not waited and time.monotonic()<deadline2:
                        time.sleep(.005);waited,status=os.waitpid(supervisor['pid'],os.WNOHANG)
                    self.assertEqual(waited,supervisor['pid']);self.assertTrue(os.WIFEXITED(status));supervisor=None
                    result2=json.loads((area/'client-capture/result.json').read_text());self.assertTrue(result2['success']);self.assertTrue(result2['catalogue_daemon']['original']['image']);self.assertIsNone(result2['catalogue_daemon']['terminal']);self.assertIn('CATALOGUE_PENDING ',result2['stdout']);h.passive_input_tasks(life2);h.passive_input_tasks(daemon_life2)
                    (area/'actual-client-loss-parent-wait.json').write_text(json.dumps(dict(pid=waited,status=status,supervision=sr)))
                finally:
                    if client and client.poll() is None:client.kill();client.wait(timeout=1)
                    if supervisor:
                        while time.monotonic()<deadline2:
                            waited,status=os.waitpid(supervisor['pid'],os.WNOHANG)
                            if waited:break
                            time.sleep(.005)
                    self.assertEqual(libc.prctl(36,previous.value,0,0,0),0)
            finally:
                for child in reversed(children):
                    if child.poll() is None:child.kill()
                    child.wait(timeout=3)
                    child.stdin.close()
                for stream in streams:stream.close()
                target=os.environ.get('HID_QUALIFICATION_EVIDENCE')
                if target:shutil.copytree(area,Path(target)/area.name)

    def test_pinned_original_libxpc_mapdb_argument_and_return_sites(self):
        import hashlib
        from xsim.macho import MachO
        import observe_display_backboardd_hid as h
        path=m.B/'host-runtime-mount'/m.owner.SUFFIX/'usr/lib/system/libxpc.dylib';data=path.read_bytes();image=MachO(data)
        self.assertEqual(hashlib.sha256(data).hexdigest(),h.CATALOGUE_XPC_SHA);self.assertEqual(image.symbols['__xpc_look_up_endpoint'],0x3862)
        def at(address,n):return image.data[image.file_offset(address):image.file_offset(address)+n]
        self.assertEqual(at(0x3862,17),bytes.fromhex('554889e54157415641554154534883ec78'))
        call=at(0xbdcc,5);self.assertEqual(call[0],0xe8);self.assertEqual(0xbdd1+int.from_bytes(call[1:],'little',signed=True),0x3862)
        self.assertEqual(at(0xbdd1,9),bytes.fromhex('4883c4204189c785c0'))
        # Fifth argument R8 is the name; eighth stack argument is port output.
        # The earlier readonly disassembly establishes these exact ABI slots.
        self.assertEqual(at(0x3876,7),bytes.fromhex('4c898578ffffff'))
        self.assertEqual(at(0x3917,7),bytes.fromhex('488b9578ffffff'))
        self.assertEqual(at(0x396e,4),bytes.fromhex('4c8b6518'));self.assertEqual(at(0x3982,4),bytes.fromhex('41890424'))

    def test_actual_original_job_staging_semantics_restore_and_refusals(self):
        import tempfile,json,hashlib,shutil,plistlib
        root=Path('/mnt/DATA/xsim-linux-cache/display-backboardd-hid-container-deadline-20261030-r24')
        with tempfile.TemporaryDirectory(dir=root,prefix='catalogue-job-') as d:
            area=Path(d);runtime=area/'runtime';configuration=area/'configuration';logs=area/'logs';evidence=area/'attempt1'
            original=m.B/'host-runtime-mount'/m.owner.SUFFIX/'System/Library/LaunchDaemons/com.apple.lsd.plist';source=runtime/'System/Library/LaunchDaemons/com.apple.lsd.plist';source.parent.mkdir(parents=True);source.write_bytes(original.read_bytes());source.chmod(0o444)
            configuration.mkdir();(configuration/'jobs').mkdir();logs.mkdir();(configuration/'environment.json').write_text(json.dumps({'DYLD_ROOT_PATH':'/fixture/runtime'}))
            fixture=(configuration,logs,runtime,Path('/usr/bin/true'),'/fixture/runtime');before={str(p.relative_to(configuration)):p.read_bytes() for p in configuration.rglob('*') if p.is_file()}
            result=m.catalogue_stage(evidence,fixture_paths=fixture);job=plistlib.loads((configuration/'jobs/com.apple.lsd.plist').read_bytes());apple=plistlib.loads(original.read_bytes())
            for key in apple:
                if key not in ('ProgramArguments','EnvironmentVariables'):self.assertEqual(job[key],apple[key])
            self.assertNotIn('RunAtLoad',job);self.assertNotIn('KeepAlive',job);self.assertEqual(job['UserName'],'mobile');self.assertTrue(job['MachServices']['com.apple.lsd.mapdb']);self.assertEqual(job['ProgramArguments'],['/fixture/runtime/usr/libexec/lsd']);self.assertEqual(len(result['added_logs']),2)
            Path(result['added_logs'][0]).write_bytes(b'actual fixture log\n');restored=m.catalogue_stage(evidence,restore=True,fixture_paths=fixture);self.assertTrue(restored['restored']);self.assertFalse((configuration/'jobs/com.apple.lsd.plist').exists());self.assertTrue(all(not Path(p).exists() for p in result['added_logs']));self.assertEqual({str(p.relative_to(configuration)):p.read_bytes() for p in configuration.rglob('*') if p.is_file()},before)
            with self.assertRaises(ValueError):m.catalogue_job_bytes(b'not original',{},'/fixture','','')
            bad=configuration/'jobs/com.apple.lsd.plist';bad.write_bytes(plistlib.dumps(dict(apple,MachServices={'fake.mapdb':True})))
            with self.assertRaises(ValueError):m.catalogue_stage(area/'attempt2',fixture_paths=fixture)
            target=__import__('os').environ.get('HID_QUALIFICATION_EVIDENCE')
            if target:shutil.copytree(area,Path(target)/area.name)

    def test_original_post_lookup_enumeration_identity_time_and_zero(self):
        import datetime
        now=datetime.datetime.now(datetime.timezone.utc);stamp=now.strftime('%Y-%m-%d %H:%M:%S.%f%z');life=dict(nspid=['55']);lookup=dict(unix_time=now.timestamp()-.1,invocation=dict(thread_nspid=['66']))
        text=f'{stamp} SpringBoard[55:66] [AppDataStore] LSEnumerator returned zero apps\n'
        result=m.catalogue_enumeration(text,life,lookup);self.assertEqual(result[0]['apps'],0);self.assertTrue(result[0]['same_lookup_thread'])
        self.assertFalse(m.catalogue_enumeration(text,dict(nspid=['56']),lookup));self.assertFalse(m.catalogue_enumeration(text,life,None));self.assertFalse(m.catalogue_enumeration(text,life,dict(lookup,unix_time=now.timestamp()+1)))
        other=m.catalogue_enumeration(text.replace(':66]',':67]').replace('zero apps','7 apps'),life,lookup);self.assertEqual(other[0]['apps'],7);self.assertFalse(other[0]['same_lookup_thread'])
        self.assertFalse(m.catalogue_failure_complete(dict(raw_int_status=0),None,result));self.assertFalse(m.catalogue_failure_complete(dict(raw_int_status=3),None,[]));self.assertTrue(m.catalogue_failure_complete(dict(raw_int_status=3),None,result));self.assertTrue(m.catalogue_failure_complete(dict(raw_int_status=0),{'lsd':'terminal'},result))

    def test_actual_native_lookup_return_signal_fault_pending_and_site_refusal(self):
        import tempfile,subprocess,time,os,json,signal,hashlib,shutil,re
        import observe_display_backboardd_hid as h
        root=Path('/mnt/DATA/xsim-linux-cache/display-backboardd-hid-container-deadline-20261030-r24')
        with tempfile.TemporaryDirectory(dir=root,prefix='catalogue-lookup-') as d:
            area=Path(d);src=area/'fixture.c';exe=area/'fixture';src.write_text(CATALOGUE_NATIVE_FIXTURE)
            subprocess.run(['cc','-g','-O0','-no-pie','-pthread','-o',str(exe),str(src)],check=True,capture_output=True);exe.chmod(0o555)
            digest=hashlib.sha256(exe.read_bytes()).hexdigest();nm={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm','-n',str(exe)],text=True).splitlines() if len(l.split())==3};entry=nm['native_lookup']
            dis=subprocess.check_output(['objdump','-d','--disassemble=native_caller',str(exe)],text=True);callline=next(l for l in dis.splitlines() if 'call' in l and '<native_lookup>' in l);caller=int(callline.strip().split(':')[0],16)+5
            # This non-PIE authored ELF has one 0x400000 image base.
            prefix=exe.read_bytes()[entry-0x400000:entry-0x400000+16].hex();fixture=dict(path=str(exe),sha256=digest,entry=entry,caller=caller,prefix=prefix,deadline_stop=True)
            for label in ('success','failure','signals','pending','fault','wrong-site','supervised','client-loss'):
                case=area/label;case.mkdir();release=case/'release';finish=case/'finish';log=case/'native.log';start=time.monotonic();floor=int(float(Path('/proc/uptime').read_text().split()[0])*os.sysconf('SC_CLK_TCK'));time.sleep(.02)
                subprocess.run([sys.executable,str(m.ROOT/'tools/disk_floor.py')],check=True,capture_output=True)
                with log.open('wb',buffering=0) as out:child=subprocess.Popen([str(exe),str(release),str(finish),'pending' if label=='client-loss' else label],stdout=out,stderr=out)
                try:
                    pid=wait_native_ready(log,child,time.monotonic()+3,case);life=h.process_lifetime(pid);context=startup_fixture_context(case,label,floor,life['namespace']);context['baseline'].update(monotonic=start,owner_host=life)
                    chosen=dict(fixture,caller=caller+1) if label=='wrong-site' else fixture;triggered=[]
                    def act(evidence,debugger):
                        if not triggered and 'SELECTED_ARMED ' in (evidence/'raw.stdout').read_text():release.touch();triggered.append(True)
                    kwargs=dict(deadline=time.monotonic()+6,evidence=case/'capture',startup_context=context,selected=True,selected_fixture=chosen,catalogue=True,on_stream=act)
                    if label in ('supervised','client-loss'):
                        import ctypes
                        deadline=time.monotonic()+8;path=case/'request.json';request=dict(mode='catalogue',attempt=label,lifetime=life,startup_context=context,synthetic_image=dict(path=str(exe),sha256=digest,size=exe.stat().st_size),selected_fixture=fixture,deadline=deadline,clock=h.clock_identity(),evidence=str(case/'capture'),reserve=1.)
                        path.write_text(json.dumps(request));command=[sys.executable,str(m.ROOT/'tools/observe_display_backboardd_hid.py'),'--post-marker-request',str(path),'--absolute-deadline',str(deadline)]
                        libc=ctypes.CDLL(None);previous=ctypes.c_int();self.assertEqual(libc.prctl(37,ctypes.byref(previous),0,0,0),0);self.assertEqual(libc.prctl(36,1,0,0,0),0)
                        relay="import os,sys;pid=os.fork();\nif pid==0:os.execvp(sys.argv[1],sys.argv[1:])\nos.waitpid(pid,0)"
                        supervisor=None;client=None
                        try:
                            with (case/'client.stdout').open('w') as out,(case/'client.stderr').open('w') as err:client=subprocess.Popen([sys.executable,'-c',relay,*command],stdout=out,stderr=err)
                            released=False;lost=False
                            while time.monotonic()<deadline:
                                raw=(case/'capture/raw.stdout').read_text() if (case/'capture/raw.stdout').exists() else ''
                                if 'SELECTED_ARMED ' in raw and not released:release.touch();released=True
                                if label=='client-loss' and 'CATALOGUE_ENTRY ' in raw and not lost:
                                    ownership=json.loads(next(l.split(' ',1)[1] for l in (case/'client.stderr').read_text().splitlines() if l.startswith('REMOTE_OWNERSHIP ')));supervisor=ownership['supervisor'];client.kill();client.wait(timeout=1);self.assertEqual(client.returncode,-signal.SIGKILL);lost=True
                                if path.with_suffix('.supervision.json').exists():break
                                time.sleep(.005)
                            sr=json.loads(path.with_suffix('.supervision.json').read_text());self.assertTrue(sr['group_reaped']);self.assertFalse(sr['overrun'])
                            if label=='client-loss':
                                self.assertTrue(lost);waited,status=os.waitpid(supervisor['pid'],os.WNOHANG)
                                while not waited and time.monotonic()<deadline:
                                    time.sleep(.005);waited,status=os.waitpid(supervisor['pid'],os.WNOHANG)
                                self.assertEqual(waited,supervisor['pid']);self.assertTrue(os.WIFEXITED(status));supervisor=None
                                self.assertIn('CATALOGUE_PENDING ',(case/'capture/raw.stdout').read_text());self.assertNotIn('CATALOGUE_RETURN ',(case/'capture/raw.stdout').read_text());h.passive_input_tasks(life)
                                (case/'actual-supervisor-parent-wait.json').write_text(json.dumps(dict(pid=waited,status=status,supervision=sr)))
                            else:
                                client.wait(timeout=1);self.assertEqual(client.returncode,0);self.assertIn('CATALOGUE_RETURN ',(case/'capture/raw.stdout').read_text());h.passive_input_tasks(life)
                        finally:
                            if client and client.poll() is None:client.kill();client.wait(timeout=1)
                            if supervisor:
                                until=deadline+.2
                                while time.monotonic()<until:
                                    waited,status=os.waitpid(supervisor['pid'],os.WNOHANG)
                                    if waited:break
                                    time.sleep(.005)
                            self.assertEqual(libc.prctl(36,previous.value,0,0,0),0)
                    elif label in ('fault','wrong-site'):
                        with self.assertRaises(RuntimeError):h.post_marker_snapshot(None,label,life,str(exe),digest,**kwargs)
                    else:
                        receipt=h.post_marker_snapshot(None,label,life,str(exe),digest,**kwargs);self.assertTrue(receipt['success']);self.assertTrue(all(t['tracer']=='0' for t in receipt['untraced_tasks']));raw=receipt['stdout']
                        if label=='pending':self.assertIn('CATALOGUE_PENDING ',raw);self.assertNotIn('CATALOGUE_RETURN ',raw)
                        else:
                            event=json.loads(next(l.split(' ',1)[1] for l in raw.splitlines() if l.startswith('CATALOGUE_RETURN ')));self.assertEqual(event['raw_int_status'],3 if label=='failure' else 0);self.assertEqual(event['port'],0 if label=='failure' else 12345);self.assertTrue(event['invocation']['fixture']);self.assertEqual(bytes.fromhex(event['invocation']['name']['raw_hex']),b'com.apple.lsd.mapdb\0');self.assertEqual(event['registers']['rsp'],event['invocation']['registers']['rsp']+8)
                    if label=='fault':child.wait(timeout=2);self.assertEqual(child.returncode,-signal.SIGSEGV)
                finally:
                    finish.touch()
                    if child.poll() is None:child.kill()
                    child.wait(timeout=3)
                    destination=os.environ.get('HID_QUALIFICATION_EVIDENCE')
                    if destination:shutil.copytree(case,Path(destination)/area.name/label,dirs_exist_ok=True)
            target=os.environ.get('HID_QUALIFICATION_EVIDENCE')
            if target:shutil.copytree(area,Path(target)/area.name,dirs_exist_ok=True)


UI_NATIVE_FIXTURE=r"""
#include <unistd.h>
#include <signal.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <stdio.h>
static volatile int rt,tr;
void handler(int s){if(s==SIGTRAP)tr++;else rt++;}
int main(int argc,char **argv){struct rlimit limit={0,0};setrlimit(RLIMIT_CORE,&limit);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);if(argc>1)prctl(PR_SET_DUMPABLE,0,0,0,0);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 dprintf(2,"UI_NATIVE_READY %d\n",getpid());char byte;for(;;){int n=read(0,&byte,1);if(n<=0)return 0;if(byte=='f'){prctl(PR_SET_DUMPABLE,0,0,0,0);raise(SIGSEGV);}dprintf(2,"UI_NATIVE_SIGNALS %d %d\n",rt,tr);}}
"""

UI_RECEIVE_NATIVE=r"""
#define _GNU_SOURCE
#include <sys/socket.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdint.h>
#include <unistd.h>
#include <string.h>
static int rt,tr,peer;
static void *complete(void *unused){char c;read(0,&c,1);write(peer,"x",1);return 0;}
static void handle(int n){if(n==SIGTRAP)tr++;else rt++;}
extern long ui_parent(int,struct msghdr*,void*);
int main(){
 struct rlimit limit={0,0};setrlimit(RLIMIT_CORE,&limit);
 prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);setbuf(stdout,0);
 signal(SIGRTMIN+1,handle);signal(SIGTRAP,handle);
 int pair[2];socketpair(AF_UNIX,SOCK_DGRAM,0,pair);peer=pair[1];pthread_t worker;pthread_create(&worker,0,complete,0);
 char bytes[48]={0};struct iovec v={bytes,sizeof(bytes)};struct msghdr msg={.msg_iov=&v,.msg_iovlen=1};
 struct {uint32_t number,pid,tid,arch;uint64_t message;uint32_t option,send_size,receive_size,port,timeout,priority;uint64_t receive_message;} req={38,getpid(),getpid(),2,0,2,0,4096,1234,0,0,0};
 printf("READY %d\n",getpid());
 long n=ui_parent(pair[0],&msg,&req);
 printf("RETURN %ld SIGNALS %d %d\n",n,rt,tr);
 prctl(PR_SET_DUMPABLE,0,0,0,0);raise(SIGSEGV);return 0;
}
__asm__(".text\n.global ui_parent\nui_parent:\n"
 "push %rbp; mov %rsp,%rbp; sub $0x180,%rsp; mov %edi,-0x28(%rbp); mov %rsi,-0x30(%rbp);"
 "mov %rdx,%rsi; lea -0x78(%rbp),%rdi; mov $7,%rcx; rep movsq;"
 "mov -0x30(%rbp),%rsi; lea -0x140(%rbp),%rdi; mov $7,%rcx; rep movsq;"
 "mov -0x28(%rbp),%edi; lea -0x140(%rbp),%rsi;"
 ".org ui_parent+0x2df,0x90; call ui_hook; leave; ret;"
 ".global ui_hook\nui_hook:\n"
 "push %rbp; mov %rsp,%rbp; sub $0x150,%rsp; mov %edi,-12(%rbp); mov %rsi,-24(%rbp); movq $0,-32(%rbp);"
 "movslq -12(%rbp),%rdi; mov -24(%rbp),%rsi; xor %eax,%eax; mov %eax,%r9d; mov %r9,%rdx; mov %r9,%rcx; mov %r9,%r8; movl $47,(%rsp);"
 "call ui_stub; leave; ret;"
 ".global ui_stub\nui_stub:\nmov 8(%rsp),%eax; mov %rcx,%r10; syscall; ret;");
"""

class UICompletion(unittest.TestCase):
    def test_actual_native_pinned_receive_request_and_wrong_layout_site(self):
        import tempfile,subprocess,time,os,json,signal,hashlib,shutil
        import observe_display_backboardd_hid as h
        from observer_mapped_image import checked_image_site
        root=Path('/mnt/DATA/xsim-linux-cache/display-backboardd-hid-container-deadline-20261030-r24')
        with tempfile.TemporaryDirectory(dir=root,prefix='ui-receive-') as d:
            area=Path(d);src=area/'fixture.c';exe=area/'fixture';src.write_text(UI_RECEIVE_NATIVE)
            subprocess.run(['cc','-g','-O0','-no-pie','-o',str(exe),str(src)],check=True,capture_output=True);exe.chmod(0o555)
            symbols={line.split()[2]:int(line.split()[0],16) for line in subprocess.check_output(['nm','-n',str(exe)],text=True).splitlines() if len(line.split())==3}
            image=dict(path=str(exe),size=exe.stat().st_size,sha256=hashlib.sha256(exe.read_bytes()).hexdigest());h.validate_synthetic_image(image)
            log=area/'native.log'
            with log.open('wb',buffering=0) as output:child=subprocess.Popen([str(exe)],stdin=subprocess.PIPE,stdout=output,stderr=output)
            try:
                until=time.monotonic()+3
                while b'READY ' not in log.read_bytes() and time.monotonic()<until:time.sleep(.005)
                life=h.process_lifetime(child.pid);rootproc=Path('/proc',str(child.pid))
                until=time.monotonic()+2
                while time.monotonic()<until:
                    raw=(rootproc/'syscall').read_text().split()
                    if len(raw)==9 and raw[0]=='47':break
                    time.sleep(.005)
                regs=dict(zip(('orig_rax','rdi','rsi','rdx','r10','r8','r9','rsp','rip'),[int(w,0) for w in raw]));maps=(rootproc/'maps').read_text()
                with (rootproc/'mem').open('rb',buffering=0) as mem:
                    def read(a,n):mem.seek(a);return mem.read(n)
                    prove=lambda address:checked_image_site(child.pid,maps,str(exe),address,image['sha256'],read)
                    args=(regs,read,maps,prove,symbols['ui_hook'],symbols['ui_stub'],symbols['ui_parent'])
                    result=h.ui_receive_context(*args,fixture=True);self.assertEqual(result['request']['receive_name'],1234);self.assertEqual(result['request']['options'],2);self.assertTrue(result['fixture'])
                    with self.assertRaisesRegex(ValueError,'syscall site'):h.ui_receive_context(dict(regs,rip=regs['rip']+1),*args[1:],fixture=True)
                    with self.assertRaises(ValueError):h.ui_receive_context(*args[:4],symbols['ui_hook']+1,*args[5:],fixture=True)
                    def wrong(a,n):return bytes(n) if a==symbols['ui_parent'] else read(a,n)
                    with self.assertRaisesRegex(ValueError,'parent layout'):h.ui_receive_context(regs,wrong,*args[2:],fixture=True)
                os.kill(child.pid,signal.SIGRTMIN+1);os.kill(child.pid,signal.SIGTRAP)
                time.sleep(.05);self.assertIn('TracerPid:\t0',(rootproc/'status').read_text())
                child.stdin.write(b'x');child.stdin.flush();child.wait(timeout=2)
                self.assertEqual(child.returncode,-signal.SIGSEGV);self.assertIn(b'RETURN 1 SIGNALS 1 1',log.read_bytes())
                (area/'request-result.json').write_text(json.dumps(dict(context=result,lifetime=life,parent_wait_exit=child.returncode)))
            finally:
                if child.poll() is None:child.kill()
                child.wait();child.stdin.close();target=os.environ.get('HID_QUALIFICATION_EVIDENCE')
                if target:shutil.copytree(area,Path(target)/area.name)

    def test_completion_bound_keeps_old_modes(self):
        self.assertEqual(m.startup_window(10,True)['deadline'],670)
        self.assertEqual(m.startup_window(10,True,True),dict(deadline=1210,old_checkpoint=250,progress_checkpoint=670,startup_seconds=1200,outer_seconds=1370,viewer_seconds=1560,reserve=1.))


class OriginalUIOutput(unittest.TestCase):
    def test_actual_native_passive_job_operation_deadline_retirement_fault_and_refusal(self):
        import tempfile,subprocess,time,os,json,signal,hashlib,shutil
        from unittest.mock import patch
        import observe_display_backboardd_hid as h
        root=Path('/mnt/DATA/xsim-linux-cache/display-backboardd-hid-container-deadline-20261030-r24')
        with tempfile.TemporaryDirectory(dir=root,prefix='ui-original-') as d:
            area=Path(d);src=area/'fixture.c';exe=area/'fixture';src.write_text(UI_NATIVE_FIXTURE)
            subprocess.run(['cc','-g','-O0','-no-pie','-o',str(exe),str(src)],check=True,capture_output=True);exe.chmod(0o555)
            image=dict(path=str(exe),sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),size=exe.stat().st_size)
            log=area/'stderr';log.write_bytes(b'old diagnostic excluded\n');st=log.stat();floor=int(float(Path('/proc/uptime').read_text().split()[0])*os.sysconf('SC_CLK_TCK'));baseline=dict(namespace=os.readlink('/proc/self/ns/pid'),birth_floor=floor)
            request=dict(baseline=baseline,fixture_image=image,known={},logs={'com.apple.SpringBoard.stderr.log':dict(path=str(log),device=st.st_dev,inode=st.st_ino,offset=st.st_size,prefix_sha256=hashlib.sha256(log.read_bytes()).hexdigest())})
            subprocess.run([sys.executable,str(m.ROOT/'tools/disk_floor.py')],check=True,capture_output=True)
            with log.open('ab',buffering=0) as output:
                child=subprocess.Popen([str(exe)],stdin=subprocess.PIPE,stdout=output,stderr=output)
                try:
                    until=time.monotonic()+3
                    while b'UI_NATIVE_READY ' not in log.read_bytes() and time.monotonic()<until:time.sleep(.005)
                    row=h.ui_probe(request);actual=row['originals']['SpringBoard'];life=actual['lifetime'];request['known']={'SpringBoard':life}
                    self.assertEqual(life['pid'],child.pid);self.assertEqual(actual['image']['sha256'],image['sha256']);self.assertTrue(all(t['tracer']=='0' for t in actual['tasks']))
                    self.assertFalse(m.observed_ui_terminals({'backboardd':dict(lifetime=life,stat=Path('/proc',str(child.pid),'stat').read_text())}))
                    hidden_exe=area/'inaccessible-fixture';shutil.copyfile(exe,hidden_exe);hidden_exe.chmod(0o555)
                    hidden=subprocess.Popen([str(hidden_exe),'inaccessible'],stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                    try:
                        until=time.monotonic()+2
                        while time.monotonic()<until:
                            try:os.readlink('/proc/'+str(hidden.pid)+'/ns/pid')
                            except PermissionError:break
                            time.sleep(.005)
                        with self.assertRaises(PermissionError):os.readlink('/proc/'+str(hidden.pid)+'/ns/pid')
                        self.assertEqual(h.ui_probe(request)['originals']['SpringBoard']['lifetime'],life)
                        rejected=dict(request,fixture_image=dict(image,path=str(hidden_exe)),known={'SpringBoard':dict(life,pid=hidden.pid)})
                        with self.assertRaises(PermissionError):h.ui_probe(rejected)
                    finally:hidden.kill();hidden.wait();hidden.stdin.close()
                    until=time.monotonic()+2
                    while time.monotonic()<until:
                        row=h.ui_probe(request);operation=row['originals']['SpringBoard']['operation']
                        if operation.get('stable') and operation.get('linux_call')=='read':break
                    self.assertEqual(operation['linux_call'],'read');self.assertTrue(operation['stable']);self.assertIn('pipe:[',operation['descriptor']['object']['link'])
                    os.kill(child.pid,signal.SIGRTMIN+1);os.kill(child.pid,signal.SIGTRAP);child.stdin.write(b'x');child.stdin.flush()
                    until=time.monotonic()+2
                    while b'UI_NATIVE_SIGNALS 1 1' not in log.read_bytes() and time.monotonic()<until:time.sleep(.005)
                    self.assertIn(b'UI_NATIVE_SIGNALS 1 1',log.read_bytes());self.assertNotIn('old diagnostic',bytes.fromhex(h.ui_probe(request)['logs']['com.apple.SpringBoard.stderr.log']['raw_hex']).decode())
                    with self.assertRaises(ValueError):h.ui_retire_parent(dict(life,pid=6831),baseline,image)
                    with self.assertRaises(ValueError):h.ui_retire_parent(dict(life,birth='0'),baseline,image)
                    retired=h.ui_retire_parent(life,baseline,image);self.assertEqual(retired['signal'],'SIGSTOP')
                    until=time.monotonic()+2
                    while Path('/proc',str(child.pid),'stat').read_text().rsplit(')',1)[1].split()[0]!='T' and time.monotonic()<until:time.sleep(.005)
                    self.assertIn('TracerPid:\t0',Path('/proc',str(child.pid),'status').read_text());os.kill(child.pid,signal.SIGCONT)
                    observer=m.OriginalUIStartup.__new__(m.OriginalUIStartup);observer.request=request;observer.viewer=None;observer.frame=None;observer.known={'SpringBoard':life};observer.last=None;observer.frames=[];observer.retired=False;observer.first_failure=None;observer.index=0
                    timing=dict(deadline=time.monotonic()+1.4,old_checkpoint=time.monotonic()+.1)
                    with patch.object(m,'E',area),patch.object(m.owner,'E',area),patch.object(m,'D',[]):
                        result=observer.finish(timing)
                    self.assertFalse(result['ended_on_evidence']);self.assertFalse(result['input_generated']);self.assertTrue((area/'old-240-checkpoint.json').exists());self.assertLessEqual(result['finished'],timing['deadline'])
                    # Same real native lifetime, incremental bounded log cursors,
                    # and both old checkpoints under the new completion deadline.
                    observer.completion=True;observer.png=area/'unused.png';observer.log_buffers={};observer.retained_sequences=set()
                    observer.log_hashes={name:hashlib.sha256(Path(logrow['path']).read_bytes()[:logrow['offset']]) for name,logrow in request['logs'].items()}
                    timing=dict(deadline=time.monotonic()+2.,old_checkpoint=time.monotonic()+.1,progress_checkpoint=time.monotonic()+.2)
                    with patch.object(m,'E',area),patch.object(m.owner,'E',area),patch.object(m,'D',[]):
                        continued=observer.finish(timing)
                    self.assertTrue((area/'old-660-checkpoint.json').exists());self.assertFalse(continued['ended_on_evidence']);self.assertEqual(continued['originals']['SpringBoard'],life)
                    self.assertLessEqual(continued['finished'],timing['deadline'])

                    bad=dict(request);bad['known']={'SpringBoard':dict(life,birth='0')}
                    with self.assertRaises(ValueError):h.ui_probe(bad)
                    child.stdin.write(b'f');child.stdin.flush();until=time.monotonic()+2
                    while Path('/proc',str(child.pid),'stat').read_text().rsplit(')',1)[1].split()[0]!='Z' and time.monotonic()<until:time.sleep(.005)
                    waitinfo=os.waitid(os.P_PID,child.pid,os.WEXITED|os.WNOWAIT|os.WNOHANG);self.assertIsNotNone(waitinfo);self.assertEqual(waitinfo.si_status,signal.SIGSEGV)
                    terminal=h.ui_probe(request)['terminal']['SpringBoard'];self.assertIsNone(terminal['signal']);self.assertIsNone(terminal['exit_status']);self.assertIn('access-redacted',terminal['wait_status_scope'])
                    self.assertIn('SpringBoard',m.observed_ui_terminals({'SpringBoard':terminal}))
                    child.wait(timeout=2);self.assertEqual(child.returncode,-signal.SIGSEGV)
                    self.assertFalse(Path('/proc',str(child.pid)).exists());self.assertIn('SpringBoard',m.observed_ui_terminals({'SpringBoard':dict(lifetime=life,stat=None)}))
                    (area/'native-ui-result.json').write_text(json.dumps(dict(authenticated=actual,operation=operation,retired=retired,deadline=result,terminal=terminal,parent_wait_exit=child.returncode)))
                finally:
                    if child.poll() is None:child.kill()
                    child.wait();child.stdin.close()
                    target=os.environ.get('HID_QUALIFICATION_EVIDENCE')
                    if target:shutil.copytree(area,Path(target)/area.name)

    def test_actual_qt_frame_payload_and_paint_join_wrong_source_and_fixture_refusal(self):
        import tempfile,subprocess,socket,struct,os,time,json,hashlib,shutil
        import observe_display_backboardd_hid as h
        root=Path('/mnt/DATA/xsim-linux-cache/display-backboardd-hid-container-deadline-20261030-r24')
        with tempfile.TemporaryDirectory(dir=root,prefix='ui-frame-') as d:
            area=Path(d);sock=m.B/(area.name+'-f');report=area/'frame.json';xerr=(area/'xvfb.stderr').open('w');xv=subprocess.Popen(['Xvfb','-displayfd','1','-screen','0','800x1000x24','-nolisten','tcp'],stdout=subprocess.PIPE,stderr=xerr,text=True);display=':'+xv.stdout.readline().strip();verr=(area/'viewer.stderr').open('w')
            subprocess.run([sys.executable,str(m.ROOT/'tools/disk_floor.py')],check=True,capture_output=True)
            viewer=subprocess.Popen([str(m.HAND/'xsim-display'),'--socket',str(sock),'--report',str(report),'--timeout','15','--save-frame',str(area/'current.png')],stdout=verr,stderr=verr,env=dict(os.environ,DISPLAY=display,QT_QPA_PLATFORM='xcb'))
            try:
                until=time.monotonic()+3
                while not sock.exists() and time.monotonic()<until:time.sleep(.005)
                # This authored fixture tests the actual transport/paint join;
                # it is tagged fixture throughout and can never prove Apple output.
                from unittest.mock import patch
                with patch.object(m,'E',area),patch.object(m.owner,'E',area):
                    preflight=m.OriginalUIStartup({},viewer,sock)
                    self.assertFalse(preflight.known);self.assertEqual(preflight.request['host_pins']['sfb']['sha256'],m.sha(m.B/'display-hid-touch-property-host-handoff-20261024-sol-r1/sfb-listener'))
                pixels=bytes((1,2,3,255))*256
                with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as peer:
                    peer.connect(str(sock));time.sleep(.15);peer.sendall(struct.pack('<IIIIQIIIIQ',0x46535358,1,48,0,1,16,16,64,0x42475241,len(pixels))+pixels)
                    until=time.monotonic()+3
                    while (not report.exists() or 'painter_end=1 stale=0 diagnostic=0' not in (area/'viewer.stderr').read_text()) and time.monotonic()<until:time.sleep(.005)
                    r=json.loads(report.read_text());self.assertEqual(r['payload_sha256'],hashlib.sha256(pixels).hexdigest());qt=(area/'viewer.stderr').read_text()
                    source=dict(lifetime=dict(nspid=['100']),image=dict(sha256='native-fixture'),fixture=True);host=dict(lifetime=dict(nspid=['200']),image=dict(sha256='native-fixture'),fixture=True)
                    trace=f"SFB frame provenance: host_pid=200 transport_sequence=1 audit_available=1 audit_pid=100 audit_generation=9 transfer_result=0 payload_sha256={r['payload_sha256']}\n"
                    joined=h.ui_frame_origin(trace,qt,r,{'SpringBoard':source},host);self.assertIsNotNone(joined);self.assertFalse(joined['genuine_apple_output'])
                    with self.assertRaises(ValueError):h.ui_frame_origin(trace.replace('audit_pid=100','audit_pid=101'),qt,r,{'SpringBoard':source},host)
                    with self.assertRaises(ValueError):h.ui_frame_origin(trace,qt,dict(r,diagnostic=True),{'SpringBoard':source},host)
                    self.assertIsNone(h.ui_frame_origin(trace.replace(r['payload_sha256'],'0'*64),qt,r,{'SpringBoard':source},host))
                    self.assertIsNone(h.ui_frame_origin(trace,'',r,{'SpringBoard':source},host))
                    first_png=(area/'current.png').read_bytes();first=m.retain_ui_frame(joined,first_png,area/'retained')
                    self.assertEqual(Path(first['png']['path']).read_bytes(),first_png)
                    self.assertFalse(Path(first['png']['path']).stat().st_mode&0o222)
                    with self.assertRaises(FileExistsError):m.retain_ui_frame(joined,first_png,area/'retained')
                    with self.assertRaises(ValueError):m.retain_ui_frame(dict(joined,qt_report=dict(r,rgba_sha256='0'*64)),first_png,area/'refused')
                    time.sleep(.15);changed=bytes((8,9,10,255))*256
                    peer.sendall(struct.pack('<IIIIQIIIIQ',0x46535358,1,48,0,2,16,16,64,0x42475241,len(changed))+changed)
                    until=time.monotonic()+3
                    while time.monotonic()<until:
                        try:second_report=json.loads(report.read_text())
                        except json.JSONDecodeError:continue
                        if str(second_report.get('sequence'))=='2' and 'Qt paint observation: sequence=2' in (area/'viewer.stderr').read_text():break
                        time.sleep(.005)
                    second_trace=trace.replace('transport_sequence=1','transport_sequence=2').replace(r['payload_sha256'],second_report['payload_sha256'])
                    second=h.ui_frame_origin(second_trace,(area/'viewer.stderr').read_text(),second_report,{'SpringBoard':source},host)
                    self.assertIsNotNone(second);self.assertNotEqual(second_report['rgba_sha256'],r['rgba_sha256'])
                    second=m.retain_ui_frame(second,(area/'current.png').read_bytes(),area/'retained')
                    self.assertEqual(Path(first['png']['path']).read_bytes(),first_png);self.assertNotEqual(first['png']['path'],second['png']['path'])
                    self.assertIsNone(h.ui_frame_origin(second_trace,(area/'viewer.stderr').read_text().replace('stale=0','stale=1'),second_report,{'SpringBoard':source},host))
                    self.assertIsNone(h.ui_frame_origin(second_trace,(area/'viewer.stderr').read_text().replace('painter_end=1','painter_end=0'),second_report,{'SpringBoard':source},host))
                    (area/'native-frame-result.json').write_text(json.dumps(dict(first=first,transition=second,scope='actual Qt native transport fixture only; pixel change never labels Home Screen')))

            finally:
                for proc in (viewer,xv):
                    if proc.poll() is None:proc.terminate()
                    proc.wait(timeout=3)
                verr.close();xerr.close();xv.stdout.close();sock.unlink(missing_ok=True);target=os.environ.get('HID_QUALIFICATION_EVIDENCE')
                if target:shutil.copytree(area,Path(target)/area.name)

    def test_mode_refuses_intermediate_input_and_preserves_original_job_semantics(self):
        import plistlib
        from unittest.mock import patch
        for flag in ('--dispatch-completion','--startup-operation','--startup-verifier'):
            with patch.object(sys,'argv',['verify','--ui-startup','--attempt','1',flag]),patch.object(m.subprocess,'Popen') as launch:
                with self.assertRaises(SystemExit):m.main()
                launch.assert_not_called()
        for name in ('SpringBoard','backboardd'):
            job=plistlib.loads((m.C/'jobs'/('com.apple.'+name+'.plist')).read_bytes())
            self.assertTrue(job['RunAtLoad']);self.assertTrue(job['KeepAlive']);self.assertTrue(job['RootedSimulatorPath'])
            self.assertTrue(job['ProgramArguments'][0].startswith(m.g(m.O)) if 'ProgramArguments' in job else job['Program'].startswith(m.g(m.O)))


VERIFIER_NATIVE_FIXTURE=r"""
#define _GNU_SOURCE
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <signal.h>
#include <unistd.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
static char *finish,*mode;static long limit;static int rt,tr,once;
struct sigreq{int64_t start;uintptr_t blob;size_t size;};
void signal_handler(int n){if(n==SIGTRAP)tr++;else rt++;}
__attribute__((noinline)) long native_read(void *ctx,void *buf,int n,int64_t off){
 if(off<limit){
  if(!strcmp(mode,"pending"))while(access(finish,F_OK))usleep(1000);
  if(!strcmp(mode,"fault"))raise(SIGSEGV);
  if(!strcmp(mode,"signals")&&!once++){raise(SIGRTMIN+1);raise(SIGTRAP);}
 }
 return pread((int)(intptr_t)ctx,buf,n,off);
}
int main(int argc,char **argv){
 prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);setbuf(stdout,0);
 signal(SIGRTMIN+1,signal_handler);signal(SIGTRAP,signal_handler);
 finish=argv[4];mode=argv[5];limit=atol(argv[6]);
 int p=open(argv[1],O_RDONLY);struct stat st;fstat(p,&st);
 void *mem=mmap((void*)0x2cc000,65536,PROT_READ|PROT_EXEC,MAP_PRIVATE|MAP_FIXED_NOREPLACE,p,0);
 if(mem==MAP_FAILED){perror("mmap payload");return 2;}close(p);
 int fd=open(argv[2],O_RDONLY);fstat(fd,&st);struct sigreq sig={0,(uintptr_t)limit,(size_t)st.st_size-limit};
 printf("READY %d FD %d\n",getpid(),fd);
 while(access(argv[3],F_OK))usleep(1000);
 long (*verify)(void*,void*,struct sigreq*)=(void*)0x2cc9c0;
 long result=verify(native_read,(void*)(intptr_t)fd,&sig);
 printf("RESULT %ld COVERED %ld SIGNALS %d %d\n",result,(long)sig.start,rt,tr);
 while(1)pause();
}
"""

class OptimizedVerifier(unittest.TestCase):
    def test_real_exact_payload_entry_adoption_return_pending_and_refusals(self):
        import tempfile,subprocess,time,os,json,hashlib,struct,shutil
        import observe_display_backboardd_hid as h
        root=Path('/mnt/DATA/xsim-linux-cache/display-backboardd-hid-container-deadline-20261030-r24')
        # A pathname containing r-x must never substitute for mapping permissions.
        with tempfile.TemporaryDirectory(dir=root,prefix='optimized-r-x-verifier-') as d:
            area=Path(d);src=area/'fixture.c';exe=area/'fixture';payload=area/'payload.bin';src.write_text(VERIFIER_NATIVE_FIXTURE)
            accepted=Path('/mnt/DATA/xsim-linux-cache/coordinator-hid-r43-static-analysis-20261030/payload.bin').read_bytes()
            self.assertEqual(hashlib.sha256(accepted).hexdigest(),h.VERIFIER_PAYLOAD_SHA);payload.write_bytes(accepted);payload.chmod(0o444)
            subprocess.run(['cc','-O2','-g','-no-pie','-o',str(exe),str(src)],check=True,capture_output=True);exe.chmod(0o555)
            digest=hashlib.sha256(exe.read_bytes()).hexdigest();nm=subprocess.check_output(['nm','-n',str(exe)],text=True);callback=int(next(l.split()[0] for l in nm.splitlines() if l.endswith(' native_read')),16)
            fixture=dict(path=str(exe),sha256=digest,payload=str(payload),callback=callback,deadline_stop=True)
            image_data=bytes(i%251 for i in range(8192));hashes=b''.join(hashlib.sha256(image_data[i:i+4096]).digest() for i in range(0,len(image_data),4096))
            directory=bytearray(80+len(hashes));struct.pack_into('>9I',directory,0,0xfade0c02,len(directory),0x20400,0,80,64,0,len(hashes)//32,len(image_data));struct.pack_into('4B',directory,36,32,2,0,12);directory[64:72]=b'fixture\0';directory[80:]=hashes
            blob=struct.pack('>5I',0xfade0cc0,20+len(directory),1,0,20)+directory
            datafile=area/'signed-native-input';datafile.write_bytes(image_data+blob);datafile.chmod(0o444)
            (area/'pins.json').write_text(json.dumps(dict(fixture=fixture,source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),input_sha256=hashlib.sha256(datafile.read_bytes()).hexdigest(),payload_sha256=h.VERIFIER_PAYLOAD_SHA)))
            try:
                for label in ('entry','adopt-hash','adopt-ret','signals','pending','fault','wrong-layout','wrong-site','wrong-callback'):
                    case=area/label;case.mkdir();start=case/'start';finish=case/'finish'
                    subprocess.run([sys.executable,str(m.ROOT/'tools/disk_floor.py')],check=True,capture_output=True)
                    before=time.monotonic();floor=int(float(Path('/proc/uptime').read_text().split()[0])*os.sysconf('SC_CLK_TCK'));time.sleep(.02)
                    out=(case/'fixture.stdout').open('w');proc=subprocess.Popen([str(exe),str(payload),str(datafile),str(start),str(finish),label,str(len(image_data))],stdout=out,stderr=out)
                    try:
                        until=time.monotonic()+5
                        while 'READY' not in (case/'fixture.stdout').read_text() and time.monotonic()<until:time.sleep(.005)
                        self.assertIn('READY',(case/'fixture.stdout').read_text());life=h.process_lifetime(proc.pid)
                        context=startup_fixture_context(case,label,floor,life['namespace']);context['baseline']['monotonic']=before
                        selected=dict(fixture)
                        if label=='adopt-hash':selected['adopt_hash']=True
                        if label=='adopt-ret':selected['adopt_ret']=True
                        if label=='wrong-layout':selected['frame_allocation']=0x250
                        if label=='wrong-site':selected['entry_offset']=0x331
                        if label=='wrong-callback':selected['callback']+=1
                        started=[]
                        def advance(ev,debugger):
                            raw=ev/'raw.stdout'
                            if not started and raw.exists() and 'SELECTED_ARMED ' in raw.read_text():started.append(True);start.touch()
                        log=case/'input.log';log.write_text('Continuous Indigo registration listener ready\n');st=log.stat();absence=dict(log=str(log),before=dict(device=st.st_dev,inode=st.st_ino,offset=0))
                        kwargs=dict(deadline=time.monotonic()+8,evidence=case/'capture',startup_context=context,selected=True,selected_fixture=selected,verifier=True,absence=absence,on_stream=advance)
                        if label in ('fault','wrong-layout','wrong-site','wrong-callback'):
                            with self.assertRaises(RuntimeError):h.post_marker_snapshot(None,label,life,str(exe),digest,**kwargs)
                            raw=(case/'capture/raw.stdout').read_text()
                            if label=='fault':self.assertIn('"signo": 11',raw)
                            if label in ('wrong-layout','wrong-site'):self.assertNotIn('SELECTED_ARMED ',raw);self.assertFalse(start.exists())
                        else:
                            result=h.post_marker_snapshot(None,label,life,str(exe),digest,**kwargs);raw=result['stdout']
                            inv=next(json.loads(l.split(' ',1)[1]) for l in raw.splitlines() if l.startswith('VERIFIER_CALL '))
                            self.assertEqual(inv['input']['descriptor']['object']['link'],str(datafile));self.assertEqual(inv['input']['signature']['file_start'],0)
                            self.assertEqual(inv['entry_observed'],label not in ('adopt-hash','adopt-ret'))
                            self.assertEqual(inv['input']['metadata']['size'],len(image_data)+len(blob))
                            if label=='pending':self.assertIn('VERIFIER_PENDING ',raw);self.assertNotIn('VERIFIER_RETURN ',raw)
                            else:
                                self.assertIn('VERIFIER_RET ',raw);self.assertIn('VERIFIER_RETURN ',raw)
                                event=next(json.loads(l.split(' ',1)[1]) for l in raw.splitlines() if l.startswith('VERIFIER_RETURN '));self.assertEqual(event['registers']['rax'],0);self.assertEqual(int.from_bytes(bytes.fromhex(event['covered_hex']),'little'),len(image_data))
                                until=time.monotonic()+1
                                while 'RESULT' not in (case/'fixture.stdout').read_text() and time.monotonic()<until:time.sleep(.005)
                                if label=='signals':self.assertIn('SIGNALS 1 1',(case/'fixture.stdout').read_text());self.assertIn('"signo": 5',raw)
                            for task in Path('/proc',str(proc.pid),'task').iterdir():self.assertIn('TracerPid:\t0',(task/'status').read_text())
                    finally:
                        if proc.poll() is None:proc.kill()
                        proc.wait(timeout=5);out.close()
            finally:
                if os.environ.get('HID_QUALIFICATION_EVIDENCE'):shutil.copytree(area,Path(os.environ['HID_QUALIFICATION_EVIDENCE'])/area.name)
