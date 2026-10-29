"""Transactional account DATA staging for the owned kernel prefix."""
import hashlib
import json
import os
from pathlib import Path
import stat


def profile(passwd, group, docker_user):
    """Resolve by authenticated configured name, never the first UID match."""
    if docker_user != 'xsim':
        raise ValueError('configured owner must be xsim')
    rows=[r.split(':') for r in passwd.splitlines() if r and not r.startswith('#')]
    named=[r for r in rows if r[0]=='xsim']
    groups=[r.split(':') for r in group.splitlines() if r.startswith('xsim:')]
    if len(named)!=1 or len(groups)!=1:
        raise ValueError('ambiguous named account')
    r=named[0]
    if len(r)!=7 or r[2:4]!=['1000','1000'] or groups[0][2]!='1000' or r[5:]!=['/home/xsim','/bin/sh']:
        raise ValueError('configured account differs from runtime Dockerfile')
    return dict(name=r[0],uid=1000,gid=1000,home=r[5],shell=r[6],duplicate_uid_rows=[r for r in rows if r[2]=='1000'])


def payloads(raw, p):
    name=p['name'];uid=p['uid'];gid=p['gid'];home=p['home'];shell=p['shell']
    additions={'passwd':f'{name}:*:{uid}:{gid}:Darling User:{home}:{shell}\n',
               'master.passwd':f'{name}:*:{uid}:{gid}::0:0:Darling User:{home}:{shell}\n',
               'group':f'{name}:*:{gid}:{name}\n'}
    result={}
    for key, data in raw.items():
        if data and not data.endswith(b'\n'):raise ValueError('unterminated baseline')
        for line in data.splitlines():
            if not line or line.startswith(b'#'):continue
            fields=line.decode().split(':')
            if fields[0]==name or int(fields[2])==1000:raise ValueError('conflicting guest account')
        result[key]=data+additions[key].encode()
    return result


def checked_paths(prefix):
    prefix=Path(prefix)
    for path in [prefix,prefix/'private',prefix/'private/etc']:
        s=path.lstat()
        if not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.geteuid():raise ValueError('unowned or redirected account parent')
    aliases={}
    alias=prefix/'etc'
    if alias.exists() or alias.is_symlink():
        if not alias.is_symlink() or os.readlink(alias) not in ['private/etc','/private/etc']:raise ValueError('unexpected account alias')
        aliases[str(alias)]=os.readlink(alias)
    paths={k:prefix/'private/etc'/k for k in ['passwd','master.passwd','group']}
    for path in paths.values():
        s=path.lstat()
        if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or s.st_uid!=os.geteuid():raise ValueError('unowned or redirected account file')
    return paths,aliases


def stage(prefix, directory, p):
    from tools.run_filesystem_identity_kernel import backup_targets,durable_json
    paths,aliases=checked_paths(prefix)
    raw={k:v.read_bytes() for k,v in paths.items()}
    data=payloads(raw,p)  # Validate the entire transaction before writes.
    directory=Path(directory)
    backup_targets(dict.fromkeys(paths.values()),directory)
    durable_json(directory/'profile.json',dict(profile=p,aliases=aliases,prefix=str(prefix)))
    try:
        for key,path in paths.items():
            with path.open('wb') as f:f.write(data[key]);f.flush();os.fsync(f.fileno())
        durable_json(directory/'staged.json',{k:hashlib.sha256(v.read_bytes()).hexdigest() for k,v in paths.items()})
    except BaseException:
        restore(directory)
        raise


def restore(directory):
    from tools.run_filesystem_identity_kernel import restore_targets,durable_json
    directory=Path(directory)
    p=json.loads((directory/'profile.json').read_text())
    paths,aliases=checked_paths(p['prefix'])
    if aliases!=p['aliases']:raise ValueError('account aliases changed')
    restore_targets(directory)
    durable_json(directory/'restored.json',dict(passed=True,aliases=aliases,paths=[str(v) for v in paths.values()]))
