#!/usr/bin/env python3
"""Bounded upper-event decoding and fresh carrier selection for bootstrap r50."""
import struct
import re
from tools.bootstrap_mapdb_carrier_receive import current_request

HANDOFF_SHA = '2beb138f6f4162f4cb78dedb2c6912e44746419af17fa782c78ae01314780eea'
COMPOSITION_SHA = '729f9654589b0e60eb74ed5b0f2dd91450778ddbfbc731391a79351cb70cc3a6'
DISPATCH_SHA = 'c8916ca8cc53d106df692b89a087324a6ce0b7b74e0772d95b6f1fbf3351c459'
SITES = [('upper-id', 'kernel', 0x4346c), ('upper-qos', 'kernel', 0x4348c),
         ('lower-after', 'provider', 0xb1a5), ('callback', 'dispatch', 0x14f41)]


def events_qos(raw):
    if len(raw) % 72:
        raise ValueError('whole 72-byte kevent_qos records required')
    result = []
    for offset in range(0, len(raw), 72):
        ident, filt, flags, qos, udata, fflags, xflags, data, *ext = struct.unpack_from('<QhHiQIIq4Q', raw, offset)
        result.append(dict(ident=ident, filter=filt, flags=flags, qos=qos, udata=udata,
                           fflags=fflags, xflags=xflags, data=data, ext=ext,
                           raw_hex=raw[offset:offset + 72].hex()))
    return result


def selected(events, name):
    return any(e['ident'] == name and e['filter'] == -8 for e in events)


def fresh_join(rows, preferences, parent):
    """Join a live trace prefix to current mapped originals; closure is separate."""
    def epoch_for(row, identity):
        return [e for e in rows if e.get('stage') == 'process-epoch' and
                e['process'] == row.get('actor_process', row.get('process')) and
                e.get('task') == row.get('actor_task', row.get('task')) and
                e['epoch'] == row.get('actor_epoch', row.get('epoch')) and
                e['server_namespace_pid'] == identity['pid'] and
                str(e['start_ticks']) == str(identity['start_ticks']) and
                e['audit_pid'] == row['audit'][5] and e['audit_version'] == row['audit'][7] and
                e['ns'] <= row['ns'] and not any(q.get('stage') == 'process-epoch' and
                    q['process'] == e['process'] and e['ns'] < q['ns'] <= row['ns'] for q in rows)]
    requests = [r for r in rows if current_request(r) and epoch_for(r, preferences)]
    if len(requests) != 1:
        raise ValueError('one current original Preferences request required')
    request = requests[0]
    route = next(r for r in rows if r.get('message') == request['message'] and r['stage'] == 'translated-destination')
    carriers = [r for r in rows if r['stage'] == 'receive-carrier' and
                r['carried_token'] == route['destination_token'] and r['ns'] <= route['ns']]
    if not carriers:
        raise ValueError('current request has no prior carrier')
    carrier = carriers[-1]
    states = [r for r in rows if r['stage'] == 'receive-state' and r['port_token'] == carrier['carried_token'] and r['ns'] <= route['ns']]
    if not states or states[-1]['receive_kind'] != 'in-transit' or states[-1].get('receive_destination_raw') != carrier['destination_object']:
        raise ValueError('current carried lifetime is not in transit to carrier destination')
    target_states = [r for r in rows if r['stage'] == 'receive-state' and r['port_token'] == carrier['destination_token'] and r['ns'] <= route['ns']]
    if not target_states or target_states[-1]['receive_kind'] != 'named-user-space':
        raise ValueError('carrier destination is not a measured named receiver')
    state = target_states[-1]
    owners = [r for r in rows if r['stage'] == 'receive-owner' and r['port_token'] == carrier['destination_token'] and
              r['task'] == state['receive_space_task_raw'] and r['space'] == state['receive_space'] and
              r['name'] == state['receive_name_raw'] and r['ns'] <= route['ns'] and epoch_for(r, parent)]
    if not owners:
        raise ValueError('named carrier receiver lacks current original parent join')
    owner = owners[-1]
    if any(r.get('message') == carrier['message'] and r['stage'] in ('receive-selected','rights-copyout','user-copyout-result','retire') for r in rows):
        raise ValueError('carrier already received or retired before attachment')
    if not any(r.get('message') == carrier['message'] and r['stage'] in ('enqueued', 'enqueued-qos') for r in rows):
        raise ValueError('carrier queue insertion missing')
    selection = {k: request[k] for k in ('message','actor_process','actor_task','actor_epoch','audit','wire_hex')}
    ep = epoch_for(request, preferences)[-1]
    selection.update(server_namespace_pid=ep['server_namespace_pid'], start_ticks=ep['start_ticks'])
    return dict(request=request, selection=selection, carrier=carrier, carried_state=states[-1],
                forwarding_state=state, owner=owner, parent_epoch=epoch_for(owner, parent)[-1],
                name=owner['name'], live_prefix_only=True, writer_closure_required=True)


# The table supplies instruction boundaries, not live object identities. Every
# traversed byte is checked against the independently authenticated live image.
def disassembly_table(text):
    result = {}
    for line in text.splitlines():
        match = re.match(r"^\s*([0-9a-f]+):\s+((?:[0-9a-f]{2}\s+)+)(.*)$", line)
        if match:
            address, raw, assembly = match.groups()
            result[int(address, 16)] = dict(raw_hex=''.join(raw.split()), assembly=assembly.strip())
    return result


def control(raw, pc):
    """Decode only x86 direct control flow; never predict conditional outcomes."""
    if raw[:1] in (b'\xe8', b'\xe9') and len(raw) == 5:
        return ('call' if raw[0] == 0xe8 else 'jump', [pc + 5 + struct.unpack('<i', raw[1:])[0]])
    if raw[:1] == b'\xeb' and len(raw) == 2:
        return 'jump', [pc + 2 + struct.unpack('b', raw[1:])[0]]
    if len(raw) == 2 and 0x70 <= raw[0] <= 0x7f:
        return 'branch', [pc + 2, pc + 2 + struct.unpack('b', raw[1:])[0]]
    if len(raw) == 6 and raw[0] == 0x0f and 0x80 <= raw[1] <= 0x8f:
        return 'branch', [pc + 6, pc + 6 + struct.unpack('<i', raw[2:])[0]]
    if raw in (b'\xc3', b'\xf3\xc3'):
        return 'return', []
    # FF /2 and /4, optionally with a REX prefix. The exact operand is resolved
    # from the disassembly only after the complete bytes match original text.
    start = 1 if raw and 0x40 <= raw[0] <= 0x4f else 0
    if len(raw) > start + 1 and raw[start] == 0xff:
        extension = (raw[start + 1] >> 3) & 7
        if extension in (2, 4):
            return ('indirect-call' if extension == 2 else 'indirect-jump'), []
    return None, []
