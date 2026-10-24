#!/usr/bin/env python3
"""Strict offline mapdb diagnostic schema v2 transport oracle. No process or container access.

Exit 0 qualifies an observed transport roundtrip, 1 contradicts the trace,
2 is invalid or incomplete. Application dispatch/completion is never inferred.
Local XNU xnu-12377.1.9: ipc_kmsg.c:1876,3270,3638; mach_msg.c:388;
ipc_port.c:1130. Paths above are relative to osfmk/ipc in the read-only clone.
"""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import struct

MAGIC = 0x5853494D4D433031
SELECTOR = b'getServerStoreNonBlockingWithCompletionHandler:\0'
CONTEXT = ('thread', 'options', 'send_size', 'receive_size', 'receive_name',
           'timeout', 'priority')
BEGIN = ('copied-user-header', 'kernel-object-reply')
POST = ('enqueued', 'enqueued-qos', 'assigned-waiting-receiver')
RECEIVE = ('receive-selected', 'rights-copyout-result', 'user-copyout-result')
STAGES = set(BEGIN + POST + RECEIVE + (
    'process-epoch', 'copyin-result', 'translated-destination',
    'posting-destination', 'removed-from-queue', 'kernel-object-dispatch',
    'retire', 'send-return', 'rpc-return', 'port-retired',
    'receive-right-cleared', 'reply-right-copyout', 'reply-right-retired',
    'reply-right-entry-invalidated', 'reply-right-consumed',
    'process-retired', 'task-retired', 'receive-state'))


def positive(value):
    return type(value) is int and value > 0


def audit_valid(value):
    return (isinstance(value, list) and len(value) == 8 and
            all(type(x) is int and 0 <= x < 2**32 for x in value))


def selected_wire(text):
    if not isinstance(text, str) or len(text) != 600:
        raise ValueError('selected wire must contain exactly 300 hexadecimal bytes')
    raw = bytes.fromhex(text)
    if len(raw) != 300:
        raise ValueError('selected wire has wrong byte length')
    bits, size, remote, local, voucher, ident = struct.unpack('<6I', raw[:24])
    if (bits, size, ident) != (0x131513, 300, 0x40000000) or SELECTOR not in raw[24:]:
        raise ValueError('wire does not meet the agreed mapdb selector')
    if not remote or not local:
        raise ValueError('selected wire lacks destination or reply name')
    return raw, dict(bits=bits, size=size, remote=remote, local=local,
                     voucher=voucher, id=ident)


def check(rows, state, selection, closure=None, input_hashes=None):
    """Validate one explicitly identified attempt; retain facts when incomplete.

    closure is a parent's measured receipt with authenticated_shutdown=true,
    quiescent=true, and trace_sha256/state_sha256 bound to these exact files.
    Merely parsing or observing termination=3 cannot qualify evidence.
    """
    invalid, failures, unknown = [], [], []
    facts = dict(selected_message=None, current_receiver=None, request_delivery=None,
                 reply_routing=None, reply_capability_continuity='UNKNOWN',
                 reply_delivery=None, application_completion='UNKNOWN')

    def result():
        verdict = ('invalid' if invalid else 'fail' if failures else
                   'inconclusive' if unknown else 'pass')
        return dict(verdict=verdict, roundtrip_qualified=verdict == 'pass',
                    invalid=invalid, failures=failures, unknown=unknown, facts=facts,
                    limitations='Transport observations only. No typed completion, '
                    'service identity, backend eligibility or Simulator acceptance inferred.')

    if (not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows) or
            not isinstance(state, (list, tuple)) or len(state) != 8 or
            any(type(x) is not int or x < 0 for x in state) or
            not isinstance(selection, dict)):
        invalid.append('invalid rows/state/selection shape')
        return result()
    if any(type(r.get('mapdb_schema_version')) is not int or r['mapdb_schema_version'] != 2 for r in rows):
        invalid.append('mapdb diagnostic schema v2 required; frozen v1 is not reinterpreted')
        return result()
    try:
        raw, header = selected_wire(selection.get('wire_hex', selection.get('message_hex')))
    except (ValueError, TypeError) as error:
        invalid.append(str(error))
        return result()
    identity_keys = ('actor_process', 'actor_task', 'actor_epoch', 'server_namespace_pid', 'start_ticks')
    if any(not positive(selection.get(k)) for k in identity_keys) or not audit_valid(selection.get('audit')):
        invalid.append('selection requires current process/task/epoch/PID/start/audit tuple')
        return result()
    magic, version, limit, count, dropped, end, start, deadline = state
    if magic != MAGIC or version != 1:
        invalid.append('unsupported state magic/version')
    if not 1 <= limit <= 65536 or count != len(rows) or count > limit:
        invalid.append('record count/limit mismatch')
    if end not in range(6) or deadline <= start or deadline - start > 3600_000_000_000:
        invalid.append('invalid termination/deadline')
    if end == 1 and count != limit:
        invalid.append('record-limit termination before limit')
    if dropped and end not in (1, 2, 4, 5):
        invalid.append('drops without terminal bound/error')
    if end in (1, 2, 4, 5) or dropped:
        unknown.append('capture open, bounded, dropped or recorder error; no absence inference')
    facts['recorder'] = dict(records=count, dropped=dropped, termination=end,
                             started_ns=start, deadline_ns=deadline)
    if not (isinstance(closure, dict) and closure.get('authenticated_shutdown') is True and
            closure.get('quiescent') is True and isinstance(input_hashes, dict) and
            all(closure.get(k) == input_hashes.get(k) and
                isinstance(input_hashes.get(k), str) and len(input_hashes[k]) == 64
                for k in ('trace_sha256', 'state_sha256'))):
        unknown.append('authenticated shutdown and measured file quiescence receipt missing/mismatched')

    messages, live_addresses, rpcs = {}, {}, defaultdict(list)
    epochs = defaultdict(list)
    retired_processes, retired_tasks = set(), set()
    ports, live_ports, retired_rights = {}, {}, set()
    right_ports, right_copyouts = {}, defaultdict(list)
    right_invalidations, right_consumptions, right_retirements = (defaultdict(list) for _ in range(3))
    latest_ns = start
    identities = {}

    def identity(row, receiver=False):
        prefix = 'receiver_' if receiver else 'actor_'
        process, task, epoch = (row.get(prefix + k) for k in ('process', 'task', 'epoch'))
        audit = row.get('receiver_audit' if receiver else 'audit')
        if not all(positive(v) for v in (process, task, epoch)) or not audit_valid(audit):
            return None
        history = epochs.get(process, [])
        current = history[-1] if history else None
        if (not current or current.get('task') != task or current.get('epoch') != epoch or
                current.get('audit_pid') != audit[5] or current.get('audit_version') != audit[7] or
                not positive(current.get('start_ticks')) or
                not positive(current.get('server_namespace_pid')) or
                (process, epoch) in retired_processes or
                any((p, task, e) in retired_tasks
                    for p in (process, None) for e in (epoch, None))):
            return None
        return dict(process=process, task=task, epoch=epoch, audit=audit,
                    server_namespace_pid=current['server_namespace_pid'],
                    start_ticks=current['start_ticks'])

    endpoint_history = {}

    def port_ref(token, address, line, kind='ACTIVE', introduce=False):
        if kind == 'UNKNOWN':
            if token is not None or address not in (None, 0):
                failures.append(f'line {line}: UNKNOWN reference carries a token/object')
            return
        if kind not in ('ACTIVE', 'HISTORICAL') or not positive(token) or not positive(address):
            invalid.append(f'line {line}: invalid port reference kind/token/object')
            return
        prior = ports.get(token)
        if kind == 'HISTORICAL':
            # History checks provenance without modifying the live-address table.
            if not prior:
                failures.append(f'line {line}: unknown historical port token')
            elif prior['address'] != address:
                failures.append(f'line {line}: historical port token changed object address')
            return
        if prior and prior['retired']:
            failures.append(f'line {line}: ACTIVE port token used after retirement')
            return
        if prior and prior['address'] != address:
            failures.append(f'line {line}: port token changed object address')
            return
        if not prior and not introduce:
            failures.append(f'line {line}: unknown ACTIVE port token')
            return
        if address in live_ports and live_ports[address] != token:
            failures.append(f'line {line}: port address reused without retirement')
            return
        live_ports[address] = token
        if not prior:
            ports[token] = dict(address=address, retired=False)

    for line, row in enumerate(rows, 1):
        stage, ns = row.get('stage'), row.get('ns')
        if stage not in STAGES or type(ns) is not int or ns < latest_ns or ns < start or ns >= deadline:
            invalid.append(f'line {line}: unknown stage or timestamp outside monotonic capture')
        if type(ns) is int:
            latest_ns = ns
        if stage == 'process-epoch':
            if not positive(row.get('process')):
                invalid.append(f'line {line}: process epoch without process')
            else:
                epochs[row['process']].append(row)
            continue
        if stage == 'process-retired':
            retired_processes.add((row.get('process'), row.get('epoch')))
            continue
        if stage == 'task-retired':
            # Epochs are process-local; numeric task addresses may be reused by
            # another process with the same epoch. Missing provenance remains
            # a conservative wildcard, never proof of a fresh task lifetime.
            retired_tasks.add((row.get('process'), row.get('task'), row.get('epoch')))
            continue
        identities[line] = (identity(row), identity(row, True))
        if stage == 'port-retired':
            token, address = row.get('port_token'), row.get('port_object')
            if token not in ports or ports[token]['retired']:
                failures.append(f'line {line}: unknown/duplicate port retirement')
            else:
                item = ports[token]
                if item['address'] is not None and address != item['address']:
                    failures.append(f'line {line}: wrong port retirement address')
                item['retired'] = True
                live_ports.pop(address, None)
            continue
        if stage == 'receive-state':
            # This is a current locked snapshot, never cached endpoint history.
            # Raw space/task addresses do not supply an owner identity.
            port_ref(row.get('port_token'), row.get('port_object'), line)
            active, name, kind = (row.get(k) for k in
                                  ('receive_active', 'receive_name_raw', 'receive_kind'))
            space, task, destination = (row.get(k) for k in
                ('receive_space', 'receive_space_task_raw', 'receive_destination_raw'))
            sites = {'translation-after-route', 'posting-before-emit',
                     'backup-destroy-before-clear', 'transit-after-link',
                     'move-receive-before-clear', 'receive-copyout-after-bind'}
            if (type(active) is not bool or type(name) is not int or not 0 <= name < 2**32 or
                    row.get('observation_site') not in sites or
                    row.get('owner_identity') != 'UNKNOWN' or
                    any(v is not None and not positive(v) for v in (space, task, destination)) or
                    type(row.get('receive_kotype')) is not int or row['receive_kotype'] < 0):
                invalid.append(f'line {line}: invalid raw receive-state observation')
            elif not active:
                if kind != 'inactive' or any(v is not None for v in (space, task, destination)):
                    failures.append(f'line {line}: inactive receive union interpreted as owner')
            elif not name:
                if (kind != ('in-transit' if destination is not None else 'limbo') or
                        space is not None or task is not None):
                    failures.append(f'line {line}: unnamed receive union interpreted as space')
            elif (kind not in ('kernel-space', 'reply-space', 'named-user-space', 'named-null-space') or
                  destination is not None or
                  (kind == 'named-null-space' and (space is not None or task is not None)) or
                  (kind != 'named-null-space' and space is None) or
                  (kind in ('kernel-space', 'reply-space') and task is not None)):
                failures.append(f'line {line}: named receive-state discriminator mismatch')
            continue
        if stage == 'receive-right-cleared':
            port_ref(row.get('port_token'), row.get('port_object'), line)
        if row.get('message') is not None and stage not in ('retire', 'reply-right-copyout'):
            if row.get('selector') != 'mapdb-v1':
                invalid.append(f'line {line}: packet selector missing/changed')
            for endpoint, token_key, address_key in (
                    ('destination', 'destination_token', 'destination_reference_object'),
                    ('reply_port', 'reply_port_token', 'reply_port_object')):
                kind = row.get(endpoint + '_reference_kind')
                token, address = row.get(token_key), row.get(address_key)
                allowed = ('translated-destination', 'posting-destination') if endpoint == 'destination' else ('translated-destination',)
                snapshot = (positive(row.get('destination_object')) and stage in allowed) if endpoint == 'destination' else (stage == 'translated-destination' and row.get('role') == 'request')
                expected = 'UNKNOWN' if token is None else 'ACTIVE' if snapshot else 'HISTORICAL'
                if kind != expected:
                    failures.append(f'line {line}: reference kind contradicts hook provenance')
                if kind == 'ACTIVE' and stage not in allowed:
                    failures.append(f'line {line}: ACTIVE reference outside an object snapshot hook')
                if kind == 'ACTIVE' and endpoint == 'destination' and row.get('destination_object') != address:
                    failures.append(f'line {line}: ACTIVE destination differs from hook object')
                port_ref(token, address, line, kind, stage == 'translated-destination')
                key = (row.get('message'), endpoint)
                if kind == 'UNKNOWN' and key in endpoint_history:
                    failures.append(f'line {line}: message endpoint provenance disappeared')
                if positive(token) and positive(row.get('message')):
                    key = (row['message'], endpoint)
                    if key in endpoint_history and endpoint_history[key] != (token, address):
                        failures.append(f'line {line}: message endpoint provenance changed')
                    endpoint_history[key] = (token, address)
        if stage.startswith('reply-right-'):
            port_ref(row.get('reply_port_token'), row.get('port_object'), line)
        right = row.get('reply_right_token')
        if positive(right):
            if right in retired_rights and stage != 'reply-right-retired':
                failures.append(f'line {line}: reply capability used after retirement')
            port = row.get('reply_port_token')
            if positive(port):
                if right in right_ports and right_ports[right] != port:
                    failures.append(f'line {line}: reply capability changed port')
                right_ports[right] = port
            if stage == 'reply-right-retired':
                if right in retired_rights:
                    failures.append(f'line {line}: duplicate reply capability retirement')
                retired_rights.add(right)
                right_retirements[right].append((line, row))
            if stage == 'reply-right-copyout':
                right_copyouts[right].append((line, row))
            if stage == 'reply-right-entry-invalidated':
                right_invalidations[right].append((line, row))
            if stage == 'reply-right-consumed':
                right_consumptions[right].append((line, row))
        token = row.get('message')
        if token is not None:
            if not positive(token):
                invalid.append(f'line {line}: invalid message token')
                continue
            if stage in BEGIN:
                address = row.get('kmsg_address')
                if token in messages or not positive(address) or address in live_addresses:
                    failures.append(f'line {line}: reused message token/overlapping kmsg address')
                messages[token] = dict(address=address, events=[], retired=False)
                live_addresses[address] = token
            message = messages.get(token)
            if not message or message['retired']:
                failures.append(f'line {line}: event outside kmsg lifetime')
            else:
                if stage != 'retire' and row.get('kmsg_address') != message['address']:
                    failures.append(f'line {line}: kmsg address changed')
                message['events'].append((line, row))
                if stage == 'retire':
                    message['retired'] = True
                    live_addresses.pop(message['address'], None)
        rpc = row.get('rpc')
        if rpc is not None and rpc != 0:
            if (not positive(rpc) or any(type(row.get(k)) is not int or row[k] < 0
                                       for k in CONTEXT + ('result',)) or not row.get('thread')):
                invalid.append(f'line {line}: incomplete RPC context')
            else:
                rpcs[rpc].append((line, row))
        elif stage in ('send-return', 'rpc-return'):
            invalid.append(f'line {line}: return without RPC token')

    finals = {}
    for token, events in rpcs.items():
        first = events[0][1]
        if any(any(r[k] != first[k] for k in CONTEXT) for _, r in events):
            failures.append(f'RPC {token}: context changed')
        fs = [(n, r) for n, r in events if r['stage'] == 'rpc-return']
        sends = [(n, r) for n, r in events if r['stage'] == 'send-return']
        if len(fs) > 1 or len(sends) > 1:
            failures.append(f'RPC {token}: duplicate final/send return')
        if not fs:
            unknown.append(f'RPC {token}: final result UNKNOWN')
            continue
        final = fs[0][1]['result']
        finals[token] = final
        if fs[0][0] != events[-1][0]:
            failures.append(f'RPC {token}: event after actual final result')
        if sends and sends[0][1]['result'] and final != sends[0][1]['result']:
            failures.append(f'RPC {token}: send error changed at final')
        copied = [r for _, r in events if r['stage'] == 'copied-user-header']
        copyins = [r for _, r in events if r['stage'] == 'copyin-result']
        if copied:
            if len(copyins) != len(copied):
                failures.append(f'RPC {token}: selected send lacks copyin result')
            if any(r['result'] == 0 for r in copyins) and not any(
                    r['stage'] == 'translated-destination' for _, r in events):
                failures.append(f'RPC {token}: successful copyin lacks translation')
            early = next((r['result'] for r in copyins if r['result']), None)
            if not sends and early is None:
                failures.append(f'RPC {token}: selected send lacks send-return')
            if early is not None and early != final:
                failures.append(f'RPC {token}: copyin error changed at final')
        if sends and sends[0][1]['result'] == 0 and not first['options'] & 2 and final:
            failures.append(f'RPC {token}: send-only success changed at final')
        if final == 0x10004003 and first['options'] & 0x102 != 0x102:
            failures.append(f'RPC {token}: timeout lacks receive/timeout options')
        if any(r['stage'] == 'receive-selected' for _, r in events) and final == 0:
            for required in ('rights-copyout-result', 'user-copyout-result'):
                if not any(r['stage'] == required and r['result'] == 0 for _, r in events):
                    failures.append(f'RPC {token}: successful receive lacks {required}')
        if final == 0 and any(r['result'] for _, r in events if r['stage'] in (
                'copyin-result', 'receive-selected', 'rights-copyout-result', 'user-copyout-result')):
            failures.append(f'RPC {token}: stage error overwritten by success')
    for token, message in messages.items():
        if not message['retired']:
            unknown.append(f'message {token}: kmsg retirement UNKNOWN')
        observed = [(n, r) for n, r in message['events'] if 'id' in r]
        if observed and any(r['id'] != observed[0][1]['id'] for _, r in observed):
            failures.append(f'message {token}: ID changed within kmsg lifetime')
        order = ('copied-user-header', 'copyin-result', 'translated-destination',
                 'posting-destination', 'receive-selected', 'rights-copyout-result',
                 'user-copyout-result', 'retire')
        known = [(stage, next((n for n, r in message['events'] if r['stage'] == stage), None))
                 for stage in order]
        lines = [n for _, n in known if n is not None]
        if lines != sorted(lines):
            failures.append(f'message {token}: message stage order contradicts transport')
    facts['closure'] = dict(rpcs=len(rpcs), finals=len(finals), messages=len(messages),
                            open_message_tokens=sorted(live_addresses.values()),
                            actual_rpc_results={str(k): v for k, v in finals.items()})

    matches = []
    for token, message in messages.items():
        line, begin = message['events'][0]
        if (begin.get('stage') != 'copied-user-header' or begin.get('role') != 'request' or
                begin.get('selector') != 'mapdb-v1'):
            continue
        try:
            selected_wire(begin.get('wire_hex'))
        except (ValueError, TypeError):
            failures.append(f'message {token}: unrelated traffic entered mapdb request selection')
        if begin.get('wire_hex') != raw.hex():
            continue
        if any(begin.get(k) != selection[k] for k in ('actor_process', 'actor_task', 'actor_epoch', 'audit')):
            continue
        if selection.get('message') is not None and token != selection['message']:
            continue
        matches.append((token, message, line, begin))
    if len(matches) != 1:
        unknown.append(f'exact current-lifetime selected-attempt match count {len(matches)}; expected 1')
        return result()
    token, message, begin_line, begin = matches[0]
    facts['selected_message'] = token
    if not positive(begin.get('rpc')):
        unknown.append('selected actual sending RPC context UNKNOWN')
    elif not any(r['stage'] == 'send-return' and r.get('result') == 0
                 for _, r in rpcs.get(begin['rpc'], [])):
        unknown.append('selected actual send success UNKNOWN')
    if (begin.get('request') != token or begin.get('wire_size') != 300 or
            begin.get('bytes_complete') is not True or
            any(begin.get(k) != value for k, value in header.items())):
        failures.append('selected request bytes/header/metadata disagree')
    client = identities.get(begin_line, (None, None))[0]
    if (client is None or any(client[k] != selection[k] for k in
                             ('server_namespace_pid', 'start_ticks'))):
        unknown.append('selected current client process/task/audit generation unproved')

    def event_one(events, stage):
        candidates = [(n, r) for n, r in events if r['stage'] == stage]
        if len(candidates) != 1:
            unknown.append(f'message {events[0][1].get("message")}: expected one {stage}, got {len(candidates)}')
            return None
        return candidates[0]

    events = message['events']
    translated = event_one(events, 'translated-destination')
    posted = event_one(events, 'posting-destination')
    owner, destination, reply_port, right = None, None, None, None
    if translated:
        line, row = translated
        destination, reply_port, right = (row.get(k) for k in
            ('destination_token', 'reply_port_token', 'reply_right_token'))
        owner = identities.get(line, (None, None))[1]
        if identities.get(line, (None, None))[0] != client or client is None:
            unknown.append('translated request current sender generation UNKNOWN')
        if not owner or not all(positive(v) for v in (destination, reply_port, right,
                                                       row.get('destination_object'),
                                                       row.get('reply_port_object'))):
            unknown.append('real destination owner/port/reply capability lifetime UNKNOWN')
        facts['current_receiver'] = owner
        facts['routing'] = dict(destination_token=destination, reply_port_token=reply_port,
                                 reply_right_token=right)
        facts['destination_receive_states'] = [
            dict(line=n, **{k: r.get(k) for k in (
                'ns', 'observation_site', 'receive_active', 'receive_name_raw',
                'receive_kind', 'receive_space', 'receive_space_task_raw',
                'receive_destination_raw', 'receive_kotype', 'owner_identity')})
            for n, r in enumerate(rows, 1)
            if r.get('stage') == 'receive-state' and r.get('port_token') == destination]
    if posted:
        line, row = posted
        if (not owner or identities.get(line, (None, None))[1] != owner or
                row.get('destination_token') != destination):
            unknown.append('current posting ownership differs or is UNKNOWN')

    def delivered(message_events, expected_owner, expected_destination):
        selected = event_one(message_events, 'receive-selected')
        copied = event_one(message_events, 'user-copyout-result')
        rights = event_one(message_events, 'rights-copyout-result')
        if not selected or not copied or not rights:
            return None
        first_line, sr = selected
        copy_line, cr = copied
        rights_line, rr = rights
        rpc = sr.get('rpc')
        if not positive(rpc) or any(r.get('rpc') != rpc for r in (cr, rr)):
            failures.append('receive selection/rights/user copyout RPC differs')
            return None
        actor = identities.get(first_line, (None, None))[0]
        if (not expected_owner or actor != expected_owner or
                identities.get(copy_line, (None, None))[0] != actor or
                identities.get(rights_line, (None, None))[0] != actor):
            unknown.append('actual receive/copyout task generation differs or is UNKNOWN')
            return None
        if not positive(expected_destination) or sr.get('destination_token') != expected_destination:
            unknown.append('receive destination shared-object lifetime UNKNOWN')
            return None
        final = finals.get(rpc)
        facts.setdefault('observed_receive_results', []).append(dict(rpc=rpc, result=final))
        if any(r.get('result') != 0 for r in (sr, cr, rr)) or final != 0:
            unknown.append(f'RPC {rpc}: actual successful copyout/final delivery unproved')
            return None
        if not first_line < rights_line < copy_line:
            failures.append('receive/copyout stage order contradicts delivery')
        return dict(rpc=rpc, receiver=actor, result=final)

    if not any(r['stage'] in POST for _, r in events):
        unknown.append('request queue posting/direct handoff UNKNOWN')
    facts['request_delivery'] = delivered(events, owner, destination)
    if positive(right):
        witnesses = right_copyouts.get(right, [])
        if not any(identities.get(n, (None, None))[1] == owner and
                   r.get('reply_port_token') == reply_port and positive(r.get('receiver_name'))
                   for n, r in witnesses):
            unknown.append('concrete reply capability copyout to current receiver UNKNOWN')
    candidates = []
    for reply_token, other in messages.items():
        if reply_token == token:
            continue
        translations = [(n, r) for n, r in other['events'] if r['stage'] == 'translated-destination']
        if not translations:
            continue
        line, route = translations[0]
        if route.get('role') != 'reply-candidate' or not positive(reply_port) or route.get('destination_token') != reply_port:
            continue
        if route.get('request') != token:
            unknown.append(f'reply message {reply_token}: request association ambiguous or mismatched')
            continue
        candidates.append((reply_token, other, line, route))
    if len(candidates) != 1:
        unknown.append(f'actual unambiguous reply route count {len(candidates)}; reply UNKNOWN')
    else:
        reply_token, reply, line, route = candidates[0]
        reply_begin = reply['events'][0][1]
        reply_rpc = reply_begin.get('rpc')
        if not positive(reply_rpc) or not any(r['stage'] == 'send-return' and r.get('result') == 0
                                              for _, r in rpcs.get(reply_rpc, [])):
            unknown.append('actual reply send success UNKNOWN')
        if (identities.get(line, (None, None))[0] != owner or
                identities.get(line, (None, None))[1] != client or not owner or not client):
            unknown.append('reply actual sender/current receive owner generation UNKNOWN')
        else:
            facts['reply_routing'] = dict(message=reply_token, request=token,
                                         destination_token=reply_port, sender=owner, receiver=client)
        # A repeated endpoint/name or even an asserted token cannot prove this.
        # Require actual space-locked copyout binding and successful copyin's
        # pre/post bracket. Entry modification alone invalidates a binding.
        if not positive(right) or route.get('reply_right_token') != right:
            unknown.append('actual reply capability continuity UNKNOWN; endpoint routing is only a candidate')
        else:
            binding_fields = ('space', 'entry', 'right_name', 'name_generation', 'port_object')
            bindings = right_copyouts.get(right, [])
            consumptions = right_consumptions.get(right, [])
            valid = len(bindings) == len(consumptions) == 1
            if valid:
                bind_line, binding = bindings[0]
                consume_line, consumption = consumptions[0]
                bracket = consumption.get('bracket')
                valid = (bind_line < consume_line < line and positive(bracket) and
                         consumption.get('locked_copyin_bracket') is True and
                         consumption.get('disposition') == 18 and binding.get('disposition') == 18 and
                         consumption.get('message') == reply_token and
                         consumption.get('rpc') == reply_rpc and
                         identities.get(consume_line, (None, None))[0] == owner and
                         all(consumption.get(k) == binding.get(k) for k in binding_fields + ('entry_bits',)) and
                         all(positive(binding.get(k)) for k in ('space', 'entry', 'right_name', 'port_object')) and
                         type(binding.get('name_generation')) is int and binding['name_generation'] >= 0 and
                         type(binding.get('entry_bits')) is int and binding['entry_bits'] >= 0 and
                         binding.get('right_name') == binding.get('receiver_name') and
                         binding.get('request') == token and binding.get('message') == token and
                         reply_begin.get('remote') == binding.get('right_name') and
                         consumption.get('reply_port_token') == reply_port and
                         not any(n < consume_line for n, _ in right_retirements.get(right, [])))
                invalidations = right_invalidations.get(right, [])
                # The real copyin centrally modifies the exact entry. That one
                # invalidation is expected inside the same lock bracket.
                valid = valid and len(invalidations) == 1 and all(
                    bind_line < n < consume_line and r.get('bracket') == bracket and
                    r.get('reason') == 'entry-modified' and
                    all(r.get(k) == binding.get(k) for k in binding_fields)
                    for n, r in invalidations)
                if valid:
                    retirements = right_retirements.get(right, [])
                    reply_selected = next((n for n, r in reply['events'] if r['stage'] == 'receive-selected'), None)
                    reply_rights = next((n for n, r in reply['events'] if r['stage'] == 'rights-copyout-result'), None)
                    valid = len(retirements) == 1 and all(
                        n > consume_line and r.get('reason') == 'destination-copyout-consumed' and
                        reply_selected is not None and reply_rights is not None and reply_selected < n < reply_rights and
                        r.get('consuming_message') == reply_token and r.get('request') == token and
                        r.get('reply_port_token') == reply_port and
                        r.get('port_object') == binding.get('port_object') for n, r in retirements)
            if valid:
                facts['reply_capability_continuity'] = dict(reply_right_token=right,
                                                           locked_copyin_bracket=bracket)
            else:
                unknown.append('concrete copyout/entry invalidation/locked copyin/retirement proof incomplete or mismatched')
        post = event_one(reply['events'], 'posting-destination')
        if post and (post[1].get('destination_token') != reply_port or
                     identities.get(post[0], (None, None))[1] != client):
            unknown.append('reply posting to current client UNKNOWN')
        if not any(r['stage'] in POST for _, r in reply['events']):
            unknown.append('reply queue posting/direct handoff UNKNOWN')
        facts['reply_delivery'] = delivered(reply['events'], client, reply_port)
    return result()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('--state', type=Path)
    parser.add_argument('--selection', required=True, type=Path)
    parser.add_argument('--closure', type=Path, help='parent measured shutdown/quiescence receipt')
    args = parser.parse_args()
    try:
        state_path = args.state or Path(str(args.trace) + '.state')
        if args.trace.stat().st_size > 128 * 1024 * 1024:
            raise ValueError('trace exceeds bounded 128 MiB input')
        trace = args.trace.read_bytes()
        state_raw = state_path.read_bytes()
        rows = [json.loads(line) for line in trace.decode().splitlines()]
        hashes = dict(trace_sha256=hashlib.sha256(trace).hexdigest(),
                      state_sha256=hashlib.sha256(state_raw).hexdigest())
        value = check(rows, struct.unpack('<8Q', state_raw),
                      json.loads(args.selection.read_text()),
                      json.loads(args.closure.read_text()) if args.closure else None, hashes)
        value.update(hashes)
    except (OSError, ValueError, TypeError, KeyError, struct.error) as error:
        value = dict(verdict='invalid', roundtrip_qualified=False, invalid=[str(error)])
    print(json.dumps(value, indent=2))
    return {'pass': 0, 'fail': 1, 'inconclusive': 2, 'invalid': 2}[value['verdict']]


if __name__ == '__main__':
    raise SystemExit(main())
