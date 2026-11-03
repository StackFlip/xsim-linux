"""R5 observer configuration and the actual reused signal/detach engine."""
import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

from tools import measure_display_datamigration as migration
from tools import measure_bootstrap_springboard_mapdb as observer


class DisplayDataMigrationTests(unittest.TestCase):
    def test_receiving_selects_v87_new_prefix_and_existing_job_composition(self):
        command=[sys.executable, '-c',
            'from tools import measure_display_mapdb as m; import json; print(json.dumps('
            '[str(m.ROOT),str(m.PREFIX),str(m.V84),m.VPIN,m.ENUMERATION_MODE,m.SERVICE_LABELS,m.UI_LABELS,m.D]))']
        result=subprocess.run(command,env={**os.environ,'XSIM_DATAMIGRATION_R5':'1'},
            capture_output=True,text=True,check=True)
        root,prefix,snapshot,pin,applications,services,ui,argv=json.loads(result.stdout)
        self.assertTrue(root.endswith('display-datamigration-checkin-20261103-r5'))
        self.assertTrue(prefix.endswith('display-datamigration-v87-prefix'))
        self.assertTrue(snapshot.endswith('native-store-replace-v87/snapshot-r2'))
        self.assertEqual(pin,'d4d19675f25b19f20a05c45e7ecd652ccac557cbd3de6a19c3a169c499658366')
        self.assertTrue(applications)
        self.assertNotIn('com.apple.datamigrator',services+ui)
        self.assertEqual(argv[:5],['docker','exec','--user','root','xsim-display'])

    def test_all_channel_interleavings_stay_inside_four_hardware_slots(self):
        cfg=migration.configuration(dict(pid=1,start='2'),'backboardd')
        # The graph has independent cycles for lookup and synchronous requests.
        # Explore every reachable hardware-role set, including either order of
        # channel completion and repeats; this catches cross-thread slot races.
        pending=[frozenset(cfg['initial'])];seen=set()
        while pending:
            active=pending.pop()
            if active in seen:continue
            seen.add(active)
            self.assertLessEqual(len(active),4,active)
            for name in active:
                spec=cfg['stages'][name]
                new=set(active)
                if spec.get('once',True):new.remove(name)
                new.difference_update(spec.get('remove',[]))
                new.update(spec.get('add',[]));new.update(spec.get('static_add',[]))
                pending.append(frozenset(new))
        self.assertGreater(len(seen),100)
        self.assertEqual(cfg['stages']['dm_entry']['vm'],0x1f46)
        self.assertEqual(cfg['stages']['checkin_reply']['vm'],0x10007aa45)
        self.assertEqual(cfg['stages']['lookup_api_return']['vm'],0x3963)
        self.assertEqual(cfg['images']['dm']['sha256'],migration.DM['sha256'])

    def test_store_save_rotation_keeps_return_after_the_original_rename(self):
        cfg=migration.configuration(dict(pid=1,start='2'),'lsd')
        active=set(cfg['initial'])
        for name in ['store_replace','renamex','renamex_return','store_return']:
            self.assertIn(name,active)
            spec=cfg['stages'][name];active.discard(name)
            active.difference_update(spec.get('remove',[]))
            active.update(spec.get('static_add',[]))
            self.assertLessEqual(len(active),4)
        self.assertEqual(cfg['stages']['renamex_return']['vm'],0x244a0)
        self.assertEqual(cfg['stages']['renamex_return']['capture']['result'],observer.SIGNED)

    def test_seed_completion_and_store_save_can_interleave(self):
        cfg=migration.configuration(dict(pid=1,start='2'),'lsd')
        pending=[frozenset(cfg['initial'])];seen=set()
        while pending:
            active=pending.pop()
            if active in seen:continue
            seen.add(active)
            self.assertLessEqual(len(active),4,active)
            for name in active:
                spec=cfg['stages'][name];new=set(active);new.discard(name)
                new.difference_update(spec.get('remove',[]))
                new.update(spec.get('add',[]));new.update(spec.get('static_add',[]))
                pending.append(frozenset(new))
        self.assertEqual(cfg['stages']['seeding_complete']['vm'],0xb7f66)
        self.assertEqual(cfg['stages']['seeding_complete']['capture']['complete'],'rdx & 255')
        self.assertEqual(cfg['stages']['seed_check']['vm'],0x1c1802)
        self.assertEqual(cfg['stages']['installd_lookup']['vm'],0x3862)
        self.assertIn('com.apple.mobile.installd.containerized',cfg['stages']['installd_lookup']['accept'])

    def test_qualified_engine_delivers_ordinary_signals_then_fault_and_detaches(self):
        from tests import test_bootstrap_diagnostic_mode as signals
        with patch.object(signals,'controller',observer),patch.object(signals,'render',observer.render):
            for method in ('test_engine_passes_rt_trap_fault_and_detaches',
                           'test_periodic_samples_before_fault',
                           'test_stop_request_detaches_and_preserves_later_fault'):
                with self.subTest(method=method):
                    getattr(signals.DiagnosticModeTests(),method)()

    def test_resume_arms_pending_returns_without_old_debugger_saved_state(self):
        before=migration.configuration(dict(pid=1,start='2'),'backboardd')
        cfg=migration.resume_configuration(before,'backboardd')
        self.assertEqual(before['initial'][0],'dm_create')
        self.assertEqual(len(cfg['initial']),4)
        self.assertEqual(cfg['stages']['dm_return']['vm'],0x100098f3c)
        self.assertEqual(cfg['stages']['pending_migration_reply']['vm'],0x65cf)
        for name in cfg['initial']:
            self.assertFalse(any('saved[' in expr for expr in cfg['stages'][name]['capture'].values()))
        from tools import measure_display_mapdb as display
        with patch.object(display,'V85_MODE',True),patch.object(display,'sha',return_value='a'*64):
            client=display.wire_configuration(dict(pid=1,start='2'),migration=True)
        resumed=migration.resume_configuration(client,'springboard')
        self.assertEqual(set(resumed['initial']),{'completion','vm_mapped','migration_reply','client_receive'})


if __name__=='__main__':unittest.main()
