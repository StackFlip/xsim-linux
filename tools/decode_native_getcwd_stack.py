#!/usr/bin/env python3
"""Decode retained cwd comparisons using the pinned x86_64 decompile offsets.

No process is opened or attached. Reject snapshots that do not authenticate the
CF return, libc fstatat return, raw frame links and kernel output-buffer pointer.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct


def decode_thread(thread, cf_bias, libc_bias, kernel_bias):
    raw = bytes.fromhex(thread['stack_hex'])
    base = thread['stack_address']

    def value(address, fmt):
        offset = address - base
        if offset < 0 or offset + struct.calcsize(fmt) > len(raw):
            raise ValueError('field outside retained stack')
        return struct.unpack_from(fmt, raw, offset)[0]

    def frame(returned):
        matches = [f['frame'] for f in thread['frames'] if f['returned'] == returned]
        if len(matches) != 1:
            raise ValueError('expected one authenticated return frame')
        address = matches[0]
        if value(address + 8, '<Q') != returned:
            raise ValueError('frame return differs from retained bytes')
        return address

    cwd_frame = frame(cf_bias + 0x7df7b)
    cf_frame = frame(cf_bias + 0xf86d6)
    url_frame = value(cf_frame, '<Q')
    cwd_offset = url_frame - 0x420 - base
    if cwd_offset < 0 or cwd_offset >= len(raw):
        raise ValueError('CFURL cwd buffer outside retained stack')
    cwd_end = raw.find(b'\0', cwd_offset, cwd_offset + 0x402)
    if cwd_end < 0:
        raise ValueError('CFURL cwd buffer lacks a retained terminator')
    fast_path = raw[cwd_offset:cwd_end].decode('utf-8')
    syscall_frame = frame(kernel_bias + 0x5005e)
    output = value(syscall_frame - 0x1030, '<Q')
    if output != cwd_frame - 0x100:
        raise ValueError('kernel stat output does not name libc local stat')
    # Exact same-device slow-stat branch, immediately before dev comparison.
    if value(output - 8, '<Q') != libc_bias + 0x26628:
        raise ValueError('snapshot is outside the decompiled fstatat branch')
    path_start = syscall_frame - 0x1010 - base
    if path_start < 0 or path_start >= len(raw):
        raise ValueError('expanded path outside retained stack')
    end = raw.find(b'\0', path_start)
    if end < 0:
        raise ValueError('expanded path lacks a retained terminator')
    path = raw[path_start:end].decode('utf-8')
    if not path.startswith('/'):
        raise ValueError('expanded path is not absolute')
    child_dev = value(cwd_frame - 0x40, '<I')
    stat_dev = value(output, '<I')
    return dict(thread=thread['ptid'], cwd_frame=hex(cwd_frame),
                syscall_frame=hex(syscall_frame), stat_output=hex(output),
                libc_return_vm='0x26628', flags=value(syscall_frame - 0x1034, '<I'),
                compared_child_dev=child_dev, returned_entry_dev=stat_dev,
                returned_entry_ino=value(output + 8, '<Q'),
                device_comparison_matches=child_dev == stat_dev,
                saved_root_dev=value(cwd_frame - 0x5c, '<I'),
                saved_root_ino=value(cwd_frame - 0x68, '<Q'), expanded_entry_path=path,
                cfurl_cwd_buffer=fast_path, cfurl_buffer_capacity=0x402)


def image_bias(maps, suffix):
    lines = [line.split() for line in maps.splitlines()
             if line.endswith(suffix) and int(line.split()[2], 16) == 0x4000]
    if len(lines) != 1:
        raise ValueError('expected one first x86_64 universal image mapping')
    return int(lines[0][0].split('-')[0], 16)


def decode_snapshot(path, tid):
    original = path.read_bytes()
    snapshot = json.loads(original)
    threads = [t for t in snapshot['threads'] if t['ptid'][1] == tid]
    if len(threads) != 1:
        raise ValueError('expected one retained thread')
    maps = snapshot['maps']
    cf_bias = image_bias(maps, '/CoreFoundation.framework/CoreFoundation')
    libc_bias = image_bias(maps, '/libsystem_c.dylib')
    kernel_lines = [line.split() for line in maps.splitlines()
                    if line.endswith('/usr/lib/system/libsystem_kernel.dylib')
                    and int(line.split()[2], 16) == 0]
    if len(kernel_lines) != 1:
        raise ValueError('expected one authored kernel first mapping')
    kernel_bias = int(kernel_lines[0][0].split('-')[0], 16)
    result = decode_thread(threads[0], cf_bias, libc_bias, kernel_bias)
    result.update(source=str(path), source_sha256=hashlib.sha256(original).hexdigest(),
                  snapshot_unix_time=snapshot['snapshot_unix_time'])
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshots', nargs='+', type=Path)
    parser.add_argument('--tid', type=int, required=True)
    args = parser.parse_args()
    print(json.dumps([decode_snapshot(p, args.tid) for p in args.snapshots], indent=2))
