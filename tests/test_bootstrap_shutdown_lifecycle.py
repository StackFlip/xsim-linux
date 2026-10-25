"""Qualify the receiving observer and distinguish raw signal from API success."""
import importlib.util
import copy
import json
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'tools/bootstrap_shutdown_lifecycle.py'
spec = importlib.util.spec_from_file_location('shutdown_lifecycle', SOURCE)
LIFECYCLE = importlib.util.module_from_spec(spec)
spec.loader.exec_module(LIFECYCLE)
spec = importlib.util.spec_from_file_location('lifecycle_fixture', Path(__file__).with_name('test_parent_startup_observer.py'))
FIXTURE = importlib.util.module_from_spec(spec)
spec.loader.exec_module(FIXTURE)


class BootstrapShutdownLifecycleTests(unittest.TestCase):
    def test_exact_observer_signals_trap_and_fault(self):
        with patch.object(FIXTURE, 'SOURCE', SOURCE):
            FIXTURE.ParentStartupObserverTests().qualify('fault', 'service_proc_terminate')

    def test_exact_observer_bounded_detach(self):
        with patch.object(FIXTURE, 'SOURCE', SOURCE):
            FIXTURE.ParentStartupObserverTests().qualify('bound')

    def test_raw_positive_signal_pairs_by_actual_stack_and_thread(self):
        capture = LIFECYCLE.stop.Capture(lambda address, size: b'\0' * size)
        args = dict(rdi=7, rsi=63, rdx=0, rcx=0, r8=0, r9=0, rsp=0x8000)
        capture.capture('raw_proc', args, 4)
        unpaired = capture.capture('repaired_raw_result', dict(rax=15, rsp=0x8000), 5)
        self.assertFalse(unpaired['paired'])
        row = capture.capture('repaired_raw_result', dict(rax=15, rsp=0x8000), 4)
        self.assertTrue(row['paired'])
        self.assertEqual(row['result_signed64'], 15)
        self.assertEqual(row['entry']['arguments'], {k: args[k] for k in ('rdi', 'rsi', 'rdx', 'rcx', 'r8', 'r9')})
        capture.capture('raw_proc', args, 4)
        self.assertFalse(capture.capture('repaired_raw_result', dict(rax=15, rsp=0x8008), 4)['paired'])
        self.assertEqual(LIFECYCLE.stop.transition('repaired_raw_result', {}), 'api-return')

    def test_repaired_phases_require_exact_new_client_and_backend_coverage(self):
        stop = LIFECYCLE.stop
        config = dict(pid=1, start_ticks='1', association_evidence='fixture', exec_argv=['fixture'],
                      wrapper_ready='fixture', wrapper_images={}, phases=LIFECYCLE.phases(), channel_reply=True,
                      backend_detail=True, termination_repaired=True,
                      send=dict(operation='service_proc_terminate', target_register='rdi', target_offset=0x3a0,
                                signal_output_register='rcx', return_register='rax'),
                      images={n: dict(sha256=h) for n, h in [('parent', stop.note.PARENT_SHA),
                              ('dispatch', stop.note.DISPATCH_SHA), ('provider', stop.note.PROVIDER_SHA),
                              ('kernel', stop.REPAIRED_KERNEL_SHA)]})
        stop.validate(config)
        raw_sites = [s['vm_address'] for p in config['phases'] for s in p['sites'] if s['name'] == 'repaired_raw_result']
        self.assertEqual(raw_sites, ['0xb2012'])
        config['images']['kernel']['sha256'] = stop.note.KERNEL_SHA
        with self.assertRaisesRegex(ValueError, 'paired termination image'):
            stop.validate(config)

    def test_verdict_rejects_raw_zero_wrong_wait_and_forced_cleanup(self):
        pid = 63
        event = lambda name, **kw: dict(name=name, **kw)
        rows = [event('raw_proc', service_stop=dict(arguments=dict(rdi=7,rsi=pid,rdx=0,rcx=0,r8=0,r9=0))),
                event('repaired_raw_result', service_stop=dict(paired=True,result_signed64=15)),
                event('copyout-reply',reply=dict(command=5,code=0,fflags=0x08000000,data=1)),
                event('callback',selected=True), event('api_result',service_stop=dict(result_signed32=15)),
                event('public_result',service_stop=dict(return_value=0)),
                dict(kind='return',operation='service_proc_terminate',selected=True,target=pid,result_signed32=0,signal=15,monotonic_ns=1),
                event('wait_result',service_stop=dict(paired=True,entry=dict(arguments=dict(rdi=pid)),result_signed32=pid,wait_status=15),monotonic_ns=2),
                dict(kind='terminal',tid=100,raw_status=0)]
        documents = {'capture/observation.json':dict(outcome='parent-exited',events=rows,child_authentication=dict(authentication=dict(map_files_verified=True,image_sha256='child',identity=dict(ppid=100)))),
                     'result.json':dict(observer_exit=0,host_unload_executed=True,cleanup_signals=[],observer_started_unix=2,child_after_unload=dict(status='absent or changed'),unload_start_monotonic_ns=1,unload_finished_monotonic_ns=2),
                     'config.json':dict(pid=100,start_ticks='1',provider_snapshot_sha256='provider',runtime_image_sha256='runtime'),
                     'child-config.json':dict(darwin_pid=pid,images=dict(child=dict(sha256='child'))),
                     'unload-preconditions.json':dict(parent=dict(namespace_pids=[100]))}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'observer-frozen').mkdir()
            (root/'observer-frozen/snapshot.json').write_text(json.dumps(dict(files={})))
            (root/'focused-lifecycle-final.exit').write_text(json.dumps(dict(exit_code=0,finished_unix_time=1)))
            def write(docs):
                for name, value in docs.items():
                    path=root/'attempt-1'/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(value))
            write(documents)
            self.assertTrue(LIFECYCLE.verdict(root,1)['passed'])
            for kind in ('raw-zero','wrapper-signal','wrong-wait','cleanup'):
                changed=copy.deepcopy(documents)
                events=changed['capture/observation.json']['events']
                if kind=='raw-zero':events[1]['service_stop']['result_signed64']=0
                elif kind=='wrapper-signal':events[6]['result_signed32']=15
                elif kind=='wrong-wait':events[7]['service_stop']['wait_status']=0
                else:changed['result.json']['cleanup_signals']=[dict(signal=9)]
                write(changed)
                with self.subTest(kind=kind), self.assertRaises(AssertionError):LIFECYCLE.verdict(root,1)

    def test_graph_rearms_both_termination_branches_and_waits(self):
        phases = LIFECYCLE.phases(graph=True)
        self.assertTrue(all(len(p['sites']) <= 4 for p in phases))
        by_name = {p['name']: p['sites'] for p in phases}
        sends = [s for s in by_name['wait'] if s.get('role') == 'send']
        self.assertEqual({s['name'] for s in sends}, {'terminate_call', 'forced_call'})
        self.assertTrue(all(s['next_phase'] == 'operation' for s in sends))
        self.assertEqual({s['name'] for s in by_name['wait'] if not s.get('role')}, {'wait_call', 'wait_result'})
        self.assertEqual({s['name'] for s in by_name['api-return'] if s.get('role') == 'return'}, {'terminate_result', 'forced_result'})
        with self.assertRaisesRegex(ValueError, 'graph observation requires'):
            LIFECYCLE.stop.phases(graph=True)
