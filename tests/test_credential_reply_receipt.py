"""Synthetic user-wire/state/copyout snapshots; no container or observer dependency."""

import copy
import json
import struct
import unittest

from tools import credential_reply_receipt as receipt


NDR = b'\0\0\0\0\1\0\0\0'


def request(first=16, operation=18, address=0x123456789abcdef0, second=0, extra=0):
    return struct.pack('<6I8sIIIQQ', 0x1513, 60, 0x103, 0x207, 0, 716210,
                       NDR, operation, first, second, address, extra)


def reply(result=0, value=2, mig=0):
    return struct.pack('<6I8siiI', 0x12, 44, 0, 0x207, 0, 716310,
                       NDR, mig, result, value)


def replace(data, offset, value, fmt='I'):
    data = bytearray(data)
    struct.pack_into('<'+fmt, data, offset, value)
    return bytes(data)


def credential(count=2, flags=3, origin=1):
    # Distinct IDs and all 16 group slots expose offset/width mistakes.
    return struct.pack('<27I', 101, 102, 103, 201, 202, 203, 1, count,
                       *range(202, 218), 0xffffff9b, flags, origin)


def context():
    return dict(identity=dict(host_pid=101, host_start='123456', host_tid=102,
                              guest_pid=11, guest_tid=12, audit_generation=13), sequence=7)


def state(count=2, selected='process', flags=3, origin=1, wire=None):
    decoded = receipt.decode_request(request() if wire is None else wire)
    return dict(context=context(), selected=selected, task_active=True,
                arguments={k: decoded[k] for k in receipt.ARGUMENT_FIELDS},
                credential=credential(count, flags, origin))


def capture(wire=None, response=None, selected=None, **kwargs):
    return receipt.credential_receipt(request() if wire is None else wire,
                                      reply() if response is None else response,
                                      request_context=context(), reply_context=context(),
                                      server_state=selected, **kwargs)


class CredentialReplyReceiptTests(unittest.TestCase):
    def test_request_exact_60_byte_layout_and_64_bit_addresses(self):
        data = request(first=0xffffffff, second=0x99887766, extra=0xfedcba9876543210)
        self.assertEqual(len(data), 60)
        decoded = receipt.decode_request(data)
        self.assertTrue(decoded['getgroups_layout'])
        self.assertEqual(decoded['header'], dict(bits=0x1513, size=60, remote=0x103,
                                                local=0x207, voucher=0, id=716210))
        self.assertEqual(decoded['operation'], 18)
        self.assertEqual(decoded['first'], 0xffffffff)
        self.assertEqual(decoded['capacity_signed'], -1)
        self.assertEqual(decoded['second'], 0x99887766)
        self.assertEqual(decoded['address'], 0x123456789abcdef0)
        self.assertEqual(decoded['extra'], 0xfedcba9876543210)

    def test_valid_unsupported_reply_is_server_status_but_state_is_absent(self):
        decoded = capture(response=reply(-45, 0))
        result = decoded['reply']
        self.assertEqual((result['transport_status'], result['mig_status'],
                          result['operation_status'], result['returned_value']), (0, 0, -45, 0))
        self.assertEqual(result['validation'], 'accepted')
        self.assertEqual(result['getgroups_return'], -45)
        self.assertFalse(result['destroy_message'])
        self.assertEqual(len(result['checks']), 6)
        self.assertEqual(decoded['server_state']['join']['status'], 'unproved')
        self.assertEqual(decoded['server_state']['source_consistency']['reason'], 'absent_state')
        self.assertNotIn('UNKNOWN', json.dumps(decoded))

    def test_each_installed_client_rejection_in_actual_short_circuit_order(self):
        cases = ((20, 716309, 'I', 'id'), (8, 1, 'I', 'remote'),
                 (0, 0x80000012, 'I', 'complex_bit'), (4, 52, 'I', 'size'),
                 (28, 0, 'B', 'ndr[4]'), (32, -300, 'i', 'mig_status'))
        for index, (offset, value, fmt, field) in enumerate(cases):
            with self.subTest(field=field):
                wire = replace(reply(-45, 0xfeedbeef), offset, value, fmt)
                decoded = capture(response=wire, selected=state(count=0, origin=0))
                result = decoded['reply']
                self.assertEqual(result['validation'], 'rejected')
                self.assertFalse(result['server_fields_usable'])
                self.assertEqual(result['rejection'], field)
                self.assertEqual(result['getgroups_return'], -45)
                self.assertEqual(result['operation_status'], -45)  # retained, unusable
                self.assertEqual(result['returned_value'], 0xfeedbeef)
                self.assertTrue(result['destroy_message'])
                self.assertEqual(len(result['checks']), index+1)
                self.assertEqual(decoded['server_state']['source_consistency'],
                                 dict(status='unproved', reason='reply_not_accepted'))
        doubly_bad = replace(replace(reply(), 20, 0), 8, 1)
        self.assertEqual(receipt.decode_reply(doubly_bad)['rejection'], 'id')

    def test_unchecked_header_ndr_trailer_and_body_values_are_not_rejections(self):
        wire = bytearray(reply(7, 0xffffffff))
        for offset in (12, 16):
            struct.pack_into('<I', wire, offset, 0xffffffff)
        struct.pack_into('<I', wire, 0, 0x7fffffff)
        for offset in (24, 25, 26, 27, 29, 30, 31):
            wire[offset] = 0xff
        for data in (wire, wire+b'\xff'*8, wire+b'\xa5'*(128-44)):
            result = receipt.decode_reply(data)
            self.assertEqual(result['validation'], 'accepted')
            self.assertEqual(result['getgroups_return'], 7)
            self.assertEqual(result['returned_value'], 0xffffffff)
        result = receipt.decode_reply(reply(0, 0xffffffff))
        self.assertEqual(result['getgroups_return'], 4294967295)
        # GETGROUPS ignores second/extra; these are not additional client checks.
        wire = request(first=0, address=0, second=99, extra=100)
        result = capture(wire, reply(0, 2), state(wire=wire))
        self.assertEqual(result['server_state']['source_consistency']['status'], 'consistent')

    def test_transport_failures_skip_reply_checks_and_keep_all_status_layers(self):
        for status, send, action in ((0x10000002, -65536, 'put'),
                                     (0x10000003, -65536, 'put'),
                                     (0x10000010, -65536, 'put'),
                                     (0x10004003, -65537, 'dealloc'),
                                     (0x10000000, -65537, 'dealloc'),
                                     (-1, -65537, 'dealloc')):
            with self.subTest(status=status):
                result = receipt.decode_reply(reply(-45, 17, mig=4), status)
                self.assertEqual(result['transport_status'], status & 0xffffffff)
                self.assertEqual((result['mig_status'], result['operation_status'],
                                  result['returned_value']), (4, -45, 17))
                self.assertEqual(result['validation'], 'not_executed')
                self.assertEqual(result['checks'], [])
                self.assertEqual(result['send_thread_return'], send)
                self.assertEqual(result['getgroups_return'], -5)
                self.assertEqual(result['reply_port_action'], action)
                self.assertFalse(result['destroy_message'])
        for status in (True, 1 << 32, -(1 << 31)-1):
            with self.assertRaises(ValueError): receipt.decode_reply(b'', status)

    def test_even_accepted_server_sentinels_take_the_actual_wrapper_boundary(self):
        for status, action in ((-65536, 'put'), (-65537, 'dealloc')):
            result = receipt.decode_reply(reply(status, 123))
            self.assertEqual(result['validation'], 'accepted')
            self.assertEqual(result['operation_status'], status)
            self.assertEqual(result['send_thread_return'], status)
            self.assertEqual(result['getgroups_return'], -5)
            self.assertEqual(result['reply_port_action'], action)

    def test_truncated_capture_is_unproved_not_a_new_malformed_branch(self):
        for size in range(44):
            with self.subTest(size=size):
                result = receipt.decode_reply(reply()[:size])
                self.assertEqual(result['validation'], 'unproved')
                self.assertIsNone(result['getgroups_return'])
                self.assertIsNone(result['destroy_message'])
                self.assertIsNone(result['reply_port_action'])
        # A captured earlier real failure is conclusive despite missing later bytes.
        result = receipt.decode_reply(replace(reply(), 20, 0)[:24])
        self.assertEqual(result['rejection'], 'id')
        self.assertEqual(result['getgroups_return'], -45)
        for size in (0, 24, 59):
            self.assertFalse(receipt.decode_request(request()[:size])['getgroups_layout'])
        for function in (receipt.decode_request, receipt.decode_reply, receipt.decode_credential):
            with self.assertRaises(ValueError): function(b'\0'*129)
            with self.assertRaises(TypeError): function('not bytes')

    def test_complete_credential_offsets_origin_flags_and_unused_slots_are_retained(self):
        decoded = receipt.decode_credential(credential(flags=0x80000007, origin=2))
        self.assertEqual(decoded['captured_size'], 108)
        self.assertEqual(decoded['uid'], [101, 102, 103])
        self.assertEqual(decoded['gid'], [201, 202, 203])
        self.assertEqual(decoded['changed'], 1)
        self.assertEqual(decoded['ngroups'], 2)
        self.assertEqual(decoded['groups'], [202, 203])
        self.assertEqual(decoded['group_slots'], list(range(202, 218)))
        self.assertEqual(decoded['gmuid'], 0xffffff9b)
        self.assertEqual(decoded['group_origin'], 2)
        self.assertEqual(decoded['group_origin_label'], 'INITGROUPS')
        self.assertTrue(decoded['nomemberd'])
        self.assertTrue(decoded['membership_known'])
        self.assertTrue(decoded['fork_unresolved'])
        self.assertEqual(decoded['other_flags'], 0x80000000)
        # Unknown flag/origin bits are observations, not invented invalid-state tests.
        decoded = receipt.decode_credential(credential(origin=0xffffffff))
        self.assertEqual(decoded['status'], 'decoded')
        self.assertIsNone(decoded['group_origin_label'])

    def test_unknown_count_and_origin_are_independent_source_fields(self):
        decoded = capture(response=reply(-45, 0), selected=state(count=0, flags=0, origin=3))
        server = decoded['server_state']
        self.assertEqual(server['join']['status'], 'matched_supplied_metadata')
        self.assertEqual(server['credential']['groups'], [])
        self.assertEqual(server['credential']['group_origin_label'], 'SETTID')
        self.assertEqual(server['source_consistency']['branch'], 'selected_count_zero')
        self.assertEqual(server['source_consistency']['status'], 'consistent')
        # An origin enum of 0 is not itself the server's count-zero condition.
        decoded = capture(selected=state(origin=0))
        self.assertEqual(decoded['server_state']['source_consistency']['branch'], 'copyout')
        self.assertEqual(decoded['server_state']['source_consistency']['status'], 'consistent')

    def test_missing_truncated_oversized_and_count_invalid_state_stay_unproved(self):
        for data in (None, b'', credential()[:104], credential()+b'\0',
                     credential(count=17), credential(count=0xffffffff)):
            with self.subTest(size=None if data is None else len(data)):
                selected = state()
                selected['credential'] = data
                result = capture(response=reply(-45, 0), selected=selected)
                self.assertEqual(result['reply']['validation'], 'accepted')
                self.assertEqual(result['server_state']['join']['status'], 'unproved')
                self.assertEqual(result['server_state']['source_consistency']['status'], 'unproved')
        result = receipt.decode_credential(credential(count=17))
        self.assertEqual(result['ngroups'], 17)
        self.assertIsNone(result['groups'])
        self.assertEqual(len(result['group_slots']), 16)

    def test_wrong_request_operation_or_identity_is_not_a_client_reply_rejection(self):
        for wire in (request(operation=17), replace(request(), 20, 716209),
                     replace(request(), 4, 44)):
            result = capture(wire, selected=state(wire=wire))
            self.assertEqual(result['reply']['validation'], 'accepted')
            self.assertEqual(result['server_state']['join']['reason'], 'request_not_getgroups')
        for field in receipt.ARGUMENT_FIELDS:
            selected = state()
            selected['arguments'][field] += 1
            result = capture(selected=selected)
            self.assertEqual(result['reply']['validation'], 'accepted')
            self.assertEqual(result['server_state']['join']['reason'], 'server_arguments_mismatch')

    def test_each_lifetime_identity_and_sequence_must_join_at_both_boundaries(self):
        for boundary in ('reply', 'server'):
            for field in receipt.IDENTITY_FIELDS+('sequence',):
                with self.subTest(boundary=boundary, field=field):
                    reply_context, selected = context(), state()
                    changed = reply_context if boundary == 'reply' else selected['context']
                    if field == 'sequence': changed[field] += 1
                    else: changed['identity'][field] = 'different'
                    result = receipt.credential_receipt(request(), reply(), request_context=context(),
                                                         reply_context=reply_context, server_state=selected)
                    self.assertEqual(result['reply']['validation'], 'accepted')
                    self.assertEqual(result['server_state']['join']['status'], 'unproved')
                    self.assertEqual(result['server_state']['source_consistency']['status'], 'unproved')
                    self.assertIsNone(result['output']['groups_after'])

    def test_missing_context_or_partial_identity_never_matches_by_shared_nulls(self):
        for partial in (None, {}, dict(identity={}), dict(identity=context()['identity']),
                        dict(identity=context()['identity'], sequence=None)):
            result = receipt.credential_receipt(request(), reply(), request_context=partial,
                                                 reply_context=partial, server_state=state())
            self.assertEqual(result['request_reply_join']['status'], 'unproved')
            self.assertEqual(result['server_state']['join']['status'], 'unproved')
        for field in receipt.IDENTITY_FIELDS:
            partial = context()
            partial['identity'][field] = None
            result = receipt.credential_receipt(request(), reply(), request_context=partial,
                                                 reply_context=partial, server_state=state())
            self.assertEqual(result['request_reply_join']['status'], 'unproved')

    def test_context_arguments_and_gate_inputs_survive_the_receipt(self):
        selected = state(selected='thread_override')
        selected['process_flags'] = 4
        result = capture(response=reply(-45, 0), selected=selected)
        self.assertEqual(result['request_context'], context())
        self.assertEqual(result['reply_context'], context())
        server = result['server_state']
        self.assertEqual(server['context'], selected['context'])
        self.assertEqual(server['arguments'], selected['arguments'])
        self.assertEqual((server['task_active'], server['process_flags']), (True, 4))
        self.assertIsNot(server['context']['identity'], selected['context']['identity'])
        for arguments in (None, {}, dict(operation=18)):
            selected['arguments'] = arguments
            result = capture(selected=selected)
            self.assertEqual(result['server_state']['join']['reason'], 'server_arguments_mismatch')

    def test_process_unresolved_gate_precedes_override_and_needs_process_flags(self):
        selected = state(selected='thread_override')
        result = capture(response=reply(-45, 0), selected=selected)
        self.assertEqual(result['server_state']['source_consistency']['status'], 'unproved')
        selected['process_flags'] = 4
        result = capture(response=reply(-45, 0), selected=selected)
        source = result['server_state']['source_consistency']
        self.assertEqual((source['status'], source['branch']), ('consistent', 'process_fork_unresolved'))
        selected['process_flags'] = 0
        result = capture(response=reply(-45, 0), selected=selected)
        self.assertEqual(result['server_state']['source_consistency']['status'], 'inconsistent')
        selected['task_active'] = False
        result = capture(response=reply(-3, 0), selected=selected)
        self.assertEqual(result['server_state']['source_consistency']['branch'], 'inactive_task')
        selected.pop('task_active')
        self.assertEqual(capture(selected=selected)['server_state']['source_consistency']['status'], 'unproved')

    def test_copyout_success_exact_count_preserves_tail_and_count_query_never_copies(self):
        for count in (1, 16):
            before = bytearray(b'\xa5'*64)
            after = struct.pack('<'+'I'*count, *range(202, 202+count))+bytes(before[count*4:])
            result = capture(response=reply(0, count), selected=state(count=count),
                             output_before=before, output_after=after)
            self.assertEqual(result['server_state']['source_consistency']['status'], 'consistent')
            self.assertEqual(result['output']['groups_after'], list(range(202, 202+count)))
            self.assertEqual(before, b'\xa5'*64)
            self.assertEqual(bytes.fromhex(result['output']['after_hex'])[count*4:], before[count*4:])
        wire = request(first=0, address=0)
        result = capture(wire, reply(0, 2), state(wire=wire),
                         output_before=b'\xa5'*64, output_after=b'\xa5'*64)
        self.assertEqual(result['server_state']['source_consistency']['copyout'], 'not_called')
        self.assertTrue(result['output']['unchanged'])
        self.assertIsNone(result['output']['groups_after'])

    def test_pre_copyout_server_errors_preserve_synthetic_output(self):
        cases = ((request(), state(count=0), -45, 'selected_count_zero'),
                 (request(), state(flags=4), -45, 'process_fork_unresolved'),
                 (request(first=1), state(wire=request(first=1)), -22, 'capacity_too_small'),
                 (request(first=0xffffffff), state(wire=request(first=0xffffffff)), -22, 'capacity_too_small'))
        for wire, selected, error, branch in cases:
            with self.subTest(branch=branch):
                before = bytearray(b'\xcc'*64)
                after = bytearray(before)
                saved = copy.deepcopy(selected)
                result = capture(wire, reply(error, 0), selected,
                                 output_before=before, output_after=after)
                source = result['server_state']['source_consistency']
                self.assertEqual((source['status'], source['branch'], source['copyout']),
                                 ('consistent', branch, 'not_called'))
                self.assertTrue(result['output']['unchanged'])
                self.assertIsNone(result['output']['groups_after'])
                self.assertEqual(before, b'\xcc'*64)
                self.assertEqual(after, before)
                self.assertEqual(selected, saved)

    def test_copyout_fault_or_client_rejection_does_not_invent_untouched_memory(self):
        before = b'\xa5'*64
        partial = struct.pack('<I', 202)+before[4:]
        result = capture(response=reply(-14, 0), selected=state(),
                         output_before=before, output_after=partial)
        self.assertEqual(result['server_state']['source_consistency']['status'], 'consistent')
        self.assertEqual(result['server_state']['source_consistency']['copyout'], 'called')
        self.assertFalse(result['output']['unchanged'])
        self.assertIsNone(result['output']['groups_after'])
        result = capture(response=replace(reply(), 20, 0), selected=state(),
                         output_before=before, output_after=partial)
        self.assertEqual(result['reply']['getgroups_return'], -45)
        self.assertFalse(result['output']['unchanged'])
        self.assertEqual(result['server_state']['source_consistency']['status'], 'unproved')
        for wire in (reply(-45, 0), replace(reply(), 20, 0)):
            output = bytearray(before)
            result = capture(response=wire, output_before=output, output_after=output)
            self.assertEqual(output, before)
            self.assertTrue(result['output']['unchanged'])
            self.assertIsNone(result['output']['groups_after'])

    def test_output_limits_and_inconsistent_values_are_not_client_rejections(self):
        for response in (reply(0, 17), reply(-45, 99)):
            result = capture(response=response, selected=state(), output_after=b'\xff'*64)
            self.assertEqual(result['reply']['validation'], 'accepted')
            self.assertEqual(result['server_state']['source_consistency']['status'], 'inconsistent')
            self.assertIsNone(result['output']['groups_after'])
        self.assertIsNone(capture(output_after=b'\0'*7)['output']['groups_after'])
        self.assertIsNone(capture()['output']['unchanged'])
        with self.assertRaises(ValueError): capture(output_after=b'\0'*65)

    def test_all_mutable_inputs_are_left_unchanged_and_receipt_is_json_serializable(self):
        wire, response = bytearray(request()), bytearray(reply(-45, 0))
        selected = state(count=0, origin=0)
        selected['credential'] = bytearray(selected['credential'])
        request_context, reply_context = context(), context()
        before = copy.deepcopy((wire, response, selected, request_context, reply_context))
        result = receipt.credential_receipt(wire, response, server_state=selected,
                                             request_context=request_context, reply_context=reply_context)
        self.assertEqual(before, (wire, response, selected, request_context, reply_context))
        self.assertEqual(json.loads(json.dumps(result)), result)


if __name__ == '__main__':
    unittest.main()
