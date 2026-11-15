import unittest
from pathlib import Path
from tools.compare_source_provider import compare, normalize, measured_noise

class CompareTests(unittest.TestCase):
    def test_first_difference_and_missing_process(self):
        result = compare({'1':['a','b'], '4':['x']}, {'1':['a','c']})
        self.assertEqual(result['1']['index'], 1)
        self.assertEqual(result['4']['right_count'], 0)
    def test_numeric_semantics_preserved(self):
        self.assertEqual(normalize('[12.34] pid=50 fd=7 operation=3 error=22 address=0x123 /out/file','/out'), 'pid=<ID> fd=<ID> operation=3 error=22 address=<ADDR> <OUTPUT>/file')
    def test_process_interleaving_irrelevant(self):
        self.assertFalse(compare({'1':['a'], '4':['b']}, {'4':['b'], '1':['a']}))

class NoiseTests(unittest.TestCase):
    def test_only_adjacent_fork_sandbox_is_optional(self):
        self.assertFalse(measured_noise({'1':['call sandbox']*3+['call fork_wait_for_child']},{'1':['call sandbox']*2+['call fork_wait_for_child']}))
        self.assertTrue(measured_noise({'1':['call sandbox','call checkin']},{'1':['call checkin']}))

class ThreadExtractionTests(unittest.TestCase):
    def test_threads_preserve_local_order(self):
        import tempfile
        from tools.compare_source_provider import extract
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)
            (p/'slice-a.stderr').write_text('Received call #1 (dserver_callnum_a) from PID 47 (1), TID 47 (1)\nReceived call #2 (dserver_callnum_b) from PID 47 (1), TID 50 (3)\nReceived call #3 (dserver_callnum_c) from PID 47 (1), TID 47 (1)\n')
            self.assertEqual(extract(p,True),{'1:1':['call a','call c'],'1:3':['call b']})

class ProcessMappingTests(unittest.TestCase):
    def test_namespace_pid_changes_do_not_change_order(self):
        from tools.compare_source_provider import canonical_processes
        self.assertEqual(canonical_processes({'42:42':['call a','[P:42] nspid=42']}),canonical_processes({'100:100':['call a','[P:100] nspid=100']}))

class OutputIdentityTests(unittest.TestCase):
    def test_keeps_missing_target_sentinel(self):
        from tools.compare_source_provider import normalize_output
        self.assertEqual(normalize_output('pid=15 target=15 missing_target target=2147483647'), 'pid=<PID> target=<PID> missing_target target=2147483647')


class TimerNoiseTests(unittest.TestCase):
    def test_only_measured_slice_timer_range(self):
        from tools.compare_source_provider import normalize_output
        self.assertEqual(normalize_output('ofd_setlkwtimeout_300ms_b elapsed_ms=300'),normalize_output('ofd_setlkwtimeout_300ms_b elapsed_ms=301'))
        self.assertNotEqual(normalize_output('ofd_setlkwtimeout_300ms_b elapsed_ms=300'),normalize_output('ofd_setlkwtimeout_300ms_b elapsed_ms=302'))

class CompletedSuiteTests(unittest.TestCase):
    def test_changed_exit_is_detectable_without_stdout(self):
        import json, tempfile
        from tools.compare_source_provider import probe_exits
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            (root/'commands.json').write_text(json.dumps([{'command':['loader','/usr/bin/env','/probe'],'exit_code':124}]))
            self.assertEqual(probe_exits(root),{'probe':124})
            self.assertTrue(compare({'probe':[0]},{'probe':[124]}))

class RegistrationComparisonTests(unittest.TestCase):
    def test_aligns_processes_with_different_linux_pids(self):
        import tempfile
        from tools.compare_source_provider import compare_registration
        with tempfile.TemporaryDirectory() as tmp:
            a,b=Path(tmp)/'a',Path(tmp)/'b';a.mkdir();b.mkdir()
            for root,pid in ((a,123),(b,987)):
                (root/'server-registration.log').write_text(f'[P:{pid}(36)] execve expand /launchd_sim -> /launchd_sim ret 0\nReceived call #1 (dserver_callnum_task_self_trap) from PID {pid} (36), TID {pid} (36)\n')
            self.assertFalse(compare_registration(a,b)['differences'])

class HostLifecycleTests(unittest.TestCase):
    def test_only_measured_timer_loops(self):
        from tools.compare_source_provider import host_worker_signature
        prefix=['call checkin','call thread_self_trap','call set_thread_handles','call mach_reply_port']
        loop=['call mach_msg_overwrite','call pthread_canceled','call semaphore_timedwait']
        for n in (1,2,3,4):self.assertEqual(host_worker_signature(prefix+loop*n),'timer')
        for rows in (prefix, prefix+loop*5, prefix+['call sandbox']+loop):
            with self.assertRaises(ValueError):host_worker_signature(rows)
