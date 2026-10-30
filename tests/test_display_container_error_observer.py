"""Run the exact reused renderer through real signal/trap/fault qualification."""
import unittest
from unittest.mock import patch
from tools import observe_display_container_error as observer
from tests import test_lsd_registration_observer as fixture

class DisplayContainerErrorTests(fixture.RegistrationObserverTests):
    def setUp(self):
        self.renderer=patch('tests.test_lsd_registration_observer.render',observer.render)
        self.renderer.start();self.addCleanup(self.renderer.stop)

    def test_capture_has_no_inferior_calls_or_software_breakpoints(self):
        text=observer.render(dict())
        self.assertIn('BP_HARDWARE_BREAKPOINT',text)
        self.assertNotIn('gdb.execute("call ',text)
        self.assertIn('SIG35',text)

    def test_authentication_dependency_is_the_checked_site_helper(self):
        from tools.observer_mapped_image import checked_image_site
        self.assertTrue(callable(checked_image_site))

    def test_controller_reaps_debugger_and_preserves_synthetic_fault(self):
        import hashlib,json,subprocess,tempfile,time
        from pathlib import Path
        from tests.test_lsd_registration_observer import SOURCE
        from tools.run_display_owned_server import identity
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/r53-fixtures') as tmp:
            d=Path(tmp);(d/'fixture.c').write_text(SOURCE)
            subprocess.run(['cc','-static','-g','-O0',str(d/'fixture.c'),'-o',str(d/'fixture')],check=True,capture_output=True)
            symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(l.split())==3}
            c=dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=['path'],stages=dict(path=dict(vm=symbols['fixture_path'],once=False,capture=dict(path='string(rdx)'))),release_path=str(d/'go'))
            child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go'),'fault'],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                deadline=time.monotonic()+5
                while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
                import sys
                code='import json,sys;sys.path.insert(0,sys.argv[5]);from tools import observe_display_container_error as o;o.config=lambda *args:json.loads(sys.argv[4]);o.attach(int(sys.argv[1]),sys.argv[2],10,sys.argv[3])'
                run=subprocess.run([sys.executable,'-c',code,str(child.pid),str(d),identity(child.pid)['birth'],json.dumps(c),str(Path(observer.__file__).parent)],capture_output=True,text=True,timeout=20)
                self.assertEqual(run.returncode,0,run.stdout+run.stderr)
                child.communicate(timeout=3);self.assertEqual(child.returncode,-11)
                row=json.loads((d/'command.json').read_text());self.assertTrue(row['echild'])
                result=(d/'gdb.stdout').read_text();self.assertIn('fault_delivery',result);self.assertIn('"error": null',result)
            finally:
                if child.poll() is None:child.kill()
                child.wait()

    def test_every_capture_image_must_be_mapped_before_attach(self):
        c=dict(image='/main',images=dict(native=dict(image='/native')))
        self.assertFalse(observer.dependencies_mapped(c,'/main'))
        main='1000-2000 r-xp 00000000 00:01 1 /main\n'
        native='3000-4000 r-xp 00000000 00:01 2 /native\n'
        self.assertTrue(observer.dependencies_mapped(c,main+native))
        self.assertFalse(observer.dependencies_mapped(c,main+native.replace('r-xp','r--p')))
        self.assertFalse(observer.dependencies_mapped(c,main+native.replace('/native','/native-other')))
        self.assertFalse(observer.dependencies_mapped(c,main+native.replace('/native','/native (deleted)')))

    def test_pending_callers_are_captured_before_detach(self):
        script=observer.render({})
        self.assertLess(script.index('thread apply all bt 24'),script.index("gdb.execute('detach'"))

    def test_successful_system_result_arms_continuation_with_four_sites(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            image=Path(tmp)/'System/Library/Frameworks/CoreServices.framework/CoreServices'
            image.parent.mkdir(parents=True);image.write_bytes(b'fixture')
            xpc=Path(tmp)/'usr/lib/system/libxpc.dylib';xpc.parent.mkdir(parents=True);xpc.write_bytes(b'xpc')
            cf=Path(tmp)/'System/Library/Frameworks/CoreFoundation.framework/CoreFoundation';cf.parent.mkdir(parents=True);cf.write_bytes(b'cf')
            c=observer.config('lsd',Path(tmp))
        active=set(c['initial'])
        for role in ['result','url_constructed','system_caller','directory_request','directory_result','prefs_create','prefs_sync','prefs_serialized','prefs_lookup','prefs_lookup_return','prefs_return']:
            spec=c['stages'][role]
            self.assertIn(role,active)
            active.difference_update(spec.get('remove',[]));
            if spec.get('once',True): active.discard(role)
            active.update(spec.get('static_add',[])+spec.get('add',[]))
            self.assertLessEqual(len(active),4)
        self.assertEqual(c['stages']['result']['vm'],0xc0f9e)
        self.assertEqual(c['stages']['user_query']['vm'],0xc166b)

    def test_preferences_consumer_continuation_stays_within_four_sites(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            for name in ('System/Library/Frameworks/CoreServices.framework/CoreServices','usr/lib/system/libxpc.dylib',
                         'System/Library/Frameworks/CoreFoundation.framework/CoreFoundation'):
                p=Path(tmp)/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'fixture')
            c=observer.config('lsd',Path(tmp))
        s=c['stages']
        # Original CoreFoundation x86_64 sites, recorded in static-inspection.json.
        self.assertEqual({k:s[k]['vm'] for k in ('list_reply','plist_reply','shm_open_return','shmem_return','entry_store','shmem_failed','generation_read','generation_return')},
                         dict(list_reply=0x163f89,plist_reply=0x1b3352,shm_open_return=0x1ca32a,shmem_return=0x1b3534,
                              entry_store=0x1b355e,shmem_failed=0x1b383b,generation_read=0x164749,generation_return=0x1c5289))
        self.assertTrue(all(s[k]['image']=='cf' for k in ('list_reply','plist_reply','generation_return')))
        self.assertEqual(s['consumer_return']['static_add'],['after_log']);self.assertFalse(s['consumer_return']['once'])
        self.assertTrue(s['after_log']['finish'])
        self.assertEqual(s['directory_request']['vm'],0x170143)
        self.assertEqual(s['directory_result']['vm'],0x170149)
        self.assertEqual(s['after_log']['vm'],0x1701bf)
        self.assertEqual(s['generation_return']['next_address'],'first_return_in(rbp)')
        # Includes a source whose agent mapping was cached before this reply.
        for opened in (True,False):
            for outcome in ('entry_store','shmem_failed'):
                active={'prefs_return'}
                path=['prefs_return','list_reply','plist_reply']+(['shm_open_return'] if opened else [])
                for role in path+['shmem_return',outcome,'generation_read','generation_return','consumer_return','after_log']:
                    self.assertIn(role,active,role)
                    spec=s[role]
                    active.difference_update(spec.get('remove',[]))
                    if spec.get('once',True): active.discard(role)
                    active.update(spec.get('static_add',[])+spec.get('add',[]))
                    if 'next_stage' in spec: active.add(eval(spec['next_stage'],{'__builtins__':{}},dict(rax=int(outcome=='entry_store'))))
                    self.assertLessEqual(len(active),4,role)
                self.assertEqual(active,{'after_log'})

    def test_retained_reads_are_bounded_and_labelled(self):
        with self.assertRaises(ValueError):
            observer.render(dict(retained_reads=[['bad',1,4097]]))
        text=observer.render(dict(retained_reads=[['connection',1,320]]))
        self.assertIn('observer-owned read of retained memory; not original request entry',text)

    def test_missed_interrupt_fallback_is_bounded_and_retained(self):
        import json,os,signal,subprocess,tempfile,importlib
        send=importlib.import_module("tools.observe_display_send")
        from pathlib import Path
        from unittest.mock import Mock,call
        child=Mock(pid=4321)
        child.poll.return_value=None
        child.wait.side_effect=[subprocess.TimeoutExpired('gdb',20),
                                subprocess.TimeoutExpired('gdb',20)]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);out=root/'capture';out.mkdir();(root/'stop').touch()
            with patch('tools.run_display_owned_server.identity',return_value=dict(birth='life')), \
                 patch('tools.run_display_owned_server.enable_subreaper'), \
                 patch.object(send,'tracers',return_value={}), \
                 patch.object(observer,'dependencies_mapped',return_value=True), \
                 patch.object(observer,'render',return_value=''), \
                 patch.object(observer.subprocess,'Popen',return_value=child), \
                 patch.object(observer.os,'kill') as kill:
                with self.assertRaises(subprocess.TimeoutExpired):
                    observer.attach(os.getpid(),out,expected_birth='life',config_override={})
            self.assertEqual(child.wait.call_args_list,[call(timeout=20),call(timeout=20)])
            self.assertEqual(kill.call_args_list,[call(os.getpid(),signal.SIGSTOP),call(4321,signal.SIGINT)])
            receipt=json.loads((out/'interrupt-timeout.json').read_text())
            self.assertFalse(receipt['echild'])
            self.assertEqual(receipt['wait_owner'],os.getpid())
            self.assertEqual(len(receipt['observer_signals']),2)

    def test_cfprefsd_lookup_uses_original_entry_and_preserves_failure(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in ('usr/lib/system/libxpc.dylib','usr/sbin/cfprefsd'):
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'fixture')
            c=observer.config('cfprefsd',root)
        self.assertEqual(c['stages']['parent_lookup']['vm'],0x161ca)
        self.assertEqual(c['stages']['initializer']['vm'],0x4d0)
        self.assertEqual(c['stages']['checkin']['vm'],0x16187)
        self.assertEqual(c['stages']['parent_lookup']['capture']['bootstrap'],'rdi & 0xffffffff')
        self.assertIn('saved["parent_lookup"]',c['stages']['parent_return']['capture']['output'])
        self.assertEqual(c['initial'],['initializer','checkin'])
        self.assertEqual(c['stages']['lookup_routine']['vm'],0x32db)
        self.assertEqual(c['stages']['lookup_send']['vm'],0x237ef)
        self.assertEqual(c['stages']['lookup_receive']['vm'],0x237f4)
        self.assertEqual(c['stages']['lookup_error']['vm'],0x3319)
        self.assertEqual(c['stages']['lookup_send']['remove'],['namespace_return'])
        self.assertIn('pipe_bytes',c['stages']['lookup_routine']['capture'])
        self.assertEqual(c['stages']['namespace_return']['vm'],0x32e0)

    def test_cfprefsd_continuation_arms_after_parent_return_with_four_sites(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in ('usr/lib/system/libxpc.dylib','usr/sbin/cfprefsd'):
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'fixture')
            c=observer.config('cfprefsd',root)
        self.assertEqual(c['stages']['parent_return']['static_add'],['sfb_lookup'])
        self.assertEqual(c['stages']['sfb_lookup']['image'],'initializer')
        self.assertEqual(c['stages']['sfb_lookup']['vm'],0xac9)
        self.assertEqual(c['stages']['sfb_lookup_return']['vm'],0xace)
        self.assertEqual(c['stages']['sfb_configured']['vm'],0xbdb)
        self.assertEqual(c['stages']['initializer_completed']['vm'],0x81b)
        self.assertEqual(c['stages']['prefs_receive']['vm'],0x14f7)
        self.assertEqual(c['stages']['prefs_receive']['once'],False)
        self.assertEqual(c['stages']['prefs_reply']['vm'],0xcd56)
        self.assertEqual(c['stages']['prefs_reply']['once'],False)
        active=set(c['initial'])
        order=['initializer','parent_lookup','lookup_routine','pipe_ready','lookup_send',
               'lookup_receive','namespace_return','lookup_error','parent_return','sfb_lookup',
               'sfb_lookup_return','sfb_configured','initializer_completed']
        for role in order:
            self.assertIn(role,active,role)
            spec=c['stages'][role]
            active.difference_update(spec.get('remove',[]))
            if spec.get('once',True): active.discard(role)
            active.update(spec.get('static_add',[])+spec.get('add',[]))
            self.assertLessEqual(len(active),4,role)
        self.assertEqual(active,{'listener_init','listener_activate','prefs_receive','prefs_reply'})

class SynchronousReadyTests(unittest.TestCase):
    def test_validated_ready_precedes_fixture_release(self):
        from tools.observe_display_container_error import render
        script=render(dict(image='/fixture',sha256='0'*64,text_vm=0,fat_offset=0,initial=[],stages={}))
        self.assertLess(script.index("for name in CONFIG['initial']: add(name)"),script.index("if CONFIG.get('observer_ready_path')"))
        self.assertLess(script.index("if CONFIG.get('observer_ready_path')"),script.index("if CONFIG.get('release_path')"))
