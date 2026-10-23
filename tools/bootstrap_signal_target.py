"""Select debugger targets by executable mappings, never command text."""
from pathlib import Path


def targets(suffix, proc=Path('/proc')):
    result = []
    for path in proc.iterdir():
        if not path.name.isdigit():
            continue
        try:
            raw = (path / 'stat').read_text()
            fields = raw[raw.rindex(')') + 2:].split()
            if fields[0] == 'Z':
                continue
            mappings = [line for line in (path / 'maps').read_text().splitlines()
                        if len(row := line.split(maxsplit=5)) == 6
                        and 'x' in row[1] and row[5].endswith(suffix)]
            if not mappings:
                continue
            status = (path / 'status').read_text()
            result.append(dict(pid=int(path.name), starttime=fields[19], mappings=mappings,
                               tracer_pid=int(next(line.split()[1] for line in status.splitlines()
                                                   if line.startswith('TracerPid:')))))
        except (OSError, ValueError, StopIteration):
            continue
    return sorted(result, key=lambda row: (int(row['starttime']), row['pid']))
