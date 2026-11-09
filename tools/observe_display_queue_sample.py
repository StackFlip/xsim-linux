"""Read a bounded shared queue header through /proc, without attaching or writes."""
import json
import os
from pathlib import Path
import struct
import sys
import time


def birth(pid):
    return Path('/proc',str(pid),'stat').read_text().rsplit(')',1)[1].split()[19]


def sample(pid, start, address):
    if birth(pid)!=str(start):raise ValueError('process lifetime changed')
    maps=Path('/proc',str(pid),'maps').read_text()
    matching=[]
    for line in maps.splitlines():
        fields=line.split();low,high=(int(x,16) for x in fields[0].split('-'))
        if low<=address and address+12<=high and fields[1]=='rw-s' and 'memfd:xsim-named-create' in line:
            matching.append(line)
    if len(matching)!=1:raise ValueError('header is not bounded by one named shared mapping')
    fd=os.open('/proc/'+str(pid)+'/mem',os.O_RDONLY)
    try:raw=os.pread(fd,12,address)
    finally:os.close(fd)
    if len(raw)!=12:raise ValueError('short header read')
    if birth(pid)!=str(start):raise ValueError('process lifetime changed during read')
    capacity,head,tail=struct.unpack('<III',raw)
    return dict(pid=pid,start_ticks=str(start),address=address,mapping=matching[0],bytes=raw.hex(),capacity=capacity,head=head,tail=tail,unix=time.time())


def capture(root):
    root=Path(root)
    events=[json.loads(l.split(' ',1)[1]) for l in (root/'hid.stdout').read_text().splitlines() if l.startswith('XSIM_REGISTRATION_EVENT ')]
    connection=next(e['connection'] for e in events if e['kind']=='dispatch' and int.from_bytes(bytes.fromhex(e['fields']['bytes'])[0x58:0x5c],'little')==100)
    queue=next(e for e in events if e['kind']=='queue' and e['connection']==connection)
    address=int.from_bytes(bytes.fromhex(queue['queue_fields']['bytes'])[0x10:0x18],'little')
    identities=[json.loads(p.read_text()) for p in root.glob('original-*.json')]
    back=next(r for r in identities if any(n.endswith('/usr/libexec/backboardd') for n in r['images']))
    server=sample(back['pid'],back['start_ticks'],address)
    key=server['mapping'].split()[3:5]
    spring=next(r for r in identities if any(n.endswith('/SpringBoard.app/SpringBoard') for n in r['images']))
    maps=Path('/proc',str(spring['pid']),'maps').read_text()
    line=next(l for l in maps.splitlines() if l.split()[3:5]==key and 'rw-s' in l)
    client=sample(spring['pid'],spring['start_ticks'],int(line.split('-')[0],16))
    result=dict(connection=connection,queue=queue['queue'],server=server,client=client,command=sys.argv)
    print(json.dumps(result,indent=2))

if __name__=='__main__':capture(sys.argv[1])
