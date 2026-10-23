#!/usr/bin/env python3
"""Decode a quiescent XSIM_SANDBOX_SUBJECT_TRACE file. Never treat it as policy.

Read after the requests finish or the server stops. State 1 is an incomplete
transaction. Drops, missing replies and failed identity checks preclude an
absence claim. Linux errno in payload_status is diagnostic only.
"""
import argparse
import ctypes as c
import json
from pathlib import Path


class Credentials(c.LittleEndianStructure):
    _fields_ = [('uid', c.c_uint32 * 3), ('gid', c.c_uint32 * 3),
                ('changed', c.c_uint32), ('ngroups', c.c_uint32),
                ('groups', c.c_uint32 * 16), ('gmuid', c.c_uint32),
                ('flags', c.c_uint32), ('group_origin', c.c_uint32)]


FIELDS = '''state sequence begin_ns end_ns operation request policy_address argument_address
header_pid header_tid linux_pid linux_tid process_start thread_start process_start_after
thread_start_after namespace_pid namespace_tid process_birth sandbox_generation sandbox_none
policy_status payload_status subject_status failures selected credential_version subject_tid
subject_pid task_generation reply_code reply_value reply_submitted'''.split()


class Record(c.LittleEndianStructure):
    _fields_ = [(n, c.c_int64 if n.endswith('_status') or n == 'reply_code' else c.c_uint64)
                for n in FIELDS] + [('payload', c.c_ubyte * 16),
                                    ('subject', Credentials), ('process', Credentials)]


class Header(c.LittleEndianStructure):
    _fields_ = [('magic', c.c_char * 8)] + [(n, c.c_uint64) for n in '''version header_size
record_size capacity ready server_pid server_start created_ns attempted completed dropped'''.split()]


def credential(value):
    n = value.ngroups
    return dict(uid=list(value.uid), gid=list(value.gid), changed=value.changed,
                ngroups=n, groups=list(value.groups)[:n] if 0 < n <= 16 else None,
                groups_known=0 < n <= 16, group_origin=value.group_origin,
                gmuid=value.gmuid if value.flags & 2 else None,
                gmuid_raw=value.gmuid, membership_known=bool(value.flags & 2),
                nomemberd=bool(value.flags & 1) if value.flags & 2 else None,
                flags=value.flags)


def decode(raw):
    if len(raw) < c.sizeof(Header):
        raise ValueError('missing or incomplete diagnostic header')
    h = Header.from_buffer_copy(raw)
    if (h.magic != b'XSSB0078' or h.version != 1 or h.ready != 1
            or h.header_size != c.sizeof(Header) or h.record_size != c.sizeof(Record)
            or not 1 <= h.capacity <= 1024
            or len(raw) != h.header_size + h.capacity * h.record_size):
        raise ValueError('unrecognized, unready or truncated diagnostic file')
    header = {n: getattr(h, n) for n, _ in h._fields_ if n != 'magic'}
    records = []
    for i in range(min(h.attempted, h.capacity)):
        r = Record.from_buffer_copy(raw, h.header_size + i*h.record_size)
        row = {n: getattr(r, n) for n in FIELDS}
        row['payload_hex'] = bytes(r.payload).hex() if not r.payload_status else None
        row['payload_valid'] = r.payload_status == 0
        row['subject'] = credential(r.subject) if not r.subject_status else None
        row['process'] = credential(r.process) if not r.subject_status else None
        row['selected_source'] = ('unknown' if r.subject_status else
                                  'thread_override' if r.selected else 'process')
        row['task_generation_known'] = r.subject_status == 0
        row['profile_state'] = 'NONE' if r.sandbox_none else 'UNKNOWN'
        row['profile_state_is_access_grant'] = False
        row['subject_authenticated'] = (r.state == 2 and r.subject_status == 0
            and not r.failures & (1 | 2 | 8 | 32)
            and r.subject_tid == r.header_tid == r.namespace_tid
            and r.subject_pid == r.header_pid == r.namespace_pid
            and r.process_start == r.process_start_after != 0
            and r.thread_start == r.thread_start_after != 0)
        records.append(row)
    accounted = (h.completed == len([r for r in records if r['state'] == 2])
                 and h.attempted == h.completed + h.dropped)
    replies = all(r['state'] == 2 and r['reply_submitted'] == 1 for r in records)
    return dict(header=header, records=records, accounting_consistent=accounted,
                all_replies_submitted=replies,
                complete_without_drops=accounted and replies and h.dropped == 0,
                reply_semantics='reply_submitted means _sendReply returned; client receipt is separate')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    args = parser.parse_args()
    print(json.dumps(decode(args.trace.read_bytes()), indent=1))
