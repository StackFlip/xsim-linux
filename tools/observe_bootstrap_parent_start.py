#!/usr/bin/env python3
"""Passive, inode-scoped parent startup receipts. No debugger or signal routing."""
import hashlib
import os
from pathlib import Path
import plistlib


def digest(data):
    return hashlib.sha256(data).hexdigest()


def cursor(path):
    path = Path(path)
    if not path.exists():
        return dict(path=str(path), absent=True, offset=0)
    st = path.stat()
    with path.open('rb') as stream:
        prefix=stream.read(65536)
    return dict(path=str(path), device=st.st_dev, inode=st.st_ino, offset=st.st_size,
                prefix_bytes=len(prefix), prefix_sha256=digest(prefix))


def delta(record):
    path = Path(record['path'])
    if not path.exists():
        return dict(record, still_absent=True)
    st = path.stat()
    same = record.get('absent', False) or (st.st_dev, st.st_ino) == (record['device'], record['inode'])
    if not same or st.st_size < record['offset']:
        raise ValueError('log replaced or truncated; refuse historical join')
    with path.open('rb') as stream:
        stream.seek(record['offset'])
        data = stream.read()
    return dict(record, current_device=st.st_dev, current_inode=st.st_ino,
                end=st.st_size, delta_sha256=digest(data), text=data.decode(errors='replace'))


def inputs(config, prefix):
    config = Path(config)
    rows = {}
    for path in sorted(config.rglob('*')):
        if path.is_file():
            data = path.read_bytes()
            rows[str(path)] = dict(sha256=digest(data), text=data.decode(errors='replace'))
    job = plistlib.loads((config/'parent-job.plist').read_bytes())
    persisted={}
    for name in ('private/var/db/launchd.db','var/db/launchd.db','etc/launchd.conf','private/etc/launchd.conf'):
        path=Path(prefix)/name
        persisted[name]=dict(exists=path.exists(),files={str(p):p.read_bytes().hex() for p in path.rglob('*') if p.is_file()} if path.is_dir() else {})
    return dict(job=job, files=rows, prefix=str(prefix), persisted=persisted,
                executable_paths=[dict(path=p, exists=Path(p.removeprefix('/Volumes/SystemRoot')).exists())
                                  for p in job['ProgramArguments']])
