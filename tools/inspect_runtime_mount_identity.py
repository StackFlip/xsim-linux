#!/usr/bin/env python3
"""Read-only mount lifetime receipts and an authored Darwin API measurement."""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import time


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for data in iter(lambda: f.read(8*1024*1024), b''): h.update(data)
    return h.hexdigest()


def process(pid):
    root = Path('/proc')/str(pid)
    raw = (root/'stat').read_text()
    st = (root/'exe').stat()
    return dict(pid=pid, birth=raw[raw.rfind(')')+2:].split()[19],
                namespace=os.readlink(root/'ns/mnt'), executable=os.readlink(root/'exe'),
                device=st.st_dev, inode=st.st_ino, sha256=sha(root/'exe'),
                argv=(root/'cmdline').read_bytes().split(b'\0')[:-1])


def mount_rows(text):
    rows = []
    for line in text.splitlines():
        a, b = line.split(' - ', 1); left=a.split(); right=b.split()
        rows.append(dict(id=int(left[0]), parent=int(left[1]), device=left[2],
                         root=left[3], path=left[4], options=left[5],
                         type=right[0], source=right[1], super_options=right[2]))
    return rows


def connection(fdinfo):
    values=[int(l.split(':',1)[1]) for l in fdinfo.splitlines() if l.startswith('fuse_connection:')]
    if len(values)!=1: raise ValueError('missing unique kernel fuse_connection receipt')
    return values[0]


def linux_path(path):
    result=dict(path=path)
    libc=ctypes.CDLL(None,use_errno=True)
    def call(name, arg):
        raw=ctypes.create_string_buffer(120);ctypes.set_errno(0)
        rc=getattr(libc,name)(arg,raw)
        return dict(result=rc, errno=ctypes.get_errno() if rc else 0, bytes=raw.raw.hex(),
                    fsid=list(struct.unpack_from('<ii',raw.raw,56)) if rc==0 else None)
    result['statfs']=call('statfs',os.fsencode(path))
    try:
        fd=os.open(path,os.O_PATH|os.O_CLOEXEC)
        try:
            st=os.fstat(fd)
            result.update(fd=fd,device=st.st_dev,inode=st.st_ino,
                          fdinfo=Path('/proc/self/fdinfo',str(fd)).read_text(),fstatfs=call('fstatfs',fd))
        finally:os.close(fd)
    except OSError as error:result['open_error']=dict(errno=error.errno,message=str(error))
    return result


def visible_namespace():
    """Measure every recorded path without translating namespace aliases."""
    import re
    before=Path('/proc/self/mountinfo').read_text()
    records=[]
    for row in mount_rows(before):
        path=re.sub(r'\\([0-7]{3})',lambda m:chr(int(m[1],8)),row['path'])
        records.append(dict(row=row,descriptor=linux_path(path)))
    after=Path('/proc/self/mountinfo').read_text()
    return dict(before=before,after=after,unchanged=before==after,records=records)


def capture(paths):
    start=time.time(); rows=mount_rows(Path('/proc/self/mountinfo').read_text())
    selected=linux_path(paths[0]);device=selected['device']
    matches=[r for r in rows if r['device']==f'{os.major(device)}:{os.minor(device)}' and r['type']=='fuse']
    assert matches,'selected object is not a FUSE filesystem'
    daemons=[]; image_hashes={}
    for root in Path('/proc').iterdir():
        if not root.name.isdigit():continue
        try:
            argv=(root/'cmdline').read_bytes().split(b'\0')
            if not argv or not argv[0].endswith(b'/apfs-fuse'):continue
            p=process(int(root.name));p['fds']=[]
            for fd in (root/'fd').iterdir():
                target=os.readlink(fd)
                if target not in ('/dev/fuse','/runtime-image.dmg'):continue
                info=(root/'fdinfo'/fd.name).read_text()
                entry=dict(fd=int(fd.name),target=target,fdinfo=info)
                if target=='/dev/fuse':entry['connection']=connection(info)
                else:
                    st=fd.stat();key=(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns)
                    if key not in image_hashes:image_hashes[key]=sha(fd)
                    entry['sha256']=image_hashes[key]
                    entry['stat']=dict(device=st.st_dev,inode=st.st_ino,size=st.st_size,mtime_ns=st.st_mtime_ns)
                p['fds'].append(entry)
            maps=(root/'maps').read_text();p['maps']=maps
            p['libfuse']=[dict(path=n,sha256=sha(root/'root'/n.lstrip('/'))) for n in sorted({l.split()[-1] for l in maps.splitlines() if 'libfuse' in l})]
            # Authenticate the ELF before reading its measured symbol addresses.
            if p['sha256']=='606cec6994f2539ef6466a1813046a222890b30c7404f759c4a3ccede9bab2b3':
                base=int(next(l.split('-')[0] for l in maps.splitlines() if l.split()[2]=='00000000' and l.split()[-1]==p['executable']),16)
                memory=os.open(root/'mem',os.O_RDONLY)
                try:
                    p['selection']=dict(method='read-only proc mem; symbol addresses from authenticated ELF nm',
                        base=base,volume_id=struct.unpack('<I',os.pread(memory,4,base+0x64598))[0],
                        snapshot_xid=struct.unpack('<Q',os.pread(memory,8,base+0x64540))[0],
                        volume_pointer=struct.unpack('<Q',os.pread(memory,8,base+0x645a0))[0])
                    ptr=p['selection']['volume_pointer']
                    p['selection']['volume_object_prefix']=os.pread(memory,1024,ptr).hex()
                finally:os.close(memory)
            p['selected_connection']=any(f.get('connection')==os.minor(device) for f in p['fds'])
            p['end_birth']=process(int(root.name))['birth'];assert p['birth']==p['end_birth']
            daemons.append(p)
        except (FileNotFoundError,ProcessLookupError):continue
    assert len([d for d in daemons if d['selected_connection']])==1
    return dict(start=start,end=time.time(),pid=os.getpid(),namespace=os.readlink('/proc/self/ns/mnt'),
                boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                kernel=os.uname(),version=Path('/proc/version').read_text(),mounts=rows,
                selected=selected,aliases=[linux_path(p) for p in paths[1:]],daemons=daemons,
                limits=['No authenticated historical kernel source/build manifest or daemon source-to-build manifest.',
                        'Selected volume/snapshot globals are authenticated by ELF hash; volume object layout and source-to-build lineage remain limits.'])


DARWIN_SOURCE=r'''
#include <stdint.h>
extern int printf(const char*,...); extern int open(const char*,int,...),close(int),getpid(void);
extern int statfs(const char*,void*),fstatfs(int,void*),getfsstat(void*,int,int),getattrlist(const char*,void*,void*,unsigned long,unsigned);
extern int *__error(void);
struct attrs {uint16_t count,reserved;uint32_t common,volume,dir,file,fork;};
static void dump(const char*api,const char*path,int rc,int error,unsigned char*b,int n){
 printf("api=%s path=%s rc=%d errno=%d bytes=",api,path,rc,error);
 for(int j=0;j<n;j++)printf("%02x",b[j]);printf("\n");
}
int main(int argc,char**argv){
 printf("pid=%d\n",getpid());
 for(int i=1;i<argc;i++){
 unsigned char b[2168]={0};*__error()=0;int r=statfs(argv[i],b);dump("statfs",argv[i],r,r?*__error():0,b,2168);
 int fd=open(argv[i],0);*__error()=0;r=fstatfs(fd,b);dump("fstatfs",argv[i],r,r?*__error():0,b,2168);if(fd>=0)close(fd);
 struct attrs a={5,0,6,0,0,0,0};unsigned char c[64]={0};*__error()=0;r=getattrlist(argv[i],&a,c,64,0);dump("common_DEVID_FSID",argv[i],r,r?*__error():0,c,64);
 }
 static unsigned char table[2168*256];*__error()=0;int n=getfsstat(table,sizeof(table),2);
 dump("getfsstat","table",n,n<0?*__error():0,table,n>0&&n<=256?n*2168:0);return 0;
}
'''


def build(output):
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    src=output/'probe.c';src.write_text(DARWIN_SOURCE);obj=output/'probe.o';exe=output/'mount-probe'
    cmds=[['clang-19','--target=x86_64-apple-macos11','-ffreestanding','-O2','-fno-stack-protector','-c',str(src),'-o',str(obj)]]
    subprocess.run(cmds[0],check=True)
    symbols=subprocess.check_output(['llvm-nm-19','--undefined-only','--just-symbol-name',str(obj)],text=True).splitlines()+['dyld_stub_binder']
    tbd=output/'probe.tbd';tbd.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-macos ]\ninstall-name: /usr/lib/libSystem.B.dylib\nexports:\n  - targets: [ x86_64-macos ]\n    symbols: [ '+', '.join(symbols)+' ]\n...\n')
    cmds.append(['ld64.lld','-arch','x86_64','-platform_version','macos','11.0','11.0',str(tbd),str(obj),'-o',str(exe)])
    subprocess.run(cmds[1],check=True)
    return dict(commands=cmds,source_sha256=sha(src),executable_sha256=sha(exe))


def main():
    p=argparse.ArgumentParser();p.add_argument('--build',type=Path);p.add_argument('paths',nargs='*');a=p.parse_args()
    result=build(a.build) if a.build else capture(a.paths)
    print(json.dumps(result,default=lambda o:o.decode() if isinstance(o,bytes) else list(o),indent=2))
if __name__=='__main__':main()
