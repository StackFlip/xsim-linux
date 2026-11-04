import tempfile
import unittest
from pathlib import Path
from tools.run_bootstrap_lsd_user_container import clear_marker


class MarkerRecoveryTests(unittest.TestCase):
    def test_absent_pid_is_preserved_as_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            prefix=Path(directory); marker=prefix/'.init.pid';marker.write_text('123\n')
            archive=prefix/'archive'
            result=clear_marker(prefix,archive,[])
            self.assertEqual(result['stale_pid'],123)
            self.assertEqual(archive.read_text(),'123\n')
            self.assertFalse(marker.exists())

    def test_reused_pid_refuses_even_for_unrelated_process(self):
        with tempfile.TemporaryDirectory() as directory:
            prefix=Path(directory);marker=prefix/'.init.pid';marker.write_text('123\n')
            with self.assertRaises(ValueError):clear_marker(prefix,prefix/'archive',[dict(pid=123)])
            self.assertTrue(marker.exists())

    def test_symlink_refuses(self):
        with tempfile.TemporaryDirectory() as directory:
            prefix=Path(directory);(prefix/'other').write_text('123');(prefix/'.init.pid').symlink_to('other')
            with self.assertRaises(ValueError):clear_marker(prefix,prefix/'archive',[])

    def test_activation_refusal_does_not_stop_owner(self):
        from unittest.mock import patch
        from tools import run_bootstrap_lsd_user_container as controller
        with patch.object(controller,'run',side_effect=RuntimeError('owner mismatch')) as run:
            with self.assertRaisesRegex(RuntimeError,'owner mismatch'):controller.measure()
            self.assertEqual(run.call_count,1)
            self.assertEqual(run.call_args.args[0],'owner-before-activation')

    def test_transient_strict_refusal_then_pass_precedes_activation(self):
        from unittest.mock import patch
        from tools import run_bootstrap_lsd_user_container as c
        calls=[]
        def run(label, command, *args, **kwargs):
            calls.append((label,command))
            if label=='stop-accepted':raise RuntimeError('activation boundary')
            return dict(exit_code=int(label=='owner-before-activation'), stdout=label+'.stdout')
        with patch.object(c,'run',side_effect=run), patch.object(c,'save') as save, patch.object(c.time,'sleep'):
            with self.assertRaisesRegex(RuntimeError,'activation boundary'):c.measure()
        self.assertEqual([x[0] for x in calls[:3]], ['owner-before-activation','owner-before-activation-settled1','stop-accepted'])
        self.assertEqual(calls[0][1],c.inner('inspect'))
        self.assertEqual(calls[1][1],c.inner('inspect'))
        self.assertEqual(save.call_args.args[1]['stdout'],'owner-before-activation-settled1.stdout')

    def test_permanent_or_changed_foreign_owner_never_activates(self):
        from unittest.mock import patch
        from tools import run_bootstrap_lsd_user_container as c
        for symptom in ('unexpected accepted member','changed server','foreign prefix'):
            with self.subTest(symptom=symptom):
                calls=[]
                def run(label,command,*args,**kwargs):
                    calls.append((label,command))
                    return dict(exit_code=1,stderr=symptom)
                with patch.object(c,'run',side_effect=run), patch.object(c,'save') as save, patch.object(c,'owned_state') as state, patch.object(c.time,'sleep'), patch.object(c.time,'monotonic',side_effect=[0,1,181]):
                    with self.assertRaisesRegex(RuntimeError,'did not settle'):c.measure()
                self.assertEqual([x[0] for x in calls],['owner-before-activation','owner-before-activation-settled1'])
                self.assertTrue(all(x[1]==c.inner('inspect') for x in calls))
                save.assert_not_called()
                state.assert_not_called()

    def test_candidate_failure_attempts_restoration(self):
        from unittest.mock import patch
        from tools import run_bootstrap_lsd_user_container as controller
        calls=[]
        def run(label,*args,**kwargs):
            calls.append(label)
            if label=='install-candidate':raise RuntimeError('install refused')
            return dict(exit_code=0,stdout='strict-pass.stdout')
        with patch.object(controller,'run',side_effect=run), patch.object(controller,'save'), patch.object(controller,'start') as start:
            with self.assertRaisesRegex(RuntimeError,'install refused'):controller.measure()
            self.assertEqual(calls[-4:],['stop-candidate','restore-accepted-files','archive-accepted-stopped-marker','owner-restored'])
            start.assert_called_once_with('accepted','restored')

    def test_saved_mach_arguments_decode_and_clip(self):
        import struct
        from tools.run_bootstrap_lsd_user_container import decode_wait_stack
        stack=bytearray(256);base=0x1000;fp=base+200;kernel=0x100000
        struct.pack_into('<QQ',stack,16,fp,kernel+0x68c02)
        struct.pack_into('<Q',stack,200-0x10,0x2222)
        for off,value in [(0x14,0x700420e),(0x18,0),(0x1c,16384),(0x20,0x1303),(0x24,0)]:
            struct.pack_into('<I',stack,200-off,value)
        result=decode_wait_stack(stack,base,kernel)
        self.assertEqual(result,[dict(frame=fp,message=0x2222,options=0x700420e,send_size=0,
                                      receive_size=16384,receive_name=0x1303,timeout=0)])
        self.assertEqual(decode_wait_stack(stack[:64],base,kernel),[])

    def test_only_authenticated_zombie_marker_can_be_archived(self):
        with tempfile.TemporaryDirectory() as directory:
            prefix=Path(directory);marker=prefix/'.init.pid';marker.write_text('123\n')
            process=dict(pid=123,start='55',state='Z',comm='darlingserver')
            with self.assertRaises(ValueError):clear_marker(prefix,prefix/'archive',[process],dict(pid=123,start='54'))
            process['state']='S'
            with self.assertRaises(ValueError):clear_marker(prefix,prefix/'archive',[process],dict(pid=123,start='55'))
            process['state']='Z'
            clear_marker(prefix,prefix/'archive',[process],dict(pid=123,start='55'))
            self.assertEqual((prefix/'archive').read_text(),'123\n')

    def test_shutdown_must_settle_before_installation(self):
        from unittest.mock import patch
        from tools import run_bootstrap_lsd_user_container as controller
        live=[dict(comm='mldr',state='S')];dead=[dict(comm='mldr',state='Z')]
        with patch.object(controller,'census',side_effect=[live,dead]),patch.object(controller.time,'sleep') as sleep:
            controller.wait_quiet()
            sleep.assert_called_once_with(.1)

    def test_quiescence_timeout_never_writes_or_signals(self):
        from unittest.mock import patch
        from tools import run_bootstrap_lsd_user_container as controller
        with patch.object(controller,'census',return_value=[dict(comm='mldr',state='S')]):
            with self.assertRaisesRegex(RuntimeError,'no provider write'):controller.wait_quiet(timeout=0)


class OutputBindingTests(unittest.TestCase):
    def test_inner_propagates_output_bridge_and_observer_mode(self):
        from unittest.mock import patch
        from tools import run_bootstrap_lsd_user_container as c
        with patch.object(c,'OUT',Path('/new/evidence')), patch.object(c,'POWER',Path('/retained/power.sock')), patch.object(c,'RESOURCE_IDENTIFIER',True):
            command=c.inner('inspect')
            self.assertEqual(command[-5:],['--output','/new/evidence','--power-socket','/retained/power.sock','--resource-identifier'])


class RetainedLifetimeTests(unittest.TestCase):
    def test_volume_preparation_marker_uses_exact_retained_birth(self):
        import json
        from unittest.mock import patch
        from tools import run_bootstrap_lsd_user_container as c
        with tempfile.TemporaryDirectory() as directory:
            large=Path(directory);prefix=large/'bprp';prefix.mkdir()
            (prefix/'.init.pid').write_text('123')
            receipt=large/'bootstrap-volume-preparation-20261028-r1/run1/candidate-owner.stdout'
            receipt.parent.mkdir(parents=True)
            process=dict(pid=123,start='55',state='Z',comm='darlingserver',argv=['darlingserver',str(prefix)])
            receipt.write_text(json.dumps(dict(server=[process])))
            with patch.object(c,'LARGE',large):
                result=c.candidate_marker_lifetime(large/'new/run1',large/'prepared',str(prefix))
                self.assertEqual(result,process)
            clear_marker(prefix,prefix/'archive',[process],result)
            self.assertEqual((prefix/'archive').read_text(),'123')

    def test_prior_resource_run_precedes_old_user_container_lifetime(self):
        from tools.run_bootstrap_lsd_user_container import retained_candidate_receipt
        with tempfile.TemporaryDirectory() as directory:
            large=Path(directory)
            paths=[large/'bootstrap-lsd-resource-identifier-20261028-r1/run3/candidate-owner.stdout',
                   large/'bootstrap-lsd-user-container-20261028-r1/candidate-owner.stdout']
            for path in paths:
                path.parent.mkdir(parents=True,exist_ok=True);path.write_text('{}')
            self.assertEqual(retained_candidate_receipt(large/'new/run1',large),paths[0])
            latest=large/'new/run5/candidate-owner.stdout'
            latest.parent.mkdir(parents=True);latest.write_text('{}')
            self.assertEqual(retained_candidate_receipt(large/'new/run6',large),latest)


class RuntimeStagingTests(unittest.TestCase):
    def test_foreign_prefix_refuses_before_any_mount(self):
        from unittest.mock import patch
        from tools import run_bootstrap_lsd_user_container as c
        with patch.object(c,'owned_state',return_value={'names':{'prefix':'/foreign'}}), patch.object(c.subprocess,'run') as run:
            with self.assertRaises(AssertionError): c.stage_runtime()
            run.assert_not_called()

    def test_writable_source_refuses_before_creating_target(self):
        from unittest.mock import patch
        from tools import run_bootstrap_lsd_user_container as c
        with tempfile.TemporaryDirectory() as directory:
            large=Path(directory)
            mounts='1 0 0:1 / '+str(large/'runtime26-mount')+' rw - fuse test rw'
            with patch.object(c,'LARGE',large), patch.object(c,'owned_state',return_value={'names':{'prefix':str(large/'b54p')}}), patch.object(Path,'read_text',return_value=mounts), patch.object(c.subprocess,'run') as run:
                with self.assertRaises(AssertionError): c.stage_runtime()
                self.assertFalse((large/'b54p').exists())
                run.assert_not_called()


class LiveRuntimeTests(unittest.TestCase):
    def test_reused_server_lifetime_refuses_before_mount(self):
        import json
        from unittest.mock import patch
        from tools import run_bootstrap_lsd_user_container as c
        with tempfile.TemporaryDirectory() as directory:
            out=Path(directory)
            (out/'candidate-owner.stdout').write_text(json.dumps({'server':[dict(pid=123,start='10')]}))
            with patch.object(c,'OUT',out),patch.object(c,'census',return_value=[dict(pid=123,start='11',state='S')]),patch.object(c,'owned_state',return_value={'names':{'prefix':str(c.LARGE/'b54p')}}),patch.object(c.subprocess,'run') as run:
                with self.assertRaises(AssertionError):c.live_runtime()
                run.assert_not_called()

    def test_live_stage_command_receipt_does_not_clobber_mount_receipt(self):
        from unittest.mock import patch
        from tools import run_bootstrap_lsd_user_container as c
        labels=[]
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(c,'OUT',Path(directory)),patch.object(c,'LIVE_RUNTIME',True),patch.object(c,'run',side_effect=lambda label,*a,**k:(labels.append(label) or dict(exit_code=0,stdout='strict-pass.stdout'))),patch.object(c,'start'):
                c.measure()
        self.assertIn('stage-live-runtime-command',labels)
        self.assertNotIn('live-runtime-stage',labels)


class ReceivingStateTests(unittest.TestCase):
    def test_candidate_override_never_changes_accepted_state(self):
        import json
        from unittest.mock import patch
        from tools import run_bootstrap_lsd_user_container as c
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);override=root/'new.json';override.write_text('{"new": true}')
            (root/'recovered-state.json').write_text('{"accepted": true}')
            with patch.object(c,'CANDIDATE_STATE',override),patch.object(c,'STATE',root):
                self.assertEqual(c.owned_state('candidate'),{'new':True})
                self.assertEqual(c.owned_state('accepted'),{'accepted':True})
    def test_receiving_options_propagate_to_original_controller(self):
        from unittest.mock import patch
        from tools import run_bootstrap_lsd_user_container as c
        with patch.object(c,'CANDIDATE_STATE',Path('/owned/new.json')),patch.object(c,'POST_HELPER_SECONDS',180):
            command=c.inner('inspect','candidate')
            self.assertEqual(command[-4:],['--candidate-state','/owned/new.json','--post-helper-seconds','180'])


class CandidateMarkerTests(unittest.TestCase):
    def test_measured_latest_lifetime_matches_marker_not_prepared_history(self):
        import json
        from tools.run_bootstrap_lsd_user_container import candidate_marker_lifetime
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);prefix=root/'prefix';prefix.mkdir();(prefix/'.init.pid').write_text('22')
            prepared=root/'prepared';prepared.mkdir()
            run=root/'round/run2';run.mkdir(parents=True)
            for p,pid in [(prepared,11),(run,22)]:
                (p/'candidate-owner.stdout').write_text(json.dumps({'server':[dict(pid=pid,start=str(pid),argv=['darlingserver',str(prefix)])]}))
            self.assertEqual(candidate_marker_lifetime(root/'round/run3',prepared,str(prefix))['pid'],22)
            (prefix/'.init.pid').write_text('33')
            with self.assertRaisesRegex(AssertionError,'unique measured'):candidate_marker_lifetime(root/'round/run3',prepared,str(prefix))


class ClientIdentityControlTests(unittest.TestCase):
    def test_passive_mode_propagates(self):
        from unittest.mock import patch
        from tools import run_bootstrap_lsd_user_container as c
        with patch.object(c,'CLIENT_IDENTITY_OBSERVATION',True):
            self.assertIn('--client-identity-observation',c.control_options())

    def test_prior_round_receipt_reauthenticates_marker(self):
        import json
        from unittest.mock import patch
        from tools import run_bootstrap_lsd_user_container as c
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);prefix=root/'prefix';prefix.mkdir();(prefix/'.init.pid').write_text('22')
            old=root/'bootstrap-receiving-parent-start-20261028-r1/run4';old.mkdir(parents=True)
            (old/'candidate-owner.stdout').write_text(json.dumps({'server':[dict(pid=22,start='55',argv=['darlingserver',str(prefix)])]}))
            with patch.object(c,'LARGE',root):
                self.assertEqual(c.candidate_marker_lifetime(root/'new/run2',root/'prepared',str(prefix))['start'],'55')

class PlatformGuardTests(unittest.TestCase):
    def test_unpinned_candidate_cannot_gain_runtime_bind(self):
        from unittest.mock import patch
        from tools import run_bootstrap_lsd_user_container as c
        with patch.object(c,'CANDIDATE_STATE',Path('/tmp/arbitrary')):
            with self.assertRaises(AssertionError):c.pinned_platform_state({})
    def test_wrong_composition_refuses_even_at_named_path(self):
        from unittest.mock import patch
        from tools import run_bootstrap_lsd_user_container as c
        state={'platform_guard':{'prefix':str(c.LARGE/'bprp'),'base_sha256':'wrong'},'names':{'prefix':str(c.LARGE/'bprp')}}
        with patch.object(c,'CANDIDATE_STATE',c.LARGE/'bootstrap-platform-return-20261028-r1/prepared/candidate-state.json'):
            with self.assertRaises(AssertionError):c.pinned_platform_state(state)

class PlatformMarkerContinuationTests(unittest.TestCase):
    def test_previous_platform_round_is_authenticated_by_exact_marker(self):
        import json
        from unittest.mock import patch
        from tools import run_bootstrap_lsd_user_container as c
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);prefix=root/'bprp';prefix.mkdir();(prefix/'.init.pid').write_text('22')
            old=root/'bootstrap-platform-return-20261028-r1/run1';old.mkdir(parents=True)
            (old/'candidate-owner.stdout').write_text(json.dumps({'server':[dict(pid=22,start='55',argv=['darlingserver',str(prefix)])]}))
            with patch.object(c,'LARGE',root):
                self.assertEqual(c.candidate_marker_lifetime(root/'new/run2',root/'prepared',str(prefix))['start'],'55')

    def test_previous_container_result_round_retains_exact_pid_and_birth(self):
        import json
        from unittest.mock import patch
        from tools import run_bootstrap_lsd_user_container as c
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);prefix=root/'bprp';prefix.mkdir();(prefix/'.init.pid').write_text('22')
            old=root/'bootstrap-container-result-20261028-r1/run2';old.mkdir(parents=True)
            process=dict(pid=22,start='55',argv=['darlingserver',str(prefix)])
            (old/'candidate-owner.stdout').write_text(json.dumps({'server':[process]}))
            with patch.object(c,'LARGE',root):
                expected=c.candidate_marker_lifetime(root/'new/run2',root/'prepared',str(prefix))
                self.assertEqual(expected,process)
                with self.assertRaisesRegex(ValueError,'PID exists'):
                    c.clear_marker(prefix,root/'archived',[dict(process,start='56',state='Z',comm='darlingserver')],expected)

class UserResourceMarkerContinuationTests(unittest.TestCase):
    def test_previous_user_resource_lifetime_retains_birth_guard(self):
        import json
        from unittest.mock import patch
        from tools import run_bootstrap_lsd_user_container as c
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);prefix=root/'bprp';prefix.mkdir();(prefix/'.init.pid').write_text('22')
            old=root/'bootstrap-user-resource-result-20261028-r1/run2';old.mkdir(parents=True)
            process=dict(pid=22,start='55',argv=['darlingserver',str(prefix)])
            (old/'candidate-owner.stdout').write_text(json.dumps({'server':[process]}))
            with patch.object(c,'LARGE',root):
                expected=c.candidate_marker_lifetime(root/'new/run1',root/'prepared',str(prefix))
                self.assertEqual(expected,process)
                with self.assertRaisesRegex(ValueError,'PID exists'):
                    c.clear_marker(prefix,root/'archive',[dict(process,state='S',comm='darlingserver')],expected)
                result=c.clear_marker(prefix,root/'archive',[dict(process,state='Z',comm='darlingserver')],expected)
                self.assertEqual(result['stale_pid'],22)

class VolumeProducerMarkerContinuationTests(unittest.TestCase):
    def test_previous_volume_producer_birth_and_zombie_are_required(self):
        import json
        from unittest.mock import patch
        from tools import run_bootstrap_lsd_user_container as c
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);prefix=root/'bprp';prefix.mkdir();(prefix/'.init.pid').write_text('22')
            old=root/'bootstrap-volume-id-producer-20261028-r1/run1';old.mkdir(parents=True)
            process=dict(pid=22,start='55',argv=['darlingserver',str(prefix)])
            (old/'candidate-owner.stdout').write_text(json.dumps({'server':[process]}))
            with patch.object(c,'LARGE',root):
                expected=c.candidate_marker_lifetime(root/'new/run1',root/'prepared',str(prefix))
                for start,state in [('56','Z'),('55','S')]:
                    with self.assertRaisesRegex(ValueError,'PID exists'):
                        c.clear_marker(prefix,root/'archive',[dict(process,start=start,state=state,comm='darlingserver')],expected)
                self.assertEqual(c.clear_marker(prefix,root/'archive',[dict(process,state='Z',comm='darlingserver')],expected)['stale_pid'],22)


class LogWindowTests(unittest.TestCase):
    def test_bounded_source_offsets_and_missing_coverage(self):
        import tempfile
        from pathlib import Path
        from tools.run_bootstrap_lsd_user_container import preserve_log_windows
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/'source';source.write_bytes(b'0123456789abcdef')
            result=preserve_log_windows(source,root/'saved',2,3)
            self.assertEqual(result['missing'],[[5,13]])
            self.assertFalse(result['complete'])
            self.assertEqual([Path(r['path']).read_bytes() for r in result['windows']],[b'234',b'def'])
            self.assertEqual(source.read_bytes(),b'0123456789abcdef')
            result=preserve_log_windows(source,root/'full',10,8)
            self.assertTrue(result['complete']);self.assertEqual(result['missing'],[])
            with self.assertRaises(ValueError):preserve_log_windows(source,root/'bad',17)
