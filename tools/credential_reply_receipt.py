"""Bounded, offline v89 GETGROUPS receipts; no memory reads or writes.

Inputs are user Mach buffers (at most the client's 128-byte union), not the
server's larger internal MIG headers. Truncated captures are missing evidence,
not an extra client rejection. Only the six checks in decode_reply execute in
the installed client. Request identification and metadata joins are separate.

Pinned native/credentials.c:50-73,85 (SHA f37f6ec983f8042ff1c9ac67cf0118a33
fb64447fb0d32c8e4861e64cad12bf9); installed client _send_thread_request
0x11d00, mach_msg 0x11dad/0x11db2, checks 0x11dd9..0x11dfe,
result/value 0x11e00..0x11e0a, destroy/-45 0x11e10..0x11e19;
_xsim_sys_getgroups 0x111a0..0x11219 includes the transport-sentinel wrapper.
v89 thread-credentials.c:215-233,322-366; server entry 0x1db010,
operation_locked 0x1db5a0, selected 0x1db699/0x1db69e, count 0x1db6b3.
XNU /home/sal/repo/apple-oss-distributions/xnu/bsd/kern/kern_prot.c:419-448.
All references are retained in bootstrap-lsd-group-publisher-static-20261104-r1.
Source consistency never establishes capture authentication or publication history.
"""

import struct


REQUEST_ID, REPLY_ID, GETGROUPS = 716210, 716310, 18
IDENTITY_FIELDS = ('host_pid', 'host_start', 'host_tid', 'guest_pid',
                   'guest_tid', 'audit_generation')
ARGUMENT_FIELDS = ('operation', 'first', 'second', 'address', 'extra')


def _bytes(data, limit):
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError('capture must be bytes')
    if memoryview(data).nbytes > limit:
        raise ValueError('capture exceeds decoder bound (not a client branch)')
    return bytes(data)


def _at(data, offset, fmt='I'):
    return (struct.unpack_from('<'+fmt, data, offset)[0]
            if len(data) >= offset+struct.calcsize('<'+fmt) else None)


def _signed32(value):
    return value-(1 << 32) if value & (1 << 31) else value


def _header(data):
    return dict(zip(('bits', 'size', 'remote', 'local', 'voucher', 'id'),
                    (_at(data, i*4, 'i' if i == 5 else 'I') for i in range(6))))


def decode_request(data):
    """Identify the 60-byte layout, without inventing a client request validator."""
    data = _bytes(data, 128)
    result = dict(bytes=data.hex(), captured_size=len(data), header=_header(data),
                  ndr=data[24:32].hex(), operation=_at(data, 32),
                  first=_at(data, 36), second=_at(data, 40),
                  address=_at(data, 44, 'Q'), extra=_at(data, 52, 'Q'))
    result['getgroups_layout'] = (len(data) >= 60 and result['header']['id'] == REQUEST_ID
                                  and result['header']['size'] == 60
                                  and result['operation'] == GETGROUPS)
    result['capacity_signed'] = (None if result['first'] is None
                                 else _signed32(result['first']))
    return result


def _client_return(result, send_return):
    result['send_thread_return'] = send_return
    result['getgroups_return'] = -5 if send_return in (-65536, -65537) else send_return
    result['reply_port_action'] = {-65536: 'put', -65537: 'dealloc'}.get(send_return, 'none')


def decode_reply(data, mach_msg_status=0):
    """Replay actual short-circuit checks; preserve even rejected body fields as raw.

    Nonzero MIG code is the sixth malformed-reply branch, not an operation errno.
    Local/voucher, low header bits, seven other NDR bytes and trailers are unchecked.
    A nonzero signed operation result wins over the unsigned returned value.
    """
    data = _bytes(data, 128)
    if type(mach_msg_status) is not int or not -(1 << 31) <= mach_msg_status < 1 << 32:
        raise ValueError('mach_msg status must fit 32 bits')
    status = mach_msg_status & 0xffffffff
    result = dict(bytes=data.hex(), captured_size=len(data), header=_header(data),
                  ndr=data[24:32].hex(), transport_status=status,
                  mig_status=_at(data, 32, 'i'), operation_status=_at(data, 36, 'i'),
                  returned_value=_at(data, 40), validation='not_executed', checks=[],
                  rejection=None, destroy_message=None, server_fields_usable=False,
                  send_thread_return=None, getgroups_return=None, reply_port_action=None)
    if status:
        result['destroy_message'] = False
        _client_return(result, -65536 if status in (0x10000002, 0x10000003, 0x10000010)
                       else -65537)
        return result
    # In instruction order. Missing captured bytes are not evidence of a failed check.
    checks = (('id', '0x11dd9', result['header']['id'], lambda v: v == REPLY_ID),
              ('remote', '0x11de2', result['header']['remote'], lambda v: v == 0),
              ('complex_bit', '0x11de8', result['header']['bits'], lambda v: not v & 0x80000000),
              ('size', '0x11dee', result['header']['size'], lambda v: v == 44),
              ('ndr[4]', '0x11df4', _at(data, 28, 'B'), lambda v: v == 1),
              ('mig_status', '0x11dfa', result['mig_status'], lambda v: v == 0))
    for field, site, actual, predicate in checks:
        passed = None if actual is None else bool(predicate(actual))
        result['checks'].append(dict(field=field, site=site, actual=actual, passed=passed))
        if passed is None:
            result['validation'] = 'unproved'
            return result
        if not passed:
            result.update(validation='rejected', rejection=field, destroy_message=True)
            _client_return(result, -45)
            return result
    if result['operation_status'] is None or result['returned_value'] is None:
        result['validation'] = 'unproved'
        return result
    result.update(validation='accepted', destroy_message=False, server_fields_usable=True)
    _client_return(result, result['operation_status'] or result['returned_value'])
    return result


def decode_credential(data):
    """Decode every byte of xsim_credentials; count bounds protect this decoder only.

    The installed GETGROUPS branch tests count != 0, not count <= 16. An invalid
    count therefore prevents bounded interpretation here; it is no client branch.
    The origin enum records a supplied field, never the publisher's provenance.
    """
    data = _bytes(data, 128)
    result = dict(bytes=data.hex(), captured_size=len(data), status='invalid_extent')
    if len(data) != 108:
        return result
    words = struct.unpack('<27I', data)
    count, flags, origin = words[7], words[25], words[26]
    result.update(status='decoded' if count <= 16 else 'invalid_count',
                  uid=list(words[:3]), gid=list(words[3:6]), changed=words[6],
                  ngroups=count, group_slots=list(words[8:24]),
                  groups=list(words[8:8+count]) if count <= 16 else None,
                  gmuid=words[24], flags=flags, group_origin=origin,
                  group_origin_label={0: 'UNKNOWN_AT_ENTRY', 1: 'SETGROUPS',
                                      2: 'INITGROUPS', 3: 'SETTID'}.get(origin),
                  nomemberd=bool(flags & 1), membership_known=bool(flags & 2),
                  fork_unresolved=bool(flags & 4), other_flags=flags & ~7)
    return result


def _join(left, right):
    # These are external capture keys. There is no sequence or operation in a reply.
    for context in (left, right):
        if not isinstance(context, dict) or not isinstance(context.get('identity'), dict):
            return dict(status='unproved', reason='missing_identity')
        if any(type(context['identity'].get(k)) not in (str, int)
               or context['identity'][k] == '' for k in IDENTITY_FIELDS):
            return dict(status='unproved', reason='incomplete_identity')
        if type(context.get('sequence')) is not int or context['sequence'] < 0:
            return dict(status='unproved', reason='missing_sequence')
    if any(left['identity'][k] != right['identity'][k] for k in IDENTITY_FIELDS):
        return dict(status='unproved', reason='identity_mismatch')
    if left['sequence'] != right['sequence']:
        return dict(status='unproved', reason='sequence_mismatch')
    return dict(status='matched_supplied_metadata', reason=None)


def _context(context):
    if not isinstance(context, dict):
        return None
    identity = context.get('identity')
    return dict(sequence=context.get('sequence'), identity=None if not isinstance(identity, dict)
                else {k: identity.get(k) for k in IDENTITY_FIELDS})


def _source_consistency(request, reply, state, cred):
    """Conditional source predictions, never a measurement of the selected subject."""
    active = state.get('task_active')
    flags = cred['flags'] if state['selected'] == 'process' else state.get('process_flags')
    if type(active) is not bool or type(flags) is not int or not 0 <= flags < 1 << 32:
        return dict(status='unproved', reason='missing_task_active_or_process_flags')
    count, capacity = cred['ngroups'], request['capacity_signed']
    if not active:
        branch, alternatives, copyout = 'inactive_task', [(-3, 0)], 'not_called'
    elif flags & 4:
        branch, alternatives, copyout = 'process_fork_unresolved', [(-45, 0)], 'not_called'
    elif count == 0:
        branch, alternatives, copyout = 'selected_count_zero', [(-45, 0)], 'not_called'
    elif capacity != 0 and capacity < count:
        branch, alternatives, copyout = 'capacity_too_small', [(-22, 0)], 'not_called'
    elif capacity == 0:
        branch, alternatives, copyout = 'count_query', [(0, count)], 'not_called'
    else:
        # copyout failure can partially modify output; no all-or-nothing guarantee.
        branch, alternatives, copyout = 'copyout', [(0, count), (-14, 0)], 'called'
    return dict(status='consistent' if (reply['operation_status'], reply['returned_value'])
                in alternatives else 'inconsistent', branch=branch, copyout=copyout,
                alternatives=[dict(operation_status=r, returned_value=v) for r, v in alternatives])


def credential_receipt(request_bytes, reply_bytes, *, mach_msg_status=0,
                       request_context=None, reply_context=None, server_state=None,
                       output_before=None, output_after=None):
    """Correlate caller-supplied snapshots without touching an observer or inferior.

    Each context is {identity: {host_pid, host_start, host_tid, guest_pid, guest_tid,
    audit_generation}, sequence: observer_local_number}. Authentication and the
    server-to-client identity/sequence association must be proved externally.
    Optional server_state = {context, arguments: {operation, first, second, address,
    extra}, selected: 'process'|'thread_override', credential: 108 raw bytes,
    task_active: bool, process_flags: uint32 (required for an override)}. Supply
    state from the same locked selection, not a later subject query. Snapshots of
    the caller's output buffer are optional and bounded to 64 bytes; unchanged
    snapshots on failure do not prove no earlier writes, nor does errno imply it.
    """
    request, reply = decode_request(request_bytes), decode_reply(reply_bytes, mach_msg_status)
    join = _join(request_context, reply_context)
    server = dict(credential=None, selected=None, context=None, arguments=None,
                  task_active=None, process_flags=None,
                  join=dict(status='unproved', reason='absent_state'),
                  source_consistency=dict(status='unproved', reason='absent_state'))
    if server_state is not None:
        state = server_state
        if not isinstance(state, dict):
            raise TypeError('server_state must be a mapping of capture fields')
        arguments = state.get('arguments')
        if not isinstance(arguments, dict):
            arguments = {}
        cred = (None if state.get('credential') is None else decode_credential(state['credential']))
        server.update(credential=cred, selected=state.get('selected'),
                      context=_context(state.get('context')),
                      arguments={k: arguments.get(k) for k in ARGUMENT_FIELDS},
                      task_active=state.get('task_active'), process_flags=state.get('process_flags'))
        state_join = _join(request_context, state.get('context'))
        reason = None
        if not request['getgroups_layout']:
            reason = 'request_not_getgroups'
        elif join['status'] == 'unproved':
            reason = 'request_reply_'+join['reason']
        elif state_join['status'] == 'unproved':
            reason = state_join['reason']
        elif any(type(arguments.get(k)) is not int or arguments[k] != request[k]
                 for k in ARGUMENT_FIELDS):
            reason = 'server_arguments_mismatch'
        elif state.get('selected') not in ('process', 'thread_override'):
            reason = 'missing_selection'
        elif cred is None or cred['status'] != 'decoded':
            reason = 'missing_or_invalid_credential'
        server['join'] = dict(status='unproved' if reason else 'matched_supplied_metadata', reason=reason)
        if reason or reply['validation'] != 'accepted':
            server['source_consistency'] = dict(status='unproved', reason=reason or 'reply_not_accepted')
        else:
            server['source_consistency'] = _source_consistency(request, reply, state, cred)
    before = None if output_before is None else _bytes(output_before, 64)
    after = None if output_after is None else _bytes(output_after, 64)
    output = dict(before_hex=None if before is None else before.hex(),
                  after_hex=None if after is None else after.hex(),
                  unchanged=None if before is None or after is None else before == after,
                  groups_after=None)
    count = reply['returned_value']
    if (request['getgroups_layout'] and join['status'] == 'matched_supplied_metadata'
            and reply['validation'] == 'accepted' and reply['operation_status'] == 0
            and request['first'] != 0 and 0 < count <= 16
            and after is not None and len(after) >= count*4):
        output['groups_after'] = list(struct.unpack_from('<'+'I'*count, after))
    return dict(schema='credential-reply-receipt-v1', request=request, reply=reply,
                request_context=_context(request_context), reply_context=_context(reply_context),
                request_reply_join=join, server_state=server, output=output,
                provenance='Supplied metadata only; image/lifetime authentication and publication history are external.')
