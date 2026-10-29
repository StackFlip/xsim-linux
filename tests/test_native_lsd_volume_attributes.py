import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tools.run_native_lsd_volume_attributes import relocate, BASE, STAGE, PREFIX, D
from tools import run_native_lsd_volume_attributes as c

ROW_IDENTITY=dict(fsid=(48,56,b'\x00'*8),fstypename=(72,88,b'fuse'+b'\x00'*12),
                  mntonname=(88,1112,b'/mnt/DATA/xsim-linux-cache/host-runtime-mount'),
                  mntfromname=(1112,2136,b'/mnt/DATA/xsim-linux-cache/runtime26-original-readonly.dmg'))

def synthetic_row(blocks=0x1234,bfree=0x5678):
    row=bytearray(2168)
    struct.pack_into('<q',row,8,blocks);struct.pack_into('<q',row,16,bfree)
    for start,end,value in ROW_IDENTITY.values():row[start:end]=value.ljust(end-start,b'\x00')
    return bytes(row)

class ControllerTests(unittest.TestCase):
    def test_disk_refusal_prevents_each_original_launch(self):
        from unittest.mock import Mock
        for name in ('candidate-start', 'load-original', 'genuine-start'):
            run=Mock(return_value=1)
            with self.assertRaisesRegex(RuntimeError,'disk floor refused'):
                c.disk_guarded_run(run)(name,['original'])
            self.assertEqual(run.call_count,1)
            self.assertEqual(run.call_args.args[0],'disk-floor-before-'+name)

    def test_disk_success_launches_and_cleanup_never_needs_disk(self):
        from unittest.mock import Mock
        run=Mock(side_effect=[0,7,0])
        guarded=c.disk_guarded_run(run)
        self.assertEqual(guarded('genuine-start',['original'],150,False),7)
        self.assertEqual(guarded('shutdown-candidate',['cleanup']),0)
        self.assertEqual([call.args[0] for call in run.call_args_list],
                         ['disk-floor-before-genuine-start','genuine-start','shutdown-candidate'])

    def test_own_prefix_and_stage_only(self):
        self.assertEqual(relocate([str(BASE/'device'),str(D/'bprp'),'apple']),[str(STAGE/'device'),str(PREFIX),'apple'])

    def test_overlay_links_keep_original_targets_at_new_depth(self):
        import tempfile
        from pathlib import Path
        from tools.run_native_lsd_volume_attributes import relocate_overlay
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);old=root/'old';new=root/'deeper/new'
            old.mkdir();new.mkdir(parents=True)
            (root/'runtime').mkdir();(old/'sbin').symlink_to('../runtime')
            (new/'sbin').symlink_to('../runtime')
            relocate_overlay(old,new)
            self.assertEqual((new/'sbin').resolve(),root/'runtime')

    def test_expected_snapshot_required_before_container_lifecycle(self):
        from unittest.mock import patch
        from tools import run_native_lsd_volume_attributes as c
        with patch.object(c,'verify_candidate_provider',side_effect=ValueError('snapshot mismatch')) as verify, patch.object(c.r,'run',side_effect=AssertionError('container lifecycle before authentication')):
            with self.assertRaisesRegex(ValueError,'snapshot mismatch'):c.main()
            verify.assert_called_once_with(c.BUILD/'provider',c.PROVIDER_PIN)

    def test_different_self_consistent_snapshot_is_rejected(self):
        import hashlib,json,tempfile
        from pathlib import Path
        from tools.run_native_lsd_volume_attributes import verify_candidate_provider
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);payload=root/'value';payload.write_bytes(b'candidate')
            manifest=root/'snapshot.json'
            manifest.write_text(json.dumps(dict(files={'value':hashlib.sha256(payload.read_bytes()).hexdigest()})))
            payload.chmod(0o444)
            expected=hashlib.sha256(manifest.read_bytes()).hexdigest()
            verify_candidate_provider(root,expected)
            manifest.write_text(json.dumps(dict(kind='another complete snapshot',files={'value':hashlib.sha256(payload.read_bytes()).hexdigest()})))
            with self.assertRaises(AssertionError):verify_candidate_provider(root,expected)


class RowIdentityTests(unittest.TestCase):
    def test_identity_fields_equal_while_stat_words_move(self):
        prior=synthetic_row(blocks=0x1234,bfree=0x5678)
        new=synthetic_row(blocks=0x1234,bfree=0x9abc)
        result=c.row_identity(prior.hex(),new.hex())
        self.assertTrue(result['identity_equal'])
        self.assertTrue(all(result['fields'].values()))
        self.assertEqual(result['changed_byte_offsets'],[16,17])
        self.assertEqual(result['length_new'],2168)

    def test_changed_mount_name_is_not_row_equality(self):
        prior=synthetic_row()
        new=bytearray(synthetic_row())
        new[88:92]=b'/oth'
        result=c.row_identity(prior.hex(),bytes(new).hex())
        self.assertFalse(result['identity_equal'])
        self.assertFalse(result['fields']['mntonname'])

    def test_short_or_extended_rows_do_not_establish_identity(self):
        row=synthetic_row()
        for other in (row[:48],row[:2136],row+b'\0'):
            self.assertFalse(c.row_identity(row.hex(),other.hex())['identity_equal'])



class ExpectedRecordTests(unittest.TestCase):
    def test_conservative_record_matches_the_frozen_packing_contract(self):
        record=c.expected_record()
        self.assertEqual(len(record),140)
        self.assertEqual(struct.unpack_from('<6I',record,0),(140,0x80000000,0x20000,0,0,0))
        self.assertEqual(record[24:40],bytes(16))
        self.assertEqual(struct.unpack_from('<iI',record,40),(96,1))
        self.assertEqual(record[48:140],bytes(92))


class MountRowTests(unittest.TestCase):
    def test_rows_parse_identity_and_reject_substituted_source(self):
        info=('1607 1687 0:149 / %s ro,nosuid,relatime shared:1014 - fuse %s ro,user_id=1000\n'
              '1 0 0:1 / / rw - overlay overlay rw\n')%(c.SELECTED,c.DMG)
        rows=c.mount_rows(info)
        self.assertEqual(c.selected_row(rows)['source'],c.DMG)
        bad=('1607 1687 0:149 / %s ro - fuse /other/source.dmg ro\n')%c.SELECTED
        with self.assertRaises(AssertionError):c.selected_row(c.mount_rows(bad))


class ExposureTests(unittest.TestCase):
    def run_expose(self,probe_exit,rows,unmount_exit=0):
        receipts={}
        def fake_run(name,command,timeout=120,check=True):
            receipts.setdefault(name,[]).append(command)
            code=probe_exit if name=='selected-bind-access' else unmount_exit if name=='selected-bind-unwind' else 0
            if check and code:raise RuntimeError('unmount failed')
            if name=='selected-exposure-mount' and unmount_exit:raise AssertionError('second connection after failed unmount')
            return code
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/'host-runtime-mount'
            fuse_row=dict(mount_point=str(target),root='/',options=['ro','nosuid'],
                          filesystem='fuse',source=c.DMG,super_options=['ro','allow_other','user_id=0'])
            def fake_mount_rows(text):
                if any(name.startswith('exposure-unmount') for name in receipts):return rows
                if any('selected-exposure-mount' in name for name in receipts):
                    return rows+[fuse_row]
                if any(name.startswith('selected-bind') for name in receipts) and 'selected-bind-unwind' not in receipts:
                    return rows+[dict(mount_point=str(target),root='/',options=['ro','nosuid','relatime'],
                                      filesystem='fuse',source=c.DMG,super_options=['ro'])]
                return rows
            saved={}
            def fake_save(name,value):
                saved.update({name:value})
                (Path(d)/(name+'.json')).write_text(json.dumps(value))
            (Path(d)/'attempt2').mkdir()
            (Path(d)/'attempt2/original-pins.json').write_text(json.dumps({'images':{'usr/libexec/lsd':'pin'}}))
            with patch.object(c.r,'run',side_effect=fake_run),\
                 patch.object(c.r,'save',side_effect=fake_save),\
                 patch.object(c.r,'OUT',Path(d)),\
                 patch.object(c,'OUT',Path(d)),patch.object(c,'PREVIOUS',Path(d)),\
                 patch.object(c,'mount_rows',side_effect=fake_mount_rows),\
                 patch.object(c,'selected_row',side_effect=lambda all_rows,mount_point=c.SELECTED:
                     next(row for row in all_rows if row['mount_point']==mount_point)),\
                 patch.object(c,'image_digest',side_effect=lambda path:'pin'),\
                 patch.object(c,'stat_source',return_value={}),\
                 patch.object(c,'TARGET',target),patch.object(c,'daemon_pids',return_value=[]),\
                 patch.object(c.time,'sleep'):
                c.expose_selected_mount()
                self.assertTrue(target.exists())
                layer=saved['live-staging']['layer']
                if probe_exit:
                    self.assertIn('selected-exposure-mount',receipts)
                    self.assertEqual(layer,'fuse')
                    self.assertTrue(saved['live-staging']['bind_access_refused'])
                    self.assertIn('selected-bind-unwind',receipts)
                else:
                    self.assertNotIn('selected-exposure-mount',receipts)
                    self.assertEqual(layer,'bind')
                c.unwind_layers()
                self.assertFalse(target.exists())
                self.assertTrue(saved['live-unwind']['unmounted'])
                self.assertIn('exposure-unmount',receipts)
        return receipts

    def test_refused_bind_is_unwound_and_same_source_fuse_exposure_applied(self):
        receipts=self.run_expose(13,[dict(mount_point=c.SELECTED,root='/',options=['ro'],
            filesystem='fuse',source=c.DMG,super_options=['ro'])])
        self.assertIn('selected-bind',receipts);self.assertIn('selected-bind-readonly',receipts)

    def test_accessible_bind_is_kept_without_second_layer(self):
        receipts=self.run_expose(0,[dict(mount_point=c.SELECTED,root='/',options=['ro'],
            filesystem='fuse',source=c.DMG,super_options=['ro'])])
        self.assertNotIn('selected-exposure-mount',receipts)

    def test_exposure_failure_unwinds_partial_layers(self):
        def failing_expose():
            with patch.object(c.r,'run',side_effect=RuntimeError('mount refused')),\
                 patch.object(c.r,'save',lambda name,value:None),\
                 patch.object(c,'mount_rows',return_value=[dict(mount_point=c.SELECTED,root='/',
                     options=['ro'],filesystem='fuse',source=c.DMG,super_options=[])]),\
                 patch.object(c,'selected_row',return_value=dict(filesystem='fuse')),\
                 patch.object(c,'stat_source',return_value={}):
                with tempfile.TemporaryDirectory() as d:
                    with patch.object(c,'TARGET',Path(d)/'leaf'):
                        c.expose_selected_mount()
        with patch.object(c,'unwind_layers') as unwind:
            with self.assertRaises(RuntimeError):failing_expose()
            unwind.assert_not_called()


class SummarizeTests(unittest.TestCase):
    def test_summarize_verifies_packed_record_getter_and_store(self):
        record=c.expected_record()
        buffer=(record+bytes(904-140)).hex()
        def event(kind,**values):
            row=dict(kind=kind);row.update(values);return row
        events=[
            event('user_entry',thread=[116,116,0]),
            event('preparation_table_return',table=dict(bytes=(synthetic_row(blocks=0x1111)+synthetic_row()).hex())),
            event('preparation_table_decision',matched_entry=dict(bytes=synthetic_row().hex())),
            event('preparation_mount_attributes',request=dict(path=c.SELECTED,options=9,capacity=904)),
            event('lower_linux',number=257,path=str(c.TARGET),descriptor=-100),
            event('lower_linux_return',openat_identity=dict(stat=dict(device=126,inode=1),method='observer opens proc fd; no inferior call')),
            event('preparation_mount_attributes_return',response=dict(raw_result_signed64=0,buffer_after=dict(bytes=buffer))),
            event('preparation_prepare_return',result_bool=1),
            event('volume_getter',statfs_fsid=dict(bytes=bytes(8).hex()),selected_mount=c.SELECTED),
            event('preparation_mount_return',mount_id_result=0),
            event('preparation_mount_written',field_after=0),
            event('volume_producer',device_word=0),
            event('volume_producer_return',result_bool=1,value=dict(address=0)),
            event('returned',registers={}),
        ]
        prior=dict(selected_rows=[dict(bytes=synthetic_row().hex(),fsid=[0,0],mount=c.SELECTED)])
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);attempt=root/'attempt5';attempt.mkdir()
            (attempt/'volume.stdout').write_text(''.join('XSIM_REGISTRATION_EVENT '+json.dumps(row)+'\n' for row in events))
            (root/'prior.json').write_text(json.dumps(prior))
            with patch.object(c,'OUT',root),patch.object(c,'PRIOR_ROW',str(root/'prior.json')):
                summary=c.summarize('attempt5')
                self.assertTrue((attempt/'measured-summary.json').exists())
        self.assertTrue(summary['nested'][0]['packed_exact'])
        self.assertEqual(summary['nested'][0]['raw'],0)
        self.assertEqual(summary['nested_count'],1)
        self.assertEqual(summary['preparation_results'],[1])
        self.assertEqual(summary['FSID_getter']['return_value'],0)
        self.assertEqual(summary['FSID_store']['field_after'],0)
        self.assertEqual(summary['VolumeID']['value'],dict(address=0))
        self.assertTrue(summary['selected_row']['identity']['identity_equal'])
        self.assertEqual(summary['selected_row']['index'],1)

class RecoveryRegressionTests(unittest.TestCase):
    def test_unmount_failure_keeps_receipt_and_directory(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);target=root/'target';target.mkdir()
            receipt=root/'live-staging.json'
            receipt.write_text(json.dumps(dict(target=str(target),created_directories=[str(target)])))
            with patch.object(c.r,'OUT',root),patch.object(c.r,'run',return_value=1),patch.object(c.r,'save'),patch.object(c,'mount_rows',return_value=[dict(mount_point=str(target))]),patch.object(c,'daemon_pids') as daemons:
                with self.assertRaisesRegex(RuntimeError,'restoration blocked'):c.unwind_layers()
                daemons.assert_not_called()
            self.assertTrue(receipt.exists());self.assertTrue(target.is_dir())

    def test_unwind_preserves_preexisting_empty_directory(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);target=root/'target';target.mkdir()
            (root/'live-staging.json').write_text(json.dumps(dict(target=str(target),created_directories=[])))
            with patch.object(c.r,'OUT',root),patch.object(c.r,'run',return_value=0),patch.object(c.r,'save'),patch.object(c,'mount_rows',return_value=[]),patch.object(c,'daemon_pids',return_value=[]):c.unwind_layers()
            self.assertTrue(target.is_dir());self.assertFalse((root/'live-staging.json').exists())

    def test_unrelated_access_failures_do_not_start_fuse(self):
        for code in (2,5,124):
            with self.assertRaisesRegex(RuntimeError,'unrelated failure'):
                ExposureTests().run_expose(code,[dict(mount_point=c.SELECTED,root='/',options=['ro'],filesystem='fuse',source=c.DMG,super_options=['ro'])])

    def test_access_check_is_bounded_and_reports_permission_errno(self):
        import io
        from contextlib import redirect_stdout
        stream=__import__('unittest.mock',fromlist=['mock_open']).mock_open(read_data=b'x'*100)
        with patch('builtins.open',stream),redirect_stdout(io.StringIO()) as out:
            self.assertEqual(c.access_check('/test'),0)
            stream().read.assert_called_once_with(1)
        self.assertLess(len(out.getvalue()),100)
        for code in (1,13,2,5):
            with patch('builtins.open',side_effect=OSError(code,'failure')),redirect_stdout(io.StringIO()):self.assertEqual(c.access_check('/test'),code)

    def test_failed_bind_unmount_prevents_second_connection(self):
        with self.assertRaisesRegex(RuntimeError,'unmount failed'):
            ExposureTests().run_expose(13,[dict(mount_point=c.SELECTED,root='/',options=['ro'],filesystem='fuse',source=c.DMG,super_options=['ro'])],unmount_exit=1)

class BoundaryCleanupTests(unittest.TestCase):
    def refusal(self, readiness):
        import threading
        from types import SimpleNamespace
        stop=threading.Event();threads=[]
        real_thread=threading.Thread;real_event=threading.Event
        def thread(*args,**kwargs):
            t=real_thread(*args,**kwargs);threads.append(t);return t
        def passive(out,log,stop,ready):
            ready.set();stop.wait(2)
        def trace(controller,stop,ready):
            if readiness:ready.set()
            stop.wait(2)
        class Event:
            def __init__(self):self.event=real_event()
            def set(self):self.event.set()
            def wait(self,timeout):return self.event.wait(.03)
        with tempfile.TemporaryDirectory() as d:
            controller=SimpleNamespace(OUT=Path(d),PREFIX=Path(d),save=lambda *a:None)
            with patch.object(c.sys,'argv',['test','--trampoline-request']),patch.object(c,'threading',SimpleNamespace(Thread=thread,Event=Event)),patch('tools.observe_native_launchctl_request.observe',passive),patch('tools.observe_native_trampoline.capture',trace),patch.object(c,'capture') as capture,patch.object(c.time,'monotonic',side_effect=[0,7]):
                with self.assertRaisesRegex(RuntimeError,'not armed' if readiness else 'readiness deadline'):
                    c.boundary_capture(controller,stop)
                capture.assert_not_called()
        self.assertEqual(len(threads),2)
        self.assertTrue(stop.is_set())
        self.assertTrue(all(not t.is_alive() for t in threads))
    def test_readiness_deadline_joins_both_threads(self):self.refusal(False)
    def test_arming_refusal_joins_both_threads(self):self.refusal(True)

class RestorationTests(unittest.TestCase):
    def test_independent_state_detects_device_bytes_and_preserves_inode(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);stage=root/'stage';device=stage/'device';device.mkdir(parents=True)
            (device/'value').write_bytes(b'baseline')
            overlay=root/'overlay/usr/lib/system';overlay.mkdir(parents=True)
            for name in ('libxsim_kernel.dylib','libsystem_sim_kernel.dylib'):(overlay/name).write_bytes(b'provider')
            with patch.object(c,'STAGE',stage),patch.object(c.r,'OLD',root),patch.object(c.r,'PATHS',{}):
                before=c.restoration_state();self.assertEqual(before,c.restoration_state())
                (device/'value').write_bytes(b'changed')
                self.assertNotEqual(before,c.restoration_state())
                self.assertEqual(before['device']['value']['inode'],(device/'value').stat().st_ino)

class EarlyAttachmentWiringTests(unittest.TestCase):
    def test_watcher_is_started_after_prepare_before_parent_launch(self):
        import inspect
        source=inspect.getsource(c.main)
        self.assertLess(source.index('prepare_capture(r)'),source.index('start_capture(r)'))
        self.assertLess(source.index('start_capture(r)'),source.index('r.AFTER_START=after_start'))
        self.assertIn('finish_capture(r)',source)
