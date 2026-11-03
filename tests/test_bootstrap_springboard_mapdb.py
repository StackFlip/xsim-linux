"""Qualify bootstrap UI staging and the reused read-only mapdb observer."""
import hashlib
import json
from pathlib import Path
import plistlib
import tempfile
import unittest
from unittest.mock import patch

from tools import measure_bootstrap_springboard_mapdb as controller
from tools.prepare_simulator_bootstrap import regenerate_springboard_service, TOOL_MARKER
from tests import test_bootstrap_diagnostic_mode as signals


class SpringBoardMapdbTests(unittest.TestCase):
    def test_original_ui_policy_and_existing_composition_are_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); old=root/'old'; old.mkdir()
            runtime=root/'runtime'; jobs=runtime/'System/Library/LaunchDaemons'; jobs.mkdir(parents=True)
            original=dict(Label='com.apple.SpringBoard', ProgramArguments=['/System/Library/CoreServices/SpringBoard.app/SpringBoard'],
                MachServices={'PurpleSystemAppPort':{'ResetAtClose':True}}, UserName='mobile',
                KeepAlive=True, RunAtLoad=True, EmbeddedHomeScreen=True, EnableTransactions=False,
                EnvironmentVariables={'CA_ASSERT_MAIN_THREAD_TRANSACTIONS':'1'})
            source=jobs/'com.apple.SpringBoard.plist'; raw=plistlib.dumps(original); source.write_bytes(raw)
            inputs={'environment.json':json.dumps({'HOME':'/data','SIMULATOR_ROOT':'/runtime'}).encode(),
                    'launchd_bootstrap.plist':b'unchanged bootstrap paths', 'jobs/com.apple.lsd.plist':b'unchanged lsd'}
            for name,data in inputs.items():
                p=old/name;p.parent.mkdir(exist_ok=True);p.write_bytes(data);p.chmod(0o444)
            manifest=dict(tool=TOOL_MARKER,runtime_root=str(runtime),darwin_runtime_root='/overlay',
                source_files=[],receiving_selection={'labels':['com.apple.lsd']},
                exception_logging={'log_directory':'/logs','labels':['com.apple.lsd']},
                generated_files={n:hashlib.sha256(b).hexdigest() for n,b in inputs.items()})
            (old/'manifest.json').write_text(json.dumps(manifest));(old/'manifest.json').chmod(0o444)
            result=regenerate_springboard_service(old,root/'new')
            actual=plistlib.loads((root/'new/jobs/com.apple.SpringBoard.plist').read_bytes())
            changed={'ProgramArguments','EnvironmentVariables','RootedSimulatorPath','StandardOutPath','StandardErrorPath'}
            self.assertEqual({k:v for k,v in actual.items() if k not in changed},
                             {k:v for k,v in original.items() if k not in changed})
            self.assertEqual(actual['ProgramArguments'],['/overlay/System/Library/CoreServices/SpringBoard.app/SpringBoard'])
            self.assertEqual(actual['EnvironmentVariables']['SIMULATOR_ROOT'],'/runtime')
            self.assertNotIn('OS_ACTIVITY_DT_MODE',actual['EnvironmentVariables'])
            for name,data in inputs.items():self.assertEqual((root/'new'/name).read_bytes(),data)
            self.assertEqual(source.read_bytes(),raw)
            self.assertEqual(result['receiving_selection']['labels'],['com.apple.lsd','com.apple.SpringBoard'])
            with self.assertRaisesRegex(ValueError,'already staged'):
                regenerate_springboard_service(root/'new',root/'another')

    def test_observer_rotation_keeps_four_hardware_sites(self):
        sequences={
            'springboard':['copy_store','sync','serialized','lookup','lookup_request','pipe',
                'lookup_mach','lookup_mach_return','pipe_return','lookup_api_return','endpoint_return',
                'send','sent','receive','received','xpc_return','foundation_error','completion'],
            'lsd':['wire_receive','listener','listener_return','read_request','reply_bridge',
                   'server_completion','handler_return','reply_wire','reply_sent']}
        for role,sequence in sequences.items():
            cfg=controller.configuration(dict(pid=1,start='2'),role)
            active=set(cfg['initial'])
            for name in sequence:
                with self.subTest(role=role,stage=name):
                    self.assertIn(name,active)
                    spec=cfg['stages'][name]
                    if spec.get('once',True):active.remove(name)
                    active.difference_update(spec.get('remove',[]))
                    active.update(spec.get('add',[]));active.update(spec.get('static_add',[]))
                    self.assertLessEqual(len(active),4)

    def test_reused_renderer_passes_rt_trap_fault_periodic_and_live_detach(self):
        with patch.object(signals,'controller',controller),patch.object(signals,'render',controller.render):
            for method in ('test_engine_passes_rt_trap_fault_and_detaches',
                           'test_periodic_samples_before_fault',
                           'test_stop_request_detaches_and_preserves_later_fault'):
                with self.subTest(method=method):getattr(signals.DiagnosticModeTests(),method)()

    def test_inflight_timer_interrupt_during_final_detach_keeps_receipt(self):
        # Reproduce the full-suite failure at its actual seam: a timer SIGINT
        # arriving after a fault, during GDB cleanup. No wall-clock race needed.
        from tests import test_lsd_registration_observer as engine
        def interrupt_at_detach(cfg):
            script = controller.render(cfg)
            needle = "state['detach']=gdb.execute('detach',to_string=True)"
            self.assertIn(needle, script)
            return script.replace(needle, needle + "; os.kill(os.getpid(),signal.SIGINT)")
        with patch.object(engine, 'render', interrupt_at_detach):
            engine.RegistrationObserverTests().capture('fault')

    def test_timer_thread_never_handles_gdb_interrupt(self):
        # Force the real process-directed signal race onto the sending worker.
        # GDB's SIGINT handler requires its main thread; the timer must block it.
        base = controller.render
        def worker_interrupt(cfg):
            return base(cfg).replace("    while not profile_stop.wait(CONFIG.get('sample_interval',2)):",
                "    signal.pthread_kill(threading.get_ident(),signal.SIGINT)\n    while not profile_stop.wait(CONFIG.get('sample_interval',2)):")
        with patch.object(signals, 'controller', controller), patch.object(controller, 'render', worker_interrupt):
            signals.DiagnosticModeTests().test_periodic_samples_before_fault()

    def test_timer_ticks_during_slow_snapshot_preserve_the_fault(self):
        from tests import test_lsd_registration_observer as engine
        base=controller.render
        def slow(cfg):
            cfg['sample_interval']=.02
            return base(cfg).replace('    begin=time.time(); rows=[]',
                '    time.sleep(.12)\n    begin=time.time(); rows=[]')
        source=engine.SOURCE.replace('*(volatile int*)0=1;', 'usleep(1200000); *(volatile int*)0=1;')
        with patch.object(engine,'SOURCE',source),patch.object(engine,'render',slow):
            engine.RegistrationObserverTests().capture('fault')

    def test_fatal_trap_keeps_the_final_receipt(self):
        import shutil, signal, subprocess, time
        from tests import test_lsd_registration_observer as engine
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            source=engine.SOURCE.replace('*(volatile int*)0=1;',
                'signal(SIGTRAP,SIG_DFL); raise(SIGTRAP);')
            (d/'fixture.c').write_text(source)
            subprocess.run(['cc','-static','-O0','-o',str(d/'fixture'),str(d/'fixture.c')],check=True)
            cfg=dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),
                text_vm=0x400000,fat_offset=0,initial=[],stages={},release_path=str(d/'go'),
                sample_interval=.05,profile_seconds=5)
            (d/'observer.gdb').write_text(controller.render(cfg))
            child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go'),'fault'],stdout=subprocess.PIPE)
            try:
                end=time.monotonic()+5
                while not (d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
                result=subprocess.run([shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),
                    '-x',str(d/'observer.gdb')],capture_output=True,text=True,timeout=10)
                rows=[json.loads(l.split(' ',1)[1]) for l in result.stdout.splitlines()
                      if l.startswith('XSIM_REGISTRATION_RESULT ')]
                self.assertEqual(len(rows),1,result.stdout+result.stderr)
                self.assertEqual(result.returncode,0,result.stderr)
                child.communicate(timeout=3)
                self.assertEqual(child.returncode,-signal.SIGTRAP)
            finally:
                if child.poll() is None:child.kill();child.wait()

    def test_cancel_before_discovery_does_not_attach(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);(out/'observer-stop-request.json').write_text('{}')
            with patch.object(controller.c,'OUT',out),patch.object(controller.c,'census') as census:
                with self.assertRaises(RuntimeError):controller.capture(out)
                census.assert_not_called()
            self.assertEqual(len(json.loads((out/'dual-observer.json').read_text())['errors']),2)
            self.assertFalse(list(out.glob('*.gdb')))


if __name__=='__main__':unittest.main()
