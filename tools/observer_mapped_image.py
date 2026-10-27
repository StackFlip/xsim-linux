"""Validate a debugger site's backing inode, frozen image and live bytes."""
import hashlib
import os
from pathlib import Path


def checked_image_site(pid, maps_text, suffix, address, expected_sha256,
                       read_memory, aliases=()):
    def descriptor_mount_device(mount_id, pid):
        # A descriptor opened through map_files/root can belong to the target's
        # mount namespace. Mount IDs alone do not identify a device across views.
        devices = set()
        for namespace in ('self', str(pid)):
            text = (Path('/proc') / namespace / 'mountinfo').read_text()
            for line in text.splitlines():
                row = line.split()
                if row and row[0] == str(mount_id):
                    if len(row) < 3:
                        raise ValueError('backing descriptor mount row malformed')
                    major, minor = map(int, row[2].split(':'))
                    devices.add((major, minor))
        if not devices:
            raise ValueError('backing descriptor mount absent from namespace')
        if len(devices) != 1:
            raise ValueError('backing descriptor mount device inconsistent across namespaces')
        return devices.pop()

    rows = [line.split(maxsplit=5) for line in maps_text.splitlines()]
    row = next((row for row in rows if len(row) == 6 and
                row[5].endswith(suffix) and 'x' in row[1] and
                int(row[0].split('-')[0], 16) <= address <
                int(row[0].split('-')[1], 16)), None)
    if row is None:
        raise ValueError('site has no executable image mapping: ' + suffix)
    major, minor = (int(part, 16) for part in row[3].split(':'))
    inode = int(row[4])
    root = Path('/proc') / str(pid)
    map_range = '-'.join('%x' % int(part, 16) for part in row[0].split('-'))
    candidates = [root / 'map_files' / map_range, root / 'root' / row[5].lstrip('/'),
                  *map(Path, aliases)]
    failures = []
    for path in candidates:
        try:
            with path.open('rb') as stream:
                stat = os.fstat(stream.fileno())
                stat_device = (os.major(stat.st_dev), os.minor(stat.st_dev))
                device = stat_device
                if device != (major, minor):
                    # Btrfs stat reports the subvolume device, while maps
                    # reports the filesystem device. The open descriptor's
                    # mount ID identifies that filesystem without path guesses.
                    info = Path('/proc/self/fdinfo/%d' % stream.fileno()).read_text()
                    mount_id = next((line.split()[1] for line in info.splitlines()
                                     if line.startswith('mnt_id:')), None)
                    if mount_id is None:
                        raise ValueError('backing descriptor mount ID unavailable')
                    device = descriptor_mount_device(mount_id, pid)
                if device != (major, minor) or stat.st_ino != inode:
                    raise ValueError('backing device/inode mismatch')
                data = stream.read()
            actual = hashlib.sha256(data).hexdigest()
            if actual != expected_sha256:
                raise ValueError('frozen image SHA-256 mismatch')
            offset = int(row[2], 16) + address - int(row[0].split('-')[0], 16)
            expected = data[offset:offset + 16]
            if len(expected) != 16:
                raise ValueError('site exceeds backing image')
            observed = bytes(read_memory(address, 16))
            if observed != expected:
                raise ValueError('live instruction bytes differ from frozen image')
            return dict(path=str(path), mapping=' '.join(row), device=row[3],
                        inode=inode, sha256=actual, address=address,
                        file_offset=offset, instruction_bytes=observed.hex(),
                        stat_device='%02x:%02x' % stat_device,
                        rejected_aliases=failures)
        except (OSError, ValueError) as error:
            failures.append(dict(path=str(path), error=str(error)))
    raise ValueError('no verified mapped image alias: ' + repr(failures))
