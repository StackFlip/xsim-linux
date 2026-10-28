"""Passive byte comparisons only. No debugger attachment or inferred API return."""
import hashlib
import json
import re
import struct
import time


def compare_samples(rows):
    sends=[];matches=[];container=[];headers={}
    def header(data):
        if len(data)<24:return None
        bits,size,remote,local,voucher,mid=struct.unpack_from("<6I",data)
        if not 24<=size<=65536:return None
        return dict(bits=bits,size=size,remote=remote,local=local,voucher=voucher,id=mid,raw=data[:24].hex())
    for row in rows:
        data=bytes.fromhex(row['hex'])
        key=(row['pid'],row['tid'],row['call'].get('generation'))
        if 'Successfully read' in row['line'] and len(data)==28 and header(data):headers[key]=header(data)
        if b'ReplyContainerSet' in data:
            container.append(dict(pid=row['pid'],start=row['start'],tid=row['tid'],
                                  call=row['call'],line=row['line'],unix_time=row['unix_time'],
                                  logged_size=row['logged_size'],sha256=hashlib.sha256(data).hexdigest(),
                                  strings=[v.decode(errors='replace') for v in re.findall(rb'[ -~]{8,}',data)]))
        if 'Successfully read' in row['line'] and len(data)==row['logged_size'] and len(data)>32 and b'ReplyContainerSet' in data:
            sends.append((row,data,headers.get(key)))
        elif 'Successfully wrote' in row['line'] and len(data)==row['logged_size']:
            for send,body,send_header in sends:
                if send['pid']==row['pid'] or not 0<=row['unix_time']-send['unix_time']<=10:continue
                if body in data and b'ReplyContainerSet' in body:
                    matches.append(dict(sender={k:send[k] for k in ('pid','start','tid','call','line','unix_time')},
                                        receiver={k:row[k] for k in ('pid','start','tid','call','line','unix_time')},
                                        sender_header=send_header,receiver_header=header(data),
                                        payload_offset=data.index(body),payload_size=len(body),
                                        payload_sha256=hashlib.sha256(body).hexdigest()))
    return dict(unix_time=time.time(),container_samples=container,byte_matches=matches,
                scope='post-entry memory samples; matching bytes alone do not establish decoded API consumption',
                outer_api_result='unmeasured',registration_result='unmeasured')


def join_samples(output):
    with (output/'ipc-samples.jsonl').open() as stream:
        rows=[]
        for line in stream:
            try:rows.append(json.loads(line))
            except json.JSONDecodeError:pass # writer may have an incomplete final row
    return compare_samples(rows)


def capture(output, attempt="outer"):
    """Controller for the separately qualified, unchanged four-site renderer."""
    from pathlib import Path
    from tools import run_bootstrap_lsd_user_container as c
    from tools.observe_containermanager_reply import client_config, render
    c.OUT=Path(output)
    deadline=time.monotonic()+180
    while time.monotonic()<deadline:
        receipts=list(c.OUT.glob('identity-*-lsd.json'))
        if receipts:
            identity=json.loads(receipts[0].read_text());p=identity['process']
            maps=Path('/proc',str(p['pid']),'maps').read_text()
            if 'libsystem_containermanager.dylib' in maps and 'libxpc.dylib' in maps:break
        time.sleep(.2)
    else:raise RuntimeError('current lsd libraries unavailable; no attach')
    c.authenticate_original(p,maps,'/RuntimeRoot/usr/libexec/lsd',identity['image_sha256'])
    config=client_config()
    config.update(pid=p['pid'],start_ticks=p['start'],main_image=dict(suffix='/RuntimeRoot/usr/libexec/lsd',sha256=identity['image_sha256']))
    c.save(c.OUT/(attempt+'-config.json'),config)
    script=c.OUT/(attempt+'.gdb');script.write_text(render(config,c.ROOT))
    debugger=c.LARGE/'bootstrap-sqlite-lock-20261024-r36/observer-development/host-gdb/gdb'
    assert c.sha(debugger)=='fe31575e5f07065869db9d9b1e1b49892370a18dd8771d019443aa2fd59d2074'
    end=json.loads((c.OUT/'post-helper.json').read_text())['unix_time']+360
    remaining=min(240,int(end-time.time()-30))
    if remaining<10:raise RuntimeError('cleanup too near; no attach')
    c.run(attempt+'-observer',['timeout','--signal=INT','--kill-after=10',str(remaining),str(debugger),'-q','-nx','-batch','-p',str(p['pid']),'-x',str(script)],remaining+20,False)


if __name__=='__main__':
    import argparse
    import sys
    from pathlib import Path
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    parser=argparse.ArgumentParser()
    parser.add_argument('--capture',type=Path,required=True)
    parser.add_argument('--attempt',default='outer')
    args=parser.parse_args()
    capture(args.capture,args.attempt)
