import unittest
from unittest.mock import patch
from tools import profile_bootstrap_registration as profile
from tests import test_lsd_registration_observer as engine

class ProfileTests(unittest.TestCase):
    def test_signals_trap_fault_detach(self):
        def render(cfg):
            cfg['sample_interval']=2
            return profile.render(cfg)
        with patch.object(engine,'render',render):
            engine.RegistrationObserverTests().capture('fault')

    def test_periodic_samples_before_fault_and_detach(self):
        from pathlib import Path
        import tempfile
        import json
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as saved:
            def render(cfg):
                cfg['sample_interval']=.05
                return profile.render(cfg)
            source=engine.SOURCE.replace('*(volatile int*)0=1;', 'usleep(220000); *(volatile int*)0=1;')
            with patch.object(engine,'SOURCE',source), patch.object(engine,'render',render), patch.dict('os.environ',XSIM_CONTAINER_REPLY_FIXTURE_ROOT=saved):
                engine.RegistrationObserverTests().capture('fault')
            rows=[json.loads(line.split(' ',1)[1]) for line in next(Path(saved).glob('*/gdb.stdout')).read_text().splitlines() if line.startswith('XSIM_PROFILE ')]
            self.assertGreaterEqual(len(rows),2)
            self.assertTrue(all(row['threads'][0]['registers'] for row in rows))

    def test_profile_configuration_and_discovery(self):
        from tools.trace_registration_perf import command
        self.assertEqual(command(123)[-2:],['-p','123'])
        cfg=profile.configuration(dict(pid=1,start='2'),'lsd')
        self.assertEqual(cfg['initial'],['registration_entry','registration_return'])
        self.assertEqual(cfg['stages']['registration_entry']['static_add'],['prewarm'])
        self.assertNotIn('lookup',cfg['initial'])
        self.assertTrue(profile.prior.target_mapped('r-x /RuntimeRoot/usr/libexec/lsd\nr-x /RuntimeRoot/usr/lib/system/libxpc.dylib','/RuntimeRoot/usr/libexec/lsd','lsd'))

    def test_rate_scope_and_completed_latency(self):
        from tools.summarize_registration_profile import rates
        lines=['[100.000](calls, Debug) Received call #38 (dserver_callnum_mach_msg_overwrite) from PID 10 (2), TID 10 (2)',
               '[100.002](replies, Debug) Replying to call #38 from PID 2, TID 2 with result code 0',
               '[161.000](calls, Debug) Received call #1 (dserver_callnum_uidgid) from PID 10 (2), TID 10 (2)',
               '[162.000](calls, Debug) Received call #1 (dserver_callnum_uidgid) from PID 11 (3), TID 11 (3)']
        result=rates(lines,100,170,10,2)
        self.assertEqual(result['minutes'],{'0':{'mach_msg_overwrite':1},'1':{'uidgid':1}})
        self.assertAlmostEqual(result['latency']['mach_msg_overwrite']['mean_ms'],2)

    def test_perf_same_window_lookup_join(self):
        from tools.summarize_registration_profile import perf_rates
        lines=['100000.000 ( ): mldr/42 xsim_bootstrap_r7:lookup((100) name="com.apple.diagnosticd")',
               '100007.000 ( ): mldr/42 xsim_bootstrap_r7:lookup_return((100 <- 200) result=3)',
               '100009.000 ( 0.002 ms): mldr/42 statx(dfd: CWD) = 0',
               '161000.000 ( ): mldr/42 xsim_bootstrap_r7:credentials((300) operation=2)']
        d=perf_rates(lines,1000,1070,900)
        self.assertEqual(d['minutes'],{'0':{'lookup804:com.apple.diagnosticd':1,'statx':1},'1':{'credentials:2':1}})
        self.assertAlmostEqual(d['lookup_latency']['com.apple.diagnosticd']['mean_ms'],7)
        self.assertEqual(d['lookup_results'],{'3':1})

    def test_perf_single_process_output_and_ambiguous_overlap(self):
        from tools.summarize_registration_profile import perf_rates
        prefix='100000.000 ( ): xsim_bootstrap_r7:'
        lines=[prefix+'lookup((100) name="com.apple.diagnosticd")',
               '100007.000 ( ): xsim_bootstrap_r7:lookup_return((100 <- 200) result=3)']
        d=perf_rates(lines,1000,1070,900)
        self.assertAlmostEqual(d['lookup_latency']['com.apple.diagnosticd']['mean_ms'],7)
        lines.insert(1,prefix+'lookup((100) name="com.apple.diagnosticd")')
        lines.append('100008.000 ( ): xsim_bootstrap_r7:lookup_return((100 <- 200) result=3)')
        self.assertEqual(perf_rates(lines,1000,1070,900)['lookup_latency'],{})

    def test_original_mount_topology_refuses_observer_tracefs(self):
        profile.validate_profile_mounts('1 0 0:1 / / rw - overlay overlay rw')
        for path in ('/sys/kernel/tracing','/tmp/xsim-r7-tracefs'):
            with self.assertRaisesRegex(ValueError,'tracefs mount is visible'):
                profile.validate_profile_mounts('2 1 0:99 / '+path+' rw - tracefs nodev rw')
