#!/usr/bin/env python3
"""Join bounded receive-transfer observations without dereferencing kernel pointers.

This diagnoses carrier lifetimes. It never proves a runtime clear. The r3
whole-trace oracle and its results remain separate, immutable evidence.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from tools.mapdb_mach_correlation_oracle_v2 import STAGES

EXTRA = {'receive-carrier', 'backup-registration', 'receive-owner'}


def analyze(rows, state, selection, closure, hashes, images=(), cleanup_ns=None):
    failures, unknown = [], []
    ports, addresses, messages, kmsgs = {}, {}, {}, {}
    events, states, owners, epochs, retired_tasks = {}, {}, {}, [], []
    latest = state[6]
    complete = not state[4] and state[5] in (0, 3) and closure.get('authenticated_shutdown') and closure.get('quiescent') and all(closure.get(k) == v for k, v in hashes.items())
    if state[0] != 0x5853494d4d433031 or state[1] != 1 or state[3] != len(rows) or not 0 < state[2] <= 65536:
        failures.append('capture state/header/record count mismatch')
    if state[4] or state[5] not in (0, 3):
        unknown.append('capture dropped records, overflowed, or reached its bound')
    if (not closure.get('authenticated_shutdown') or not closure.get('quiescent') or
            any(closure.get(k) != v for k, v in hashes.items())):
        unknown.append('authenticated writer closure UNKNOWN')

    def port(token, address, line, active=True):
        if not token or not address:
            if active:
                failures.append(f'line {line}: missing observed port lifetime')
            return
        prior = ports.get(token)
        if not active:
            if not prior or prior['address'] != address:
                unknown.append(f'line {line}: historical port lacks prehistory')
            return
        if prior and (prior['retired'] or prior['address'] != address):
            failures.append(f'line {line}: active reference after retirement or address change')
            return
        if address in addresses and addresses[address] != token:
            failures.append(f'line {line}: address reused without retirement')
            return
        ports.setdefault(token, dict(address=address, retired=False))
        addresses[address] = token

    for line, row in enumerate(rows, 1):
        stage, ns = row.get('stage'), row.get('ns')
        if stage not in STAGES | EXTRA or type(ns) is not int or not latest <= ns < state[7]:
            failures.append(f'line {line}: unknown stage or capture timestamp')
        if type(ns) is int:
            latest = ns
        if stage == 'process-epoch':
            epochs.append(row)
        if stage == 'task-retired':
            retired_tasks.append(row)
        if stage in ('receive-state', 'receive-owner', 'receive-right-cleared', 'backup-registration'):
            port(row.get('port_token'), row.get('port_object'), line)
        if stage == 'receive-state':
            states.setdefault(row['port_token'], []).append(dict(row, line=line))
        if stage == 'receive-owner':
            owners.setdefault(row['port_token'], []).append(dict(row, line=line))
        if stage == 'backup-registration' and row.get('notification_token'):
            port(row['notification_token'], row['notification_object'], line)
        if stage == 'receive-carrier':
            port(row.get('carried_token'), row.get('port_object'), line)
            port(row.get('destination_token'), row.get('destination_object'), line)
            events.setdefault(row['carried_token'], []).append(dict(row, line=line))
        if stage == 'port-retired':
            token = row['port_token']
            if token not in ports or ports[token]['retired'] or ports[token]['address'] != row['port_object']:
                failures.append(f'line {line}: unknown or duplicate port retirement')
            else:
                ports[token]['retired'] = True
                addresses.pop(row['port_object'], None)
        for endpoint, key, address_key in [('destination', 'destination_token', 'destination_reference_object'),
                                           ('reply_port', 'reply_port_token', 'reply_port_object')]:
            kind = row.get(endpoint + '_reference_kind')
            if kind in ('ACTIVE', 'HISTORICAL'):
                port(row.get(key), row.get(address_key), line, kind == 'ACTIVE')
        token = row.get('message')
        if not token:
            continue
        begin = stage in ('copied-user-header', 'kernel-object-reply', 'receive-carrier')
        if token not in messages and begin:
            address = row.get('kmsg_address')
            if address in kmsgs:
                failures.append(f'line {line}: kmsg address reused before retirement')
            messages[token] = dict(address=address, retired=None, rows=[])
            kmsgs[address] = token
        m = messages.get(token)
        if not m or m['retired']:
            failures.append(f'line {line}: event outside message lifetime')
            continue
        if stage != 'retire' and m['address'] != row.get('kmsg_address'):
            failures.append(f'line {line}: kmsg address changed')
        m['rows'].append(dict(row, line=line))
        if stage == 'retire':
            m['retired'] = ns
            kmsgs.pop(m['address'], None)

    selected = messages.get(selection.get('message'))
    request = next((r for r in selected['rows'] if r['stage'] == 'copied-user-header'), None) if selected else None
    route = next((r for r in selected['rows'] if r['stage'] == 'translated-destination'), None) if selected else None
    result = dict(scope='receive-carrier diagnostic only', failures=failures, unknown=unknown,
                  carrier=None, destination_owner='UNKNOWN', original_receive=False, runtime_clear=False)
    if not request or not route:
        unknown.append('selected current copied request/translation UNKNOWN')
        result['verdict'] = 'fail' if failures else 'inconclusive'
        return result
    wire = bytes.fromhex(request.get('wire_hex') or '')
    if (len(wire) != 300 or struct.unpack('<I', wire[:4])[0] != 0x131513 or
            struct.unpack('<I', wire[20:24])[0] != 0x40000000 or
            b'getServerStoreNonBlockingWithCompletionHandler:\0' not in wire or
            request.get('role') != 'request' or
            any(request.get(k) != selection.get(k) for k in
                ('message', 'actor_process', 'actor_task', 'actor_epoch', 'audit', 'wire_hex'))):
        failures.append('current selection does not match exact copied request')
    matching = [e for e in epochs if e['process'] == selection['actor_process'] and
                e.get('task') == selection['actor_task'] and e['epoch'] == selection['actor_epoch'] and
                e['server_namespace_pid'] == selection['server_namespace_pid'] and
                int(e['start_ticks']) == int(selection['start_ticks']) and e['audit_pid'] == selection['audit'][5] and
                e['audit_version'] == selection['audit'][7] and e['ns'] <= request['ns'] and
                not any(q['process'] == e['process'] and e['ns'] < q['ns'] <= request['ns'] for q in epochs) and
                not any(t.get('process') == e['process'] and t.get('task') == e.get('task') and
                        e['ns'] <= t['ns'] <= request['ns'] for t in retired_tasks)]
    if not matching:
        unknown.append('selected current process/task/start/epoch/audit join UNKNOWN')
    at = route['ns']
    carried = route.get('destination_token')
    prior = [e for e in events.get(carried, []) if e['ns'] <= at]
    if not complete:
        unknown.append('current carrier relation censored by incomplete capture/closure')
    elif not prior:
        unknown.append('receive carrier prehistory missing')
    else:
        e = prior[-1]
        m = messages[e['message']]
        after = [s for s in states.get(carried, []) if e['ns'] <= s['ns'] <= at]
        invalidated = (m['retired'] is not None and m['retired'] <= at) or any(
            s['observation_site'] in ('receive-copyout-after-bind', 'move-receive-before-clear',
                                      'backup-destroy-before-clear') for s in after)
        samples = [s for s in states.get(carried, []) if s['ns'] <= at]
        current = samples[-1] if samples else None
        if invalidated or not current or current['receive_kind'] != 'in-transit' or current.get('receive_destination_raw') != e['destination_object']:
            unknown.append('last historical carrier is not proved current at translation')
        else:
            result['carrier'] = e
            target = e['destination_token']
            samples = [s for s in states.get(target, []) if s['ns'] <= at]
            state_row = samples[-1] if samples else None
            result['forwarding_state'] = state_row
            if state_row and state_row['receive_kind'] == 'named-user-space':
                proofs = [o for o in owners.get(target, []) if o['ns'] <= at and
                          o['task'] == state_row['receive_space_task_raw'] and o['space'] == state_row['receive_space'] and
                          o['name'] == state_row['receive_name_raw']]
                if proofs:
                    o = proofs[-1]
                    eps = [p for p in epochs if p['ns'] <= o['ns'] and p['process'] == o['process'] and
                           p.get('task') == o['task'] and p['epoch'] == o['epoch'] and
                           p['audit_pid'] == o['audit'][5] and p['audit_version'] == o['audit'][7] and
                           not any(t.get('process') == p['process'] and t.get('task') == o['task'] and
                                   p['ns'] <= t['ns'] <= at for t in retired_tasks)]
                    witnesses = [(p, i) for p in eps for i in images if
                                 i.get('pid') == p['server_namespace_pid'] and
                                 int(i.get('start_ticks', -1)) == int(p['start_ticks']) and
                                 i.get('original_image_proofs') and
                                 p['ns'] <= i.get('observed_monotonic_ns', -1) and
                                 not any(q['process'] == p['process'] and q['ns'] > p['ns'] and
                                         q['ns'] <= max(i.get('observed_monotonic_ns', 0), o['ns']) for q in epochs) and
                                 all(v.get('same_device_inode') for v in i['original_image_proofs'])]
                    witnesses = list({(p['process'], p['epoch'], p['server_namespace_pid'], int(p['start_ticks']),
                                       tuple(sorted((v.get('path'), v.get('sha256'), v.get('mapped_device'), v.get('mapped_inode'))
                                                    for v in i['original_image_proofs']))): (p, i)
                                      for p, i in witnesses}.values())
                    result['owner_observation'] = o
                    if len(witnesses) == 1 and matching and complete and not failures:
                        result['destination_owner'] = dict(process_epoch=witnesses[0][0], image=witnesses[0][1],
                                                           audit=o['audit'], meaning='named receive-right holder at observed operation')
            if result['destination_owner'] == 'UNKNOWN':
                unknown.append('forwarding destination authenticated named task UNKNOWN')
            result['carrier_rows'] = m['rows']
    result['selected_rows'] = selected['rows']
    result['original_receive'] = any(r['stage'] == 'user-copyout-result' and not r.get('result') for r in selected['rows'])
    result['cleanup_carriers'] = [e for e in events.get(carried, []) if cleanup_ns and e['ns'] >= cleanup_ns]
    result['backup_registrations'] = [dict(r, line=i) for i, r in enumerate(rows, 1)
                                      if r['stage'] == 'backup-registration' and r['port_token'] == carried]
    if not selected['retired']:
        unknown.append('selected kmsg retirement UNKNOWN')
    result['verdict'] = 'fail' if failures else 'inconclusive' if unknown else 'pass'
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ['trace', 'state', 'selection', 'closure', 'output']:
        p.add_argument('--' + name, required=True, type=Path)
    p.add_argument('--images', type=Path)
    p.add_argument('--cleanup-ns', type=int)
    args = p.parse_args()
    sha = lambda f: hashlib.sha256(f.read_bytes()).hexdigest()
    rows = [json.loads(line) for line in args.trace.read_text().splitlines()]
    result = analyze(rows, struct.unpack('<8Q', args.state.read_bytes()), json.loads(args.selection.read_text()),
                     json.loads(args.closure.read_text()), dict(trace_sha256=sha(args.trace), state_sha256=sha(args.state)),
                     [json.loads(line) for line in args.images.read_text().splitlines()] if args.images else [], args.cleanup_ns)
    with args.output.open('x') as f:
        json.dump(result, f, indent=2)
        f.write('\n')
    print(result['verdict'])
    return 1 if result['failures'] else 2 if result['unknown'] else 0


if __name__ == '__main__':
    main_result = main()
    raise SystemExit(main_result)
