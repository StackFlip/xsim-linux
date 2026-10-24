"""Synthetic oracle adversaries only. No containers or live Mach fixture runs."""
import copy
import importlib.util
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('mapdb_oracle', ROOT / 'tools/mapdb_mach_correlation_oracle.py')
oracle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(oracle)


def synthetic_trace():
    """Explicit synthetic passing parser control, never evidence of real delivery."""
    client_audit, peer_audit = [0, 1, 2, 3, 4, 51, 6, 8], [0, 1, 2, 3, 4, 52, 6, 9]
    client = dict(actor_process=101, actor_task=201, actor_epoch=3, audit=client_audit)
    peer = dict(actor_process=102, actor_task=202, actor_epoch=4, audit=peer_audit)
    body = bytearray(276)
    body[40:40 + len(oracle.SELECTOR)] = oracle.SELECTOR
    wire = struct.pack('<6I', 0x131513, 300, 4001, 4002, 4003, 0x40000000) + body
    selection = dict(client, server_namespace_pid=501, start_ticks=10001, wire_hex=wire.hex())
    rows = []

    def append(stage, **fields):
        rows.append(dict(stage=stage, ns=100 + len(rows), **fields))

    for actor, pid, start in ((client, 501, 10001), (peer, 502, 10002)):
        append('process-epoch', process=actor['actor_process'], task=actor['actor_task'],
               epoch=actor['actor_epoch'], audit_pid=actor['audit'][5],
               audit_version=actor['audit'][7], server_namespace_pid=pid,
               start_ticks=start, darwin_pid=actor['audit'][5])

    def receiver(actor):
        return dict(receiver_process=actor['actor_process'], receiver_task=actor['actor_task'],
                    receiver_epoch=actor['actor_epoch'], receiver_audit=actor['audit'], receiver_name=7001)

    def event(stage, message, rpc, actor, owner, **extra):
        fields = dict(message=message, kmsg_address=8001 if message == 1 else 8002,
                      rpc=rpc, thread=9000 + rpc, options=1 if rpc in (1, 3) else 0x102,
                      send_size=300 if rpc in (1, 3) else 0, receive_size=512 if rpc in (2, 4) else 0,
                      receive_name=7001 if rpc in (2, 4) else 0, timeout=1000, priority=0,
                      result=0, id=0x40000000 if message == 1 else 0x76543210,
                      bits=0x131513 if message == 1 else 18, size=300,
                      remote=4001 if message == 1 else 7001, local=4002 if message == 1 else 0,
                      voucher=4003 if message == 1 else 0, selector='mapdb-v1', request=1,
                      role='request' if message == 1 else 'reply-candidate',
                      destination_token=11 if message == 1 else 12,
                      destination_object=6001 if message == 1 else 6002,
                      reply_port_token=12, reply_port_object=6002, reply_right_token=21,
                      **actor, **receiver(owner))
        fields.update(extra)
        append(stage, **fields)

    def returns(rpc, actor):
        context = dict(rpc=rpc, thread=9000 + rpc, options=1 if rpc in (1, 3) else 0x102,
                       send_size=300 if rpc in (1, 3) else 0, receive_size=512 if rpc in (2, 4) else 0,
                       receive_name=7001 if rpc in (2, 4) else 0, timeout=1000, priority=0,
                       result=0, **actor)
        if rpc in (1, 3):
            append('send-return', **context)
        append('rpc-return', **context)

    for stage in ('copied-user-header', 'copyin-result', 'translated-destination', 'posting-destination', 'enqueued'):
        event(stage, 1, 1, client, peer,
              **(dict(wire_hex=wire.hex(), wire_size=300, bytes_complete=True) if stage == 'copied-user-header' else {}))
    returns(1, client)
    event('removed-from-queue', 1, 2, peer, peer)
    event('receive-selected', 1, 2, peer, peer)
    binding = dict(space=1101, entry=1102, entry_bits=0x12340000,
                   right_name=7001, name_generation=4, port_object=6002, disposition=18)
    event('reply-right-copyout', 1, 2, peer, peer, **binding)
    event('rights-copyout-result', 1, 2, peer, peer)
    event('user-copyout-result', 1, 2, peer, peer)
    append('retire', message=1)
    returns(2, peer)
    append('reply-right-entry-invalidated', reply_right_token=21, reply_port_token=12,
           bracket=31, reason='entry-modified', **binding)
    for stage in ('copied-user-header', 'copyin-result', 'translated-destination', 'posting-destination', 'assigned-waiting-receiver'):
        if stage == 'translated-destination':
            event('reply-right-consumed', 2, 3, peer, client, bracket=31,
                  locked_copyin_bracket=True, **binding)
        event(stage, 2, 3, peer, client)
    returns(3, peer)
    for stage in ('receive-selected', 'rights-copyout-result', 'user-copyout-result'):
        if stage == 'rights-copyout-result':
            append('reply-right-retired', reply_right_token=21, reply_port_token=12,
                   port_object=6002, request=1, consuming_message=2,
                   reason='destination-copyout-consumed')
        event(stage, 2, 4, client, client,
              **(dict(reply_right_token=None) if stage != 'receive-selected' else {}))
    append('retire', message=2)
    returns(4, client)
    return rows, selection


class MapdbOracleTests(unittest.TestCase):
    def setUp(self):
        self.rows, self.selection = synthetic_trace()
        self.hashes = dict(trace_sha256='a' * 64, state_sha256='b' * 64)
        self.closure = dict(self.hashes, quiescent=True, authenticated_shutdown=True)

    def check(self, rows=None, **changes):
        rows = copy.deepcopy(self.rows if rows is None else rows)
        for index, row in enumerate(rows):
            row['ns'] = 100 + index
        state = [oracle.MAGIC, 1, 65536, len(rows), 0, 3, 1, 900_000_000_001]
        state_changes = changes.pop('state_changes', {})
        for k, v in state_changes.items():
            state[k] = v
        return oracle.check(rows, state, changes.pop('selection', self.selection),
                            changes.pop('closure', self.closure), changes.pop('input_hashes', self.hashes))

    def row(self, stage, message=1):
        return next(r for r in self.rows if r['stage'] == stage and r.get('message') == message)

    def assert_unqualified(self, value):
        self.assertFalse(value['roundtrip_qualified'], value)
        self.assertNotEqual(value['verdict'], 'pass', value)

    def test_synthetic_roundtrip_control_requires_real_join_fields(self):
        value = self.check()
        self.assertEqual(value['verdict'], 'pass', value)
        self.assertEqual(value['facts']['current_receiver']['task'], 202)
        self.assertEqual(value['facts']['reply_routing']['destination_token'], 12)
        self.assertEqual(value['facts']['application_completion'], 'UNKNOWN')

    def test_no_receipt_is_parse_only_and_inconclusive(self):
        self.assert_unqualified(self.check(closure=None))

    def test_shutdown_alone_does_not_prove_quiescence(self):
        self.closure['quiescent'] = False
        self.assert_unqualified(self.check())

    def test_closure_receipt_bound_to_exact_files(self):
        self.closure['trace_sha256'] = 'c' * 64
        self.assert_unqualified(self.check())

    def test_missing_full_wire_and_complete_flag(self):
        for field in ('wire_hex', 'wire_size', 'bytes_complete'):
            with self.subTest(field=field):
                rows = copy.deepcopy(self.rows)
                next(r for r in rows if r['stage'] == 'copied-user-header').pop(field)
                self.assert_unqualified(self.check(rows))

    def test_exact_bytes_exclude_same_selector_with_changed_payload(self):
        begin = self.row('copied-user-header')
        raw = bytearray.fromhex(begin['wire_hex'])
        raw[-1] ^= 1
        begin['wire_hex'] = raw.hex()
        self.assert_unqualified(self.check())

    def test_wire_header_must_agree_with_emitted_fields(self):
        self.row('copied-user-header')['remote'] += 1
        self.assertEqual(self.check()['verdict'], 'fail')

    def test_selector_must_be_in_body_and_nul_terminated(self):
        for wire in ('00' * 300, self.selection['wire_hex'].replace('723a00', '723a01')):
            with self.subTest(wire=wire[-12:]):
                self.assert_unqualified(self.check(selection=dict(self.selection, wire_hex=wire)))

    def test_current_tuple_required_not_just_pid(self):
        for field in ('actor_task', 'actor_epoch', 'audit', 'start_ticks'):
            with self.subTest(field=field):
                selection = dict(self.selection)
                selection.pop(field)
                self.assertEqual(self.check(selection=selection)['verdict'], 'invalid')

    def test_stale_audit_or_task_generation_cannot_join(self):
        for key in ('task', 'epoch', 'audit_version', 'start_ticks'):
            with self.subTest(key=key):
                rows = copy.deepcopy(self.rows)
                rows[0][key] += 1
                self.assert_unqualified(self.check(rows))

    def test_peer_generation_change_between_translation_and_delivery(self):
        position = self.rows.index(self.row('receive-selected'))
        change = dict(self.rows[1], epoch=5, audit_version=10)
        self.rows.insert(position, change)
        self.assert_unqualified(self.check())

    def test_task_disappearance_does_not_imply_delivery(self):
        position = self.rows.index(self.row('receive-selected'))
        self.rows.insert(position, dict(stage='task-retired', ns=0, task=202, epoch=4))
        self.assert_unqualified(self.check())

    def test_name_reuse_other_task_cannot_identify_peer(self):
        self.row('receive-selected')['actor_task'] = 203
        self.assert_unqualified(self.check())

    def test_missing_current_posting_owner_is_unknown(self):
        self.row('posting-destination')['receiver_task'] = None
        self.assert_unqualified(self.check())

    def test_same_id_and_endpoint_without_selected_bytes_is_excluded(self):
        self.row('copied-user-header')['wire_hex'] = '00' * 300
        self.assertIsNone(self.check()['facts']['selected_message'])

    def test_reply_id_is_irrelevant_actual_destination_token_is_required(self):
        self.row('translated-destination', 2)['destination_token'] = 13
        self.assert_unqualified(self.check())

    def test_null_reply_capability_is_only_endpoint_candidate(self):
        for row in self.rows:
            if row.get('message') == 2:
                row['reply_right_token'] = None
        value = self.check()
        self.assert_unqualified(value)
        self.assertIsNotNone(value['facts']['reply_routing'])
        self.assertEqual(value['facts']['reply_capability_continuity'], 'UNKNOWN')

    def test_destroyed_and_reused_right_to_same_port_is_unqualified(self):
        # Actual destruction invalidates the entry binding; it does not claim
        # that a capability in a different kmsg was terminally retired. A
        # later name/entry/port coincidence cannot recreate the old bracket.
        changed = next(r for r in self.rows if r['stage'] == 'reply-right-entry-invalidated')
        changed['bracket'] = None
        changed['entry_object'] = 0
        value = self.check()
        self.assert_unqualified(value)
        self.assertEqual(value['facts']['reply_capability_continuity'], 'UNKNOWN')

    def test_name_and_token_assertion_without_witnessed_consumption_is_unknown(self):
        self.rows.remove(self.row('reply-right-consumed', 2))
        self.assert_unqualified(self.check())

    def test_consumption_requires_actual_locked_success_bracket(self):
        for field, wrong in (('locked_copyin_bracket', False), ('disposition', 17),
                             ('bracket', None), ('rpc', 999), ('message', 999)):
            with self.subTest(field=field):
                rows = copy.deepcopy(self.rows)
                row = next(r for r in rows if r['stage'] == 'reply-right-consumed')
                row[field] = wrong
                self.assert_unqualified(self.check(rows))

    def test_locked_consumption_must_preserve_exact_copyout_entry(self):
        for field in ('space', 'entry', 'entry_bits', 'right_name', 'name_generation', 'port_object'):
            with self.subTest(field=field):
                rows = copy.deepcopy(self.rows)
                row = next(r for r in rows if r['stage'] == 'reply-right-consumed')
                row[field] += 1
                self.assert_unqualified(self.check(rows))

    def test_earlier_unmatched_entry_modification_prevents_reuse_join(self):
        row = next(r for r in self.rows if r['stage'] == 'reply-right-entry-invalidated')
        row['bracket'] = None
        self.assert_unqualified(self.check())

    def test_invalidation_bracket_cannot_be_reused_or_skipped(self):
        for wrong in (32, None):
            with self.subTest(wrong=wrong):
                rows = copy.deepcopy(self.rows)
                next(r for r in rows if r['stage'] == 'reply-right-entry-invalidated')['bracket'] = wrong
                self.assert_unqualified(self.check(rows))
        self.rows = [r for r in self.rows if r['stage'] != 'reply-right-entry-invalidated']
        self.assert_unqualified(self.check())

    def test_postmutation_entry_bits_and_object_are_observations(self):
        row = next(r for r in self.rows if r['stage'] == 'reply-right-entry-invalidated')
        row['entry_bits'] = 0
        row['entry_object'] = 0
        self.assertEqual(self.check()['verdict'], 'pass')

    def test_entry_registration_is_real_not_only_copyout_name(self):
        self.row('reply-right-copyout').pop('entry')
        self.assert_unqualified(self.check())

    def test_capability_retirement_requires_actual_destination_consumption(self):
        row = next(r for r in self.rows if r['stage'] == 'reply-right-retired')
        row['reason'] = 'entry-modified'
        self.assert_unqualified(self.check())

    def test_capability_consumption_targets_actual_reply_kmsg(self):
        row = next(r for r in self.rows if r['stage'] == 'reply-right-retired')
        row['consuming_message'] = 999
        self.assert_unqualified(self.check())

    def test_capability_retirement_cannot_be_guessed_at_send_time(self):
        row = next(r for r in self.rows if r['stage'] == 'reply-right-retired')
        self.rows.remove(row)
        self.rows.insert(self.rows.index(self.row('posting-destination', 2)), row)
        self.assert_unqualified(self.check())

    def test_pending_copied_out_right_needs_no_fabricated_retirement(self):
        cut = next(i for i, r in enumerate(self.rows) if r['stage'] == 'reply-right-entry-invalidated')
        value = self.check(self.rows[:cut])
        self.assertEqual(value['verdict'], 'inconclusive', value)
        self.assertFalse(value['failures'], value)
        self.assertIsNotNone(value['facts']['request_delivery'])
        self.assertIsNone(value['facts']['reply_routing'])

    def test_repeated_identical_bytes_remain_ambiguous_without_attempt_token(self):
        row = copy.deepcopy(self.row('copied-user-header'))
        row.update(message=3, request=3, kmsg_address=8003, rpc=0)
        self.rows += [row, dict(stage='retire', ns=0, message=3)]
        self.assert_unqualified(self.check())

    def test_ambiguous_shared_reply_port_never_chooses_a_request(self):
        route = self.row('translated-destination', 2)
        route['request'] = None
        route['request_candidates'] = [1, 99]
        self.assert_unqualified(self.check())

    def test_reply_from_wrong_actor_generation_is_unknown(self):
        self.row('translated-destination', 2)['actor_epoch'] = 99
        self.assert_unqualified(self.check())

    def test_reply_to_wrong_client_generation_is_unknown(self):
        self.row('translated-destination', 2)['receiver_epoch'] = 99
        self.assert_unqualified(self.check())

    def test_reply_capability_copyout_is_required(self):
        self.rows.remove(self.row('reply-right-copyout'))
        self.assert_unqualified(self.check())

    def test_live_shared_port_needs_no_fake_retirement(self):
        self.assertEqual(self.check()['verdict'], 'pass')

    def test_retired_port_address_reuse_gets_distinct_token(self):
        self.rows += [dict(stage='port-retired', ns=0, port_token=11, port_object=6001),
                      dict(stage='receive-right-cleared', ns=0, destination_token=31,
                           destination_object=6001)]
        self.assertEqual(self.check()['verdict'], 'pass')

    def test_address_reuse_without_shared_object_retirement_fails(self):
        self.rows.append(dict(stage='receive-right-cleared', ns=0, destination_token=31,
                              destination_object=6001))
        self.assertEqual(self.check()['verdict'], 'fail')

    def test_port_token_used_after_actual_retirement_fails(self):
        position = self.rows.index(self.row('receive-selected'))
        self.rows.insert(position, dict(stage='port-retired', ns=0, port_token=11, port_object=6001))
        self.assertEqual(self.check()['verdict'], 'fail')

    def test_kmsg_address_reuse_after_retire_is_legal(self):
        for r in self.rows:
            if r.get('message') == 2 and 'kmsg_address' in r:
                r['kmsg_address'] = 8001
        self.assertEqual(self.check()['verdict'], 'pass')

    def test_overlapping_kmsg_address_reuse_fails(self):
        self.rows.remove(next(r for r in self.rows if r['stage'] == 'retire' and r['message'] == 1))
        for r in self.rows:
            if r.get('message') == 2 and 'kmsg_address' in r:
                r['kmsg_address'] = 8001
        self.assertEqual(self.check()['verdict'], 'fail')

    def test_drop_limit_deadline_and_errors_are_inconclusive(self):
        for end in (1, 2, 4, 5):
            with self.subTest(end=end):
                changes = {5: end}
                if end == 1:
                    changes[2] = len(self.rows)
                if end:
                    changes[4] = 1
                self.assertEqual(self.check(state_changes=changes)['verdict'], 'inconclusive')

    def test_armed_state_requires_external_shutdown_and_quiescence(self):
        self.assertEqual(self.check(state_changes={5: 0})['verdict'], 'pass')
        self.assertEqual(self.check(state_changes={5: 0}, closure=None)['verdict'], 'inconclusive')

    def test_reply_capability_copyout_is_receiver_only(self):
        row = self.row('reply-right-copyout')
        for field in ('actor_process', 'actor_task', 'actor_epoch', 'audit'):
            row.pop(field)
        self.assertEqual(self.check()['verdict'], 'pass')

    def test_task_disappearance_without_epoch_is_effective(self):
        position = self.rows.index(self.row('receive-selected'))
        self.rows.insert(position, dict(stage='task-retired', ns=0, task=202))
        self.assert_unqualified(self.check())

    def test_source_task_retired_process_epoch_shape(self):
        position = self.rows.index(self.row('receive-selected'))
        self.rows.insert(position, dict(stage='task-retired', ns=0, task=202, process=102, epoch=4))
        self.assert_unqualified(self.check())

    def test_retirement_after_observed_roundtrip_does_not_erase_observation(self):
        self.rows.append(dict(stage='task-retired', ns=0, task=202, process=102, epoch=4))
        self.assertEqual(self.check()['verdict'], 'pass')

    def test_translation_cannot_silently_change_sender_task(self):
        self.row('translated-destination')['actor_task'] = 202
        self.assert_unqualified(self.check())

    def test_selected_message_identity_and_order_must_be_continuous(self):
        self.row('receive-selected')['id'] += 1
        self.assertEqual(self.check()['verdict'], 'fail')
        self.setUp()
        first = self.rows.index(self.row('posting-destination'))
        second = self.rows.index(self.row('receive-selected'))
        self.rows[first], self.rows[second] = self.rows[second], self.rows[first]
        self.assertEqual(self.check()['verdict'], 'fail')

    def test_invalid_state_count_magic_and_version_fail_closed(self):
        for changes in ({0: 0}, {1: 2}, {3: 0}, {2: 0}, {5: 1}, {7: 0}):
            with self.subTest(changes=changes):
                self.assertEqual(self.check(state_changes=changes)['verdict'], 'invalid')

    def test_actual_blocked_timeout_final_is_preserved(self):
        # A separate real final would have these actual options/results. These
        # synthetic records test decoding, not backend timeout eligibility.
        self.rows.append(dict(stage='rpc-return', ns=0, rpc=99, thread=9999,
                              options=0x102, send_size=0, receive_size=512,
                              receive_name=71, timeout=7, priority=0, result=0x10004003))
        value = self.check()
        self.assertEqual(value['verdict'], 'pass', value)
        self.assertEqual(value['facts']['closure']['finals'], 5)

    def test_missing_actual_continuation_final_cannot_pass(self):
        self.rows = [r for r in self.rows if not (r['stage'] == 'rpc-return' and r['rpc'] == 2)]
        self.assert_unqualified(self.check())

    def test_send_success_alone_is_not_receive_success(self):
        self.rows = [r for r in self.rows if r.get('rpc') not in (2, 4) and r.get('message') != 2]
        self.assert_unqualified(self.check())

    def test_duplicate_final_and_overwritten_error_fail(self):
        self.rows.append(dict(next(r for r in self.rows if r['stage'] == 'rpc-return' and r['rpc'] == 4)))
        self.assertEqual(self.check()['verdict'], 'fail')
        self.setUp()
        self.row('user-copyout-result')['result'] = 0x10004001
        self.assertEqual(self.check()['verdict'], 'fail')

    def test_full_deadline600_plus_headroom_accepted(self):
        self.assertEqual(self.check(state_changes={7: 900_000_000_001})['verdict'], 'pass')
        self.assertEqual(self.check(state_changes={7: 3601_000_000_001})['verdict'], 'invalid')

    def test_cli_is_offline_and_cannot_promote_unreceipted_trace(self):
        with tempfile.TemporaryDirectory(prefix='mapdb-oracle-', dir='/mnt/DATA/xsim-linux-cache') as directory:
            path = Path(directory)
            trace, selection = path / 'trace.jsonl', path / 'selected.json'
            trace.write_text(''.join(json.dumps(dict(r, ns=100+i))+'\n' for i, r in enumerate(self.rows)))
            Path(str(trace)+'.state').write_bytes(struct.pack('<8Q', oracle.MAGIC, 1, 65536,
                                                             len(self.rows), 0, 3, 1, 900_000_000_001))
            selection.write_text(json.dumps(self.selection))
            run = subprocess.run([sys.executable, str(ROOT / 'tools/mapdb_mach_correlation_oracle.py'),
                                  str(trace), '--selection', str(selection)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 2, run.stderr)
            self.assertFalse(json.loads(run.stdout)['roundtrip_qualified'])


if __name__ == '__main__':
    unittest.main()
