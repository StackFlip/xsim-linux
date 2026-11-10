"""Measure recurring main-thread log gaps; this does not infer RPC timing."""
import datetime
import re
from pathlib import Path


def cadence(path):
    stamps=[]
    for line in Path(path).read_text(errors='replace').splitlines() if Path(path).exists() else []:
        match=re.search(r'(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d+).*SpringBoard\[(\d+):([0-9a-fA-F]+)\]', line)
        if match and match[2] == match[3]:
            stamps.append(datetime.datetime.fromisoformat(match[1]).timestamp())
    gaps=[b-a for a,b in zip(stamps, stamps[1:]) if b>=a]
    slow=[g for g in gaps if 9<=g<=12]
    return dict(main_thread_lines=len(stamps), gaps=len(gaps), slow_gaps=len(slow), reproduced=len(slow)>=10, last_gaps=gaps[-30:])
