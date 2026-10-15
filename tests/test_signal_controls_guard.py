"""Control recovery decisions with mocked Linux observations and signal calls."""
import hashlib
from pathlib import Path
import unittest
from unittest.mock import patch
from tools import signal_controls_guard as guard


class SignalControlsGuardTests(unittest.TestCase):
    def test_stat_parses_comm_parentheses_and_exit_field(self):
        fields = ['S', '44', '55'] + ['0'] * 47
        fields[19] = '9876'
        fields[49] = '139'
        with patch.object(Path, 'read_text', return_value='123 (name ) with space) ' + ' '.join(fields)):
            result = guard.identity(123)
        self.assertEqual(result, dict(pid=123, state='S', parent=44, group=55,
                                      starttime=9876, linux_proc_exit_code=139))

    def test_caught_bit_required_for_actual_linux_signal(self):
        with patch.object(Path, 'read_text', return_value='SigCgt:\t0000000000084000\nSigBlk:\t0\n'):
            self.assertEqual(guard.require_caught(123, 15), 0x84000)
            self.assertEqual(guard.require_caught(123, 20), 0x84000)
            with self.assertRaises(RuntimeError):
                guard.require_caught(123, 18)  # Darwin TSTP number is not Linux TSTP
        with patch.object(Path, 'read_text', return_value='SigCgt:\t0000000000000000\nSigBlk:\t0\n'):
            with self.assertRaises(RuntimeError):
                guard.require_caught(123, 15)

    def test_blocked_sentinels_refuse(self):
        with patch.object(Path,'read_text',return_value='SigCgt: ffffffff\nSigBlk: 00020000\n'):
            with self.assertRaises(RuntimeError):guard.require_caught(123,15)

    def test_inventory_finds_unmapped_helper_and_new_zombie(self):
        before=[dict(pid=1,starttime=1,state='S',exe='server')]
        after=before+[dict(pid=2,starttime=2,state='Z',exe=None)]
        self.assertFalse(guard.compare_inventory(before,after)['cleanup_verified'])
        self.assertTrue(guard.compare_inventory(before,before)['cleanup_verified'])

    def _transition(self):
        prefix='/mnt/DATA/xsim-linux-cache/native-task-special-v27-prefix'
        def row(pid,start,state,exe,cmdline,parent=1,dprefix=()):
            return dict(pid=pid,starttime=start,state=state,exe=exe,cmdline=cmdline,parent=parent,group=pid,dprefix=list(dprefix))
        host=row(1,1,'S','/sbin/init',['/sbin/init'])
        server=row(3742,1627192,'S','/usr/bin/darlingserver',['darlingserver',prefix])
        launchd=row(3757,1627207,'S','/usr/libexec/launchd',['launchd'],parent=3742)
        zombie=row(900,5,'Z',None,[''])
        saved=dict(prefix=prefix,server=server,processes=[server,launchd],baseline=[host,server,launchd,zombie])
        return saved,row,host,zombie

    def test_post_shutdown_accepts_unchanged_baseline_minus_old(self):
        saved,row,host,zombie=self._transition()
        result=guard.post_shutdown_check(saved,[host,zombie])
        self.assertTrue(result['shutdown_verified'])
        self.assertEqual(result['expected_count'],2)
        self.assertFalse(result['recovery_authorized'])
        self.assertFalse(result['public_wait_status_claimed'])

    def test_post_shutdown_refuses_retained_old_identity(self):
        saved,row,host,zombie=self._transition()
        old_zombie=dict(saved['processes'][1],state='Z',exe=None,cmdline=[''])
        result=guard.post_shutdown_check(saved,[host,zombie,old_zombie])
        self.assertFalse(result['shutdown_verified'])
        self.assertEqual([x['pid'] for x in result['remaining']],[3757])

    def test_post_shutdown_refuses_new_unlabeled_live_helper(self):
        saved,row,host,zombie=self._transition()
        helper=row(4000,1700000,'S','/bin/sh',['sh'])
        result=guard.post_shutdown_check(saved,[host,zombie,helper])
        self.assertFalse(result['shutdown_verified'])
        self.assertEqual([x['pid'] for x in result['unexpected']],[4000])
        self.assertEqual(result['prefix_users'],[])

    def test_post_shutdown_refuses_new_orphaned_zombie(self):
        saved,row,host,zombie=self._transition()
        orphan=row(4001,1700001,'Z',None,[''])
        result=guard.post_shutdown_check(saved,[host,zombie,orphan])
        self.assertFalse(result['shutdown_verified'])
        self.assertEqual([x['pid'] for x in result['unexpected']],[4001])

    def test_post_shutdown_refuses_reused_pid_with_new_starttime(self):
        saved,row,host,zombie=self._transition()
        reused=dict(zombie,starttime=6)
        result=guard.post_shutdown_check(saved,[host,reused])
        self.assertFalse(result['shutdown_verified'])
        self.assertEqual([x['pid'] for x in result['unexpected']],[900])
        self.assertEqual([x['pid'] for x in result['missing']],[900])

    def test_post_shutdown_refuses_changed_or_disappeared_survivor(self):
        saved,row,host,zombie=self._transition()
        changed=dict(host,cmdline=['/sbin/init','--reexec'])
        self.assertEqual([x['pid'] for x in guard.post_shutdown_check(saved,[changed,zombie])['changed']],[1])
        self.assertFalse(guard.post_shutdown_check(saved,[changed,zombie])['shutdown_verified'])
        gone=guard.post_shutdown_check(saved,[host])
        self.assertFalse(gone['shutdown_verified'])
        self.assertEqual([x['pid'] for x in gone['missing']],[900])

    def test_post_shutdown_keeps_explicit_old_prefix_user_check(self):
        saved,row,host,zombie=self._transition()
        user=row(4002,1700002,'S','/bin/sh',['sh'],dprefix=['DPREFIX='+saved['prefix']])
        result=guard.post_shutdown_check(saved,[host,zombie,user])
        self.assertFalse(result['shutdown_verified'])
        self.assertEqual([x['pid'] for x in result['prefix_users']],[4002])

    def test_recovery_preserves_intent_when_signal_fails(self):
        parent=dict(pid=123,group=123,starttime=1,state='S')
        saved=dict(parent=parent,processes=[parent],program=str(guard.BUNDLE/'signal_lifecycle_probe'),program_sha256=hashlib.sha256(b'fixture').hexdigest())
        events=[]
        with patch.object(Path,'read_bytes',return_value=b'fixture'), \
             patch.object(guard,'retained_pidfd',return_value=77), \
             patch.object(guard.os,'close'), \
             patch.object(guard.signal,'pidfd_send_signal',side_effect=PermissionError):
            with self.assertRaises(PermissionError):guard.recover(saved,lambda result: events.append(result))
        self.assertEqual(events[-1]['events'][0]['result'],'pending')
        self.assertFalse(events[-1]['completed'])

    def test_group_refuses_unowned_member_before_pidfd(self):
        parent = dict(pid=123, parent=1, group=123, starttime=1, state='S')
        other = dict(pid=124, parent=1, group=123, starttime=2, state='S')
        with patch.object(guard, 'sample', return_value=([parent], [parent, other])), \
             patch.object(guard.os, 'pidfd_open') as opened:
            with self.assertRaises(RuntimeError):
                guard.inspect_group(guard.BUNDLE / 'signal_lifecycle_probe')
        opened.assert_not_called()

    def test_reused_identity_closes_handle_without_signal(self):
        saved = dict(pid=123, group=123, starttime=1)
        changed = dict(pid=123, group=123, starttime=2)
        with patch.object(guard.os, 'pidfd_open', return_value=77), \
             patch.object(guard, 'identity', return_value=changed), \
             patch.object(guard.os, 'close') as closed, \
             patch.object(guard.signal, 'pidfd_send_signal') as sent:
            with self.assertRaises(RuntimeError):
                guard.retained_pidfd(saved, guard.BUNDLE / 'signal_lifecycle_probe')
        closed.assert_called_once_with(77)
        sent.assert_not_called()

    def test_expired_recovery_deadline_sends_nothing(self):
        parent=dict(pid=123,group=123,starttime=1,state='S')
        saved=dict(parent=parent,processes=[parent],program=str(guard.BUNDLE/'signal_lifecycle_probe'),program_sha256=hashlib.sha256(b'fixture').hexdigest())
        with patch.object(Path,'read_bytes',return_value=b'fixture'), \
             patch.object(guard,'retained_pidfd',return_value=77), \
             patch.object(guard.time,'monotonic',side_effect=[0,7]), \
             patch.object(guard.os,'close') as closed, \
             patch.object(guard.signal,'pidfd_send_signal') as sent:
            with self.assertRaises(TimeoutError):guard.recover(saved)
        sent.assert_not_called();closed.assert_called_once_with(77)

    def test_recovery_targets_retained_handles_and_never_claims_wait(self):
        parent = dict(pid=123, group=123, starttime=1, state='Z')
        child = dict(pid=124, group=123, starttime=2, state='Z')
        program = guard.BUNDLE / 'signal_lifecycle_probe'
        saved = dict(parent=parent, processes=[parent, child], program=str(program),
                     program_sha256=hashlib.sha256(b'fixture').hexdigest())
        with patch.object(Path, 'read_bytes', return_value=b'fixture'), \
             patch.object(guard, 'retained_pidfd', side_effect=[77, 78]), \
             patch.object(guard, 'identity', side_effect=[parent, parent, child]), \
             patch.object(guard.os, 'close') as closed, \
             patch.object(guard.signal, 'pidfd_send_signal') as sent:
            result = guard.recover(saved)
        self.assertEqual([call.args for call in sent.call_args_list], [
            (77, guard.signal.SIGCONT), (78, guard.signal.SIGCONT),
            (78, guard.signal.SIGKILL), (77, guard.signal.SIGKILL)])
        self.assertEqual([call.args for call in closed.call_args_list], [(77,), (78,)])
        self.assertFalse(result['public_wait_status_claimed'])
        self.assertFalse(result['cleanup_verified'])  # surviving zombies are not clean


if __name__ == '__main__':
    unittest.main()
