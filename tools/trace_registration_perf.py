"""Bootstrap-only perf counters; scoped tracepoint/uprobes, no ptrace stops."""
import argparse
import json
import os
import struct
from pathlib import Path
import sys
import subprocess

BASE=Path('/mnt/DATA/xsim-linux-cache/bootstrap-lsd-registration-profile-20261102-r7/perf')
TRACE=Path('/sys/kernel/tracing/uprobe_events')
GROUP='xsim_bootstrap_r7'

def command(pid=None,events=None,program=None):
    result=[str(BASE/'ld-linux-x86-64.so.2'),'--library-path',str(BASE),str(BASE/'perf'),'trace','-T','--libtraceevent_print','-e',events or 'statx,newfstatat,openat,getdents64,fstat,stat,lstat']
    if pid is not None:result+=['-p',str(pid)]
    if program:result+=['--',*map(str,program)]
    return result

def symbol_offset(path,name):
    data=Path(path).read_bytes();fat=0
    if data[:4]==b'\xca\xfe\xba\xbe':
        entries=[struct.unpack_from('>IIIII',data,8+i*20) for i in range(struct.unpack_from('>I',data,4)[0])]
        fat=next(row[2] for row in entries if row[0]==0x1000007)
    if data[fat:fat+4]!=b'\xcf\xfa\xed\xfe':raise ValueError('not 64-bit Mach-O')
    pos=fat+32;segments=[];table=None
    for i in range(struct.unpack_from('<I',data,fat+16)[0]):
        cmd,size=struct.unpack_from('<II',data,pos)
        if cmd==0x19:segments.append(struct.unpack_from('<QQQQ',data,pos+24))
        if cmd==2:table=struct.unpack_from('<IIII',data,pos+8)
        pos+=size
    if table is None:raise ValueError('no symbol table')
    symoff,count,stroff,strsize=table;found=[]
    for i in range(count):
        string,typ,sect,desc,value=struct.unpack_from('<IBBHQ',data,fat+symoff+i*16)
        start=fat+stroff+string;end=data.find(b'\0',start,fat+stroff+strsize)
        if data[start:end].decode(errors='replace')==name and typ&0xe:
            for vm,vmsize,fileoff,filesize in segments:
                if vm<=value<vm+filesize:found.append(fat+fileoff+value-vm);break
    if len(found)!=1:raise ValueError('not exactly one mapped symbol: '+name)
    return found[0]


def probes(group,specs,remove=False):
    if not group.startswith('xsim_bootstrap_r7'):raise ValueError('not bootstrap profiling group')
    for name,path,offset,fields,returned in specs:
        if '/' in name or any(c.isspace() for c in str(path)):raise ValueError('invalid probe name/path')
        definition=('-:'+group+'/'+name if remove else ('r:' if returned else 'p:')+group+'/'+name+' '+str(path)+':'+hex(offset)+' '+fields)
        if remove and (group+'/'+name+' ') not in TRACE.read_text():continue
        fd=os.open(TRACE,os.O_WRONLY)
        try:os.write(fd,(definition+'\n').encode())
        finally:os.close(fd)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--spec',type=Path);p.add_argument('--remove',action='store_true');p.add_argument('--group',default=GROUP);p.add_argument('--pid',type=int);p.add_argument('--events');p.add_argument('program',nargs='*');a=p.parse_args()
    if a.spec:probes(a.group,json.loads(a.spec.read_text()),a.remove)
    else:sys.exit(subprocess.call(command(a.pid,a.events,a.program)))
