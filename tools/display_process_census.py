"""Passive executable census; exits are bounded by sampling, never invented."""
import hashlib
import json
from pathlib import Path
import struct
import sys
import time


def executable_offset(stream):
    raw=stream.read(8)
    if len(raw)<8:return None
    if raw[:4]==b'\xca\xfe\xba\xbe':
        for _ in range(struct.unpack('>I',raw[4:])[0]):
            arch=stream.read(20)
            if len(arch)!=20:return None
            cpu,_,offset,_,_=struct.unpack('>IIIII',arch)
            if cpu==0x1000007:
                stream.seek(offset);return offset if executable_offset(stream) is not None else None
        return None
    if raw[:4]!=b'\xcf\xfa\xed\xfe':return None
    rest=stream.read(8)
    return 0 if len(rest)==8 and struct.unpack('<I',rest[4:])[0]==2 else None


class Census:
    def __init__(self, output, proc=Path('/proc')):
        self.output=Path(output);self.proc=proc;self.live={};self.cache={}
        self.hz=__import__('os').sysconf('SC_CLK_TCK')
        self.boot=float(next(l.split()[1] for l in (proc/'stat').read_text().splitlines() if l.startswith('btime ')))

    def emit(self,row):
        with self.output.open('a') as f:f.write(json.dumps(dict(observed_unix=time.time(),**row))+'\n')

    def scan(self):
        now=time.time();present=set()
        for p in self.proc.iterdir():
            if not p.name.isdigit():continue
            try:
                fields=(p/'stat').read_text().rsplit(')',1)[1].split();key=(int(p.name),fields[19])
                if fields[0]=='Z':continue
                present.add(key)
                paths={l.split(maxsplit=5)[5] for l in (p/'maps').read_text().splitlines() if len(l.split(maxsplit=5))==6 and 'x' in l.split()[1] and l.split(maxsplit=5)[5].startswith('/')}
                images={}
                for image in paths:
                    path=p/'root'/image.lstrip('/')
                    try:
                        st=path.stat();stamp=(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns)
                        if stamp not in self.cache:
                            with path.open('rb') as f:
                                offset=executable_offset(f)
                                if offset is None:self.cache[stamp]=None
                                else:
                                    f.seek(0);self.cache[stamp]=hashlib.file_digest(f,'sha256').hexdigest()
                        if self.cache[stamp]:images[image]=self.cache[stamp]
                    except OSError:continue
                if not images:continue
                if (p/'stat').read_text().rsplit(')',1)[1].split()[19]!=key[1]:continue
                present.add(key)
                argv=(p/'cmdline').read_bytes().split(b'\0')
                previous=self.live.get(key)
                if previous is None or previous['images']!=images:
                    self.emit(dict(event='exec-observed' if previous else 'start-observed',pid=key[0],ppid=int(fields[1]),start_ticks=key[1],start_unix=self.boot+int(key[1])/self.hz,start_precision_seconds=1,argv=[v.decode(errors='replace') for v in argv if v],images=images))
                self.live[key]=dict(images=images,last_seen=now)
            except (OSError,ValueError,IndexError):continue
        for key in set(self.live)-present:
            self.emit(dict(event='exit-observed',pid=key[0],start_ticks=key[1],exit_interval_unix=[self.live[key]['last_seen'],now],wait_status=None))
            del self.live[key]


def main(root):
    root=Path(root);c=Census(root/'process-census.jsonl')
    c.emit(dict(event='census-start',sampling_seconds=.25,scope='all mapped Mach-O MH_EXECUTE images; short lifetimes can fall between samples'))
    (root/'census-ready').touch()
    while not (root/'census-stop').exists():c.scan();time.sleep(.25)
    c.scan();c.emit(dict(event='census-stop',remaining=[list(k) for k in c.live]))

if __name__=='__main__':main(sys.argv[1])
