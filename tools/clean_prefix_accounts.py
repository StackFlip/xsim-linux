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
    (
        "_trustd",
        "282",
        {
            "passwd": "_trustd:*:282:282:Trust Evaluation Agent:/var/empty:/usr/bin/false",
            "master.passwd": "_trustd:*:282:282::0:0:Trust Evaluation Agent:/var/empty:/usr/bin/false",
            "group": "_trustd:*:282:",
        },
    ),
    (
        "_securityd",
        "64",
        {
            "passwd": "_securityd:*:64:64:securityd:/var/empty:/usr/bin/false",
            "master.passwd": "_securityd:*:64:64::0:0:securityd:/var/empty:/usr/bin/false",
            "group": "_securityd:*:64:",
        },
    ),
    (
        "_distnote",
        "241",
        {
            "passwd": "_distnote:*:241:241:DistNote:/var/empty:/usr/bin/false",
            "master.passwd": "_distnote:*:241:241::0:0:DistNote:/var/empty:/usr/bin/false",
            "group": "_distnote:*:241:",
        },
    ),
    (
        "_locationd",
        "205",
        {
            "passwd": "_locationd:*:205:205:Location Services:/var/db/locationd:/usr/bin/false",
            "master.passwd": "_locationd:*:205:205::0:0:Location Services:/var/db/locationd:/usr/bin/false",
            "group": "_locationd:*:205:",
        },
    ),
)


def _parse_resolv_nameservers(data: bytes) -> list[str]:
    nameservers: list[str] = []
    for raw_line in data.decode("utf-8", errors="replace").splitlines():
        line = raw_line.split("#", 1)[0].split(";", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) >= 2 and parts[0] == "nameserver":
            nameservers.append(parts[1])
    return nameservers


def sync_resolv_conf(prefix, source="/etc/resolv.conf") -> dict:
    """Sync container/host /etc/resolv.conf into prefix/private/etc/resolv.conf when available."""
    src = Path(source)
    etc_dir = Path(prefix) / "private/etc"
    target = etc_dir / "resolv.conf"
    if not etc_dir.is_dir() or not src.is_file():
        return {
            "synced": False,
            "changed": False,
            "source": str(src),
            "target": str(target),
            "nameservers": [],
        }
    try:
        src_bytes = src.read_bytes()
    except OSError:
        return {
            "synced": False,
            "changed": False,
            "source": str(src),
            "target": str(target),
            "nameservers": [],
        }
    changed = True
    try:
        if target.is_file() and not target.is_symlink() and target.read_bytes() == src_bytes:
            changed = False
    except OSError:
        changed = True
    if changed or target.is_symlink():
        if target.is_symlink():
            target.unlink()
        target.write_bytes(src_bytes)
        target.chmod(0o644)
    return {
        "synced": True,
        "changed": changed,
        "source": str(src),
        "target": str(target),
        "nameservers": _parse_resolv_nameservers(src_bytes),
    }


def ensure_system_accounts(prefix):
    """Idempotently ensure required Apple system accounts (_iconservices, _trustd, _securityd, _distnote, _locationd) exist in prefix."""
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
                path_str = str(path)
                if path_str not in updated:
                    updated.append(path_str)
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
    sync_resolv_conf(prefix)
    return dict(name=user.pw_name,uid=user.pw_uid,gid=user.pw_gid)

if __name__=='__main__':
    import json,sys
    print(json.dumps(add_account(sys.argv[1])))
