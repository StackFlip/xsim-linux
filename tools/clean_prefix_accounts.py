"""Add the real host service account to a root-initialized clean prefix."""
from pathlib import Path
import pwd


def add_account(prefix, uid=1000):
    user = pwd.getpwuid(uid)
    if ':' in user.pw_name or '\n' in user.pw_name:
        raise ValueError('invalid account name')
    entries = {
        'passwd': f'{user.pw_name}:*:{user.pw_uid}:{user.pw_gid}:Host service account:{user.pw_dir}:{user.pw_shell}',
        'master.passwd': f'{user.pw_name}:*:{user.pw_uid}:{user.pw_gid}::0:0:Host service account:{user.pw_dir}:{user.pw_shell}',
        'group': f'{user.pw_name}:*:{user.pw_gid}:',
    }
    for name, entry in entries.items():
        path=Path(prefix)/'private/etc'/name
        lines=path.read_text().splitlines()
        matches=[line for line in lines if len(line.split(':'))>2 and line.split(':')[2]==str(user.pw_gid if name=='group' else uid)]
        if not matches:
            with path.open('a') as stream:stream.write(entry+'\n')
    return dict(name=user.pw_name,uid=user.pw_uid,gid=user.pw_gid)

if __name__=='__main__':
    import json,sys
    print(json.dumps(add_account(sys.argv[1])))
