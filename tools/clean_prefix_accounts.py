"""Add the real host service account and required system accounts to a root-initialized clean prefix."""
from pathlib import Path
import pwd


SYSTEM_ACCOUNTS = (
    (
        "_iconservices",
        "240",
        {
            "passwd": "_iconservices:*:240:240:IconServices:/var/empty:/usr/bin/false",
            "master.passwd": "_iconservices:*:240:240::0:0:IconServices:/var/empty:/usr/bin/false",
            "group": "_iconservices:*:240:",
        },
    ),
)


def ensure_system_accounts(prefix):
    """Idempotently ensure required Apple system accounts (e.g. _iconservices) exist in prefix."""
    etc_dir = Path(prefix) / "private/etc"
    updated = []
    for account_name, account_id, entries in SYSTEM_ACCOUNTS:
        for name, entry in entries.items():
            path = etc_dir / name
            if not path.is_file():
                continue
            text = path.read_text()
            lines = text.splitlines()
            matches = [
                line
                for line in lines
                if len(parts := line.split(":")) > 2
                and (parts[0] == account_name or parts[2] == account_id)
            ]
            if not matches:
                prefix_nl = "\n" if text and not text.endswith("\n") else ""
                with path.open("a") as stream:
                    stream.write(prefix_nl + entry + "\n")
                updated.append(str(path))
    return updated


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
    ensure_system_accounts(prefix)
    return dict(name=user.pw_name,uid=user.pw_uid,gid=user.pw_gid)

if __name__=='__main__':
    import json,sys
    print(json.dumps(add_account(sys.argv[1])))
