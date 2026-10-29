#!/usr/bin/env python3
"""Pair Linux pread stops with retained descriptor identities; no inferior writes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time


_HASHES = {}

def fd_identity(pid, fd):
    proc = Path('/proc') / str(pid)
    link = proc / 'fd' / str(fd)
    with link.open('rb', buffering=0) as stream:
        st = os.fstat(stream.fileno())
        key = (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)
        if key not in _HASHES:_HASHES[key] = hashlib.file_digest(stream, 'sha256').hexdigest()
        digest = _HASHES[key]
        path = os.readlink(link)
        maps = [line for line in (proc/'maps').read_text().splitlines()
                if len(line.split()) >= 5 and int(line.split()[4]) == st.st_ino
                and line.split()[3] == f'{os.major(st.st_dev):02x}:{os.minor(st.st_dev):02x}']
        return dict(path=path, device=st.st_dev, inode=st.st_ino, size=st.st_size,
                    sha256=digest, mappings=maps)


def trace_command(command, output):
    return ['strace', '-f', '-ttt', '-T', '-yy', '-s', '512', '-o', str(output), *command]


def trace():
    import gdb
    pid = gdb.selected_inferior().pid
    pending = {}
    count = 0
    def emit(kind, **row):
        gdb.write(kind+' '+json.dumps(dict(unix=time.time(), monotonic=time.monotonic(), **row))+'\n')
        gdb.flush()
    stop_signal = []
    def stopped(event):
        if isinstance(event,gdb.SignalEvent):stop_signal.append(event.stop_signal)
    gdb.events.stop.connect(stopped)
    emit('LOADER_ARMED', pid=pid)
    gdb.execute('signal SIGCONT')
    while gdb.selected_inferior().pid:
        try:
            syscall = int(gdb.parse_and_eval('$orig_rax'))
            result = int(gdb.parse_and_eval('$rax'))
            tid = gdb.selected_thread().ptid[1]
        except gdb.error:
            break
        if stop_signal or syscall != 17:
            emit('LOADER_STOP', syscall=syscall, result=result, signals=stop_signal)
            gdb.execute('info registers')
            gdb.execute('thread apply all bt 16')
            break
        if result == -38 and tid not in pending:
            count += 1
            row = dict(sequence=count, tid=tid, fd=int(gdb.parse_and_eval('$rdi')),
                       buffer=int(gdb.parse_and_eval('$rsi')), requested=int(gdb.parse_and_eval('$rdx')),
                       offset=int(gdb.parse_and_eval('$r10')), entered=time.monotonic())
            try:
                row['file'] = fd_identity(pid, row['fd'])
                row['caller_stack'] = gdb.execute('bt 8', to_string=True)
            except (OSError, gdb.error) as ex:
                row['identity_error'] = str(ex)
            pending[tid] = row
            emit('PREAD_ENTRY', **row)
            row['resumed'] = time.monotonic()
        elif tid in pending:
            row = pending.pop(tid)
            row.update(returned=result, elapsed_seconds=time.monotonic()-row['entered'],
                       resumed_to_return_seconds=time.monotonic()-row['resumed'])
            if result > 0:
                row['bytes_prefix_hex'] = bytes(gdb.selected_inferior().read_memory(row['buffer'], min(result,256))).hex()
                row['bytes_sha256'] = hashlib.sha256(bytes(gdb.selected_inferior().read_memory(row['buffer'],result))).hexdigest()
            try:
                row['file_after'] = fd_identity(pid,row['fd'])
                row['identity_unchanged'] = row.get('file') == row['file_after']
            except OSError as ex:
                row['identity_error_after'] = str(ex)
            emit('PREAD_RETURN', **row)
        else:
            emit('PREAD_UNPAIRED_RETURN', tid=tid, returned=result)
        gdb.execute('continue')
    for row in pending.values():
        emit('PREAD_INCOMPLETE', **row)


def gdb_command(pid, entry=None):
    directory = str(Path(__file__).resolve().parent)
    command = ['gdb','-q','-nx','-batch','-p',str(pid),'-ex','set pagination off',
               '-ex','handle SIG35 nostop noprint pass','-ex','handle SIGTRAP nostop noprint pass',
               '-ex','handle SIGSTOP nostop noprint nopass','-ex','catch syscall pread64']
    if entry is not None:
        command += ['-ex',f'python import sys;sys.path.insert(0,{directory!r});import observe_display_hid_parent as p;p.arm_main({entry!r})']
    command += ['-ex',f'python import sys;sys.path.insert(0,{directory!r});import observe_display_hid_loader as l;l.trace()', '-ex','detach']
    return command


def attach_trace(pid, birth, output):
    import signal
    proc=Path('/proc')/str(pid)
    token=os.pidfd_open(pid)
    child=None
    try:
        if (proc/'stat').read_text().rsplit(')',1)[1].split()[19]!=birth:raise ValueError('lifetime changed')
        signal.pidfd_send_signal(token,signal.SIGSTOP)
        child=subprocess.Popen(trace_command(['-p',str(pid)],output))
        until=time.monotonic()+8
        while True:
            status=(proc/'status').read_text()
            tracer=int(next(l.split()[1] for l in status.splitlines() if l.startswith('TracerPid:')))
            if tracer:break
            if child.poll() is not None or time.monotonic()>until:raise TimeoutError('strace attach')
            time.sleep(.01)
        signal.pidfd_send_signal(token,signal.SIGCONT)
        return child.wait()
    finally:
        try:signal.pidfd_send_signal(token,signal.SIGCONT)
        except ProcessLookupError:pass
        os.close(token)
        if child is not None and child.poll() is None:child.terminate();child.wait(timeout=5)


def watch_registrar(ready, output, attach=attach_trace):
    ready.write_text('watching\n')
    until=time.monotonic()+45
    while time.monotonic()<until:
        for proc in Path('/proc').iterdir():
            if not proc.name.isdigit():continue
            try:
                maps=(proc/'maps').read_text()
                line=next((l for l in maps.splitlines() if l.endswith('/bootstrap-host-rendezvous') and 'x' in l.split()[1]),None)
                if line is None or b'register-parent' not in (proc/'cmdline').read_bytes().split(b'\0'):continue
                birth=(proc/'stat').read_text().rsplit(')',1)[1].split()[19]
                image=proc/'root'/line.split(maxsplit=5)[5].lstrip('/')
                print('REGISTRAR_IDENTITY '+json.dumps(dict(pid=int(proc.name),birth=birth,namespace=os.readlink(proc/'ns/pid'),mapping=line,sha256=hashlib.sha256(image.read_bytes()).hexdigest())),flush=True)
                return attach(int(proc.name),birth,output)
            except (FileNotFoundError,ProcessLookupError,PermissionError):continue
        time.sleep(.001)
    raise TimeoutError('registrar mapping not observed')


if __name__ == '__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--ready',type=Path);parser.add_argument('--output',required=True);parser.add_argument('command',nargs=argparse.REMAINDER)
    args=parser.parse_args();command=args.command
    if args.ready:raise SystemExit(watch_registrar(args.ready,args.output))
    if command and command[0]=='--':command=command[1:]
    raise SystemExit(subprocess.call(trace_command(command,args.output)))
