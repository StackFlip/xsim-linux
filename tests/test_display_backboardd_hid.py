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
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/display-backboardd-hid-container-deadline-20261030-r24') as d:
            p=Path(d);src=p/'fixture.c';exe=p/'fixture';log=p/'log';release=p/'release'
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
