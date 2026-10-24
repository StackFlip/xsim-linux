"""Offline lifecycle contract controls. Never reinterpret the frozen v1 trace.

The new oracle is handed off with its worker prep until the integrator installs
it. MAPDB_LIFECYCLE_ORACLE_V2 can point at the integrated standalone oracle.
"""
import copy
import importlib.util
import os
from pathlib import Path
import struct
import unittest

ROOT = Path(__file__).resolve().parents[1]
PREP = Path('/mnt/DATA/xsim-linux-cache/native-mapdb-routing-contract-20261024-r2/lifecycle-prep')


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


DEFAULT_ORACLE = ROOT / 'tools/mapdb_mach_correlation_oracle_v2.py'
if not DEFAULT_ORACLE.exists():
    DEFAULT_ORACLE = PREP / 'mapdb_mach_correlation_oracle_v2.py'
oracle = load('mapdb_lifecycle_v2', Path(os.environ.get(
    'MAPDB_LIFECYCLE_ORACLE_V2', DEFAULT_ORACLE)))
legacy = load('mapdb_lifecycle_v1_controls', ROOT / 'tests/test_mapdb_mach_correlation.py')


def synthetic_v2():
    """Build a new authored v2 control from the existing authored wire helper.

    This helper never opens or transforms a real capture.
    """
    rows, selection = legacy.synthetic_trace()
    for row in rows:
        row['mapdb_schema_version'] = 2
        if row.get('selector') != 'mapdb-v1':
            continue
        stage = row['stage']
        if row['message'] == 1 and stage in ('copied-user-header', 'copyin-result'):
            row.update(destination_token=None, destination_object=0,
                       reply_port_token=None, reply_port_object=None, reply_right_token=None)
        row['destination_reference_object'] = row['destination_object'] or None
        row['destination_reference_kind'] = (
            'UNKNOWN' if row['destination_token'] is None else
            'ACTIVE' if stage in ('translated-destination', 'posting-destination') else 'HISTORICAL')
        row['reply_port_reference_kind'] = (
            'UNKNOWN' if row['reply_port_token'] is None else
            'ACTIVE' if stage == 'translated-destination' and row['role'] == 'request' else 'HISTORICAL')
    return rows, selection


class LifecycleContractV2Tests(unittest.TestCase):
    def setUp(self):
        self.rows, self.selection = synthetic_v2()
        self.hashes = dict(trace_sha256='a' * 64, state_sha256='b' * 64)
        self.closure = dict(self.hashes, quiescent=True, authenticated_shutdown=True)

    def check(self, rows=None, end=3, dropped=0, limit=65536):
        rows = copy.deepcopy(self.rows if rows is None else rows)
        for i, row in enumerate(rows):
            row['ns'] = 100 + i
        state = [oracle.MAGIC, 1, limit, len(rows), dropped, end, 1, 900_000_000_001]
        return oracle.check(rows, state, self.selection, self.closure, self.hashes)

    def row(self, stage, message=1):
        return next(r for r in self.rows if r['stage'] == stage and r.get('message') == message)

    def assert_failed(self, value, text):
        self.assertEqual(value['verdict'], 'fail', value)
        self.assertTrue(any(text in e for e in value['failures']), value)
        self.assertFalse(value['roundtrip_qualified'])

    def receive_state(self):
        translated = self.row('translated-destination')
        row = dict(stage='receive-state', mapdb_schema_version=2,
                   port_token=translated['destination_token'],
                   port_object=translated['destination_reference_object'],
                   observation_site='translation-after-route', receive_active=True,
                   receive_name_raw=0, receive_kind='in-transit', receive_space=None,
                   receive_space_task_raw=None, receive_destination_raw=98765,
                   receive_kotype=0, owner_identity='UNKNOWN')
        at = self.rows.index(translated) + 1
        self.rows.insert(at, row)
        return row

    def test_raw_receive_state_keeps_owner_unknown(self):
        self.receive_state()
        value = self.check()
        self.assertEqual(value['verdict'], 'pass', value)
        self.assertEqual(value['facts']['application_completion'], 'UNKNOWN')

    def test_raw_receive_state_rejects_retired_active_port(self):
        row = self.receive_state()
        at = self.rows.index(row)
        self.rows.insert(at, dict(stage='port-retired', mapdb_schema_version=2,
                                  port_token=row['port_token'], port_object=row['port_object']))
        self.assert_failed(self.check(), 'ACTIVE port token used after retirement')

    def test_unnamed_union_cannot_be_claimed_as_receive_space(self):
        row = self.receive_state()
        row.update(receive_space=98765, receive_destination_raw=None)
        self.assert_failed(self.check(), 'unnamed receive union interpreted as space')

    def test_task_address_and_local_epoch_reuse_in_another_process(self):
        current = next(r for r in self.rows if r['stage'] == 'process-epoch' and r['process'] == 102)
        old = dict(current, process=999, server_namespace_pid=999, start_ticks=999)
        self.rows[0:0] = [old, dict(stage='task-retired', mapdb_schema_version=2,
                                   process=999, task=current['task'], epoch=current['epoch'])]
        value = self.check()
        self.assertEqual(value['verdict'], 'pass', value)

    def test_current_process_task_retirement_still_blocks_receiver_proof(self):
        at = self.rows.index(self.row('translated-destination'))
        self.rows.insert(at, dict(stage='task-retired', mapdb_schema_version=2,
                                  process=102, task=202, epoch=4))
        value = self.check()
        self.assertFalse(value['roundtrip_qualified'], value)
        self.assertIsNone(value['facts']['current_receiver'])

    def historical_after_retirement(self):
        # A new synthetic post-copyout cleanup event keeps its endpoint history.
        old = copy.deepcopy(self.row('user-copyout-result', 2))
        old.update(stage='removed-from-queue', rpc=0, destination_object=0,
                   destination_reference_kind='HISTORICAL', reply_port_reference_kind='HISTORICAL')
        at = next(i for i, r in enumerate(self.rows) if r['stage'] == 'retire' and r['message'] == 2)
        self.rows[at:at] = [dict(stage='port-retired', mapdb_schema_version=2,
                                port_token=12, port_object=6002), old]
        return old

    def test_new_synthetic_roundtrip_still_qualifies_transport_only(self):
        value = self.check()
        self.assertEqual(value['verdict'], 'pass', value)
        self.assertEqual(value['facts']['application_completion'], 'UNKNOWN')

    def test_cached_history_after_retirement_does_not_revive_port(self):
        self.historical_after_retirement()
        self.assertEqual(self.check()['verdict'], 'pass')

    def test_actual_active_destination_after_retirement_rejected(self):
        at = self.rows.index(self.row('posting-destination'))
        self.rows.insert(at, dict(stage='port-retired', mapdb_schema_version=2,
                                  port_token=11, port_object=6001))
        self.assert_failed(self.check(), 'ACTIVE port token used after retirement')

    def test_actual_active_reply_after_retirement_rejected(self):
        self.rows.insert(self.rows.index(self.row('translated-destination')) + 1,
                         dict(stage='port-retired', mapdb_schema_version=2, port_token=12, port_object=6002))
        # A second current reply snapshot is an actual stale ACTIVE reference.
        r = copy.deepcopy(self.row('translated-destination'))
        r['rpc'] = 0
        self.rows.insert(self.rows.index(self.row('posting-destination')), r)
        self.assert_failed(self.check(), 'ACTIVE port token used after retirement')

    def test_active_snapshot_cannot_be_downgraded_to_history(self):
        self.row('posting-destination')['destination_reference_kind'] = 'HISTORICAL'
        self.assert_failed(self.check(), 'reference kind contradicts hook provenance')

    def test_historical_wrong_object_rejected(self):
        self.historical_after_retirement()['reply_port_object'] = 7777
        self.assert_failed(self.check(), 'historical port token changed object address')

    def test_historical_unknown_token_rejected(self):
        self.historical_after_retirement()['reply_port_token'] = 9999
        self.assert_failed(self.check(), 'unknown historical port token')

    def test_active_unknown_token_cannot_be_introduced_at_posting(self):
        self.row('posting-destination')['destination_token'] = 9999
        self.assert_failed(self.check(), 'unknown ACTIVE port token')

    def test_historical_known_other_token_cannot_replace_message_endpoint(self):
        row = self.row('enqueued')
        row.update(destination_token=12, destination_reference_object=6002)
        self.assert_failed(self.check(), 'message endpoint provenance changed')

    def test_history_survives_address_reuse_without_overwriting_new_live_token(self):
        self.historical_after_retirement()
        index = next(i for i,r in enumerate(self.rows) if r['stage']=='port-retired') + 1
        newer = copy.deepcopy(self.row('translated-destination', 2))
        newer.update(message=3, kmsg_address=8003, rpc=0, destination_token=13,
                     reply_port_token=None, reply_port_object=None, reply_right_token=None,
                     reply_port_reference_kind='UNKNOWN')
        # Add a separate message lifetime that introduces the reused object.
        begin = copy.deepcopy(newer)
        begin.update(stage='copied-user-header', destination_reference_kind='UNKNOWN',
                     destination_token=None, destination_reference_object=None, destination_object=0)
        self.rows[index:index] = [begin, newer, dict(stage='retire', mapdb_schema_version=2, message=3)]
        # A later ACTIVE observation of token13 must still find the new binding.
        # No actual reply result can be claimed from this added partial message.
        # The later ACTIVE token13 observation must still find the new binding
        # after token12's HISTORICAL observation of that same reused address.
        index = next(i for i,r in enumerate(self.rows) if r['stage']=='retire' and r['message']==2)
        self.rows.insert(index, dict(stage='receive-right-cleared', mapdb_schema_version=2,
                                     port_token=13, port_object=6002))
        value = self.check()
        self.assertFalse(value['failures'], value)
        self.assertFalse(value['invalid'], value)

    def test_unknown_is_explicit_and_cannot_carry_token(self):
        self.row('copied-user-header')['destination_reference_object'] = 6001
        self.assert_failed(self.check(), 'UNKNOWN reference carries a token/object')

    def test_known_endpoint_cannot_disappear_into_unknown(self):
        self.row('enqueued').update(destination_token=None, destination_reference_object=None,
                                    destination_reference_kind='UNKNOWN')
        self.assert_failed(self.check(), 'message endpoint provenance disappeared')

    def test_wrong_active_snapshot_object_rejected(self):
        self.row('posting-destination')['destination_object'] = 6002
        self.assert_failed(self.check(), 'ACTIVE destination differs from hook object')

    def test_missing_kind_and_selector_cannot_bypass_validation(self):
        for key in ('destination_reference_kind', 'selector'):
            with self.subTest(key=key):
                rows = copy.deepcopy(self.rows)
                next(r for r in rows if r['stage']=='enqueued').pop(key)
                self.assertNotEqual(self.check(rows)['verdict'], 'pass')

    def test_v1_and_mixed_schema_are_invalid_without_reinterpretation(self):
        for version in (None, 1, True, '2', 3):
            with self.subTest(version=version):
                rows = copy.deepcopy(self.rows)
                rows[0]['mapdb_schema_version'] = version
                self.assertEqual(self.check(rows)['verdict'], 'invalid')

    def test_limit_deadline_and_drops_remain_inconclusive(self):
        for end,dropped,limit in ((1,3,len(self.rows)),(2,5,65536)):
            with self.subTest(end=end):
                self.assertEqual(self.check(end=end,dropped=dropped,limit=limit)['verdict'], 'inconclusive')

    def test_wire_selector_bits_size_and_nul_stay_exact(self):
        for offset in (0,4,20,24+40+len(oracle.SELECTOR)-1):
            with self.subTest(offset=offset):
                wire=bytearray.fromhex(self.selection['wire_hex'])
                wire[offset] ^= 1
                self.selection['wire_hex']=wire.hex()
                self.assertEqual(self.check()['verdict'],'invalid')
                self.rows,self.selection=synthetic_v2()

    def test_old_oracle_still_rejects_stale_reference_in_old_schema(self):
        rows, selection = legacy.synthetic_trace()
        stale=copy.deepcopy(next(r for r in rows if r['stage']=='user-copyout-result' and r['message']==2))
        stale.update(stage='removed-from-queue', rpc=0, destination_object=0)
        index=next(i for i,r in enumerate(rows) if r['stage']=='retire' and r['message']==2)
        rows[index:index]=[dict(stage='port-retired',port_token=12,port_object=6002),stale]
        for i,r in enumerate(rows):r['ns']=100+i
        state=[oracle.MAGIC,1,65536,len(rows),0,3,1,900_000_000_001]
        value=legacy.oracle.check(rows,state,selection,self.closure,self.hashes)
        self.assertEqual(value['verdict'],'fail',value)
        self.assertTrue(any('port token used after retirement' in f for f in value['failures']))


if __name__ == '__main__':
    unittest.main()
