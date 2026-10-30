#!/usr/bin/env python3
"""Measure original backboardd on the isolated owner with production Qt/XTEST input."""
import argparse
import json
import os
from pathlib import Path
import plistlib
import socket
import struct
import subprocess
import time
import uuid
import run_display_hid_aux as owner
from run_display_hid_aux import A,B,D,E,G,O,P,ROOT,S,RUNTIME,record,save,sha,frozen

g=lambda p:'/Volumes/SystemRoot'+str(p)
BR=B/'display-host-bridge-installable-v3/bridge'
HAND=B/'display-ca-identity-host-handoff-v2'
ADD=B/'display-sfb-iosurface-padding-addon-v2'
OLD=B/'evidence/display-state-control-20261025-r5/attempt3'
C=A/'configuration'

def rebase(v,replacements):
    if isinstance(v,str):
        for old,new in replacements:v=v.replace(old,new)
        return v
    if isinstance(v,list):return [rebase(x,replacements) for x in v]
    if isinstance(v,dict):return {rebase(k,replacements):rebase(x,replacements) for k,x in v.items()}
    return v

def stage():
    from prepare_simulator_bootstrap import prepare
    m=json.loads((OLD/'configuration/manifest.json').read_text());env=json.loads((OLD/'configuration/environment.json').read_text())
    uid=str(uuid.uuid4());device=A/'device'
    prepare(B/'host-runtime-mount'/__import__('run_display_hid_aux').SUFFIX,device,g(O),str(P),'xsim-display-aux',uid,'ui','/home/sal',framebuffer_framework=env['SIMULATOR_FRAMEBUFFER_FRAMEWORK'],hid_system_manager=env['SIMULATOR_HID_SYSTEM_MANAGER'],device_type_profile=Path(m['source_files'][0]['device_type_profile']),device_name='iPhone 17e',container_user='root')
    replacements=[('xsim-display','xsim-display-aux'),(str(OLD/'configuration'),str(C)),(str(OLD/'oslog'),str(A/'oslog')),(m['prefix'],str(P)),(m['darwin_runtime_root'],g(O)),(m['data_root'],str(device/'data')),(m['device_udid'],uid),('6d9e9396-3ecf-4ed2-8ff6-dbd0cc34934b',uid)]
    C.mkdir();(A/'oslog').mkdir()
    frozen(OLD/'spawn-adapter-snapshot')
    for name in m['generated_files']:
        src=OLD/'configuration'/name;out=C/name;out.parent.mkdir(parents=True,exist_ok=True)
        raw=src.read_bytes()
        if name.endswith('.plist'):out.write_bytes(plistlib.dumps(rebase(plistlib.loads(raw),replacements)))
        elif name.endswith('.json'):out.write_text(json.dumps(rebase(json.loads(raw),replacements),indent=2)+'\n')
        else:
            text=raw.decode()
            for old,new in replacements:text=text.replace(old,new)
            out.write_text(text)
    m=rebase(m,replacements);m['container']='xsim-display-aux';m['generated_files']={name:sha(C/name) for name in m['generated_files']}
    (C/'manifest.json').write_text(json.dumps(m,indent=2)+'\n');save('configuration',m)
    return m

def wait_text(path,needle,seconds=35):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        if path.exists() and needle in path.read_text(errors='replace'):return
        time.sleep(.1)
    raise TimeoutError(str(path)+': '+needle)

def census(name):
    return json.loads(record(name,D+['python3','/workspace/tools/observe_display_backboardd_hid.py']))

def reserve_original(evidence):
    roots=[evidence.parent]+([evidence.parent.parent] if evidence.parent.name=='continuation' else [])
    attempts={p.parent for root in roots for pattern in ('attempt*/load-original.json','attempt*/original-reserved.json') for p in root.glob(pattern)}
    if len(attempts)>=3:raise RuntimeError('three-original round limit reached')
    with (evidence/'original-reserved.json').open('x') as f:
        json.dump(dict(unix_time=time.time(),purpose='reserve before original launch, including interrupted controllers'),f)

def current_lifetimes(baseline):
    path='/workspace/'+str(baseline.resolve().relative_to(ROOT))
    return json.loads(subprocess.check_output(D+['python3','/workspace/tools/run_display_hid_aux.py','identity','--baseline',path],text=True))

def topic_paths(post_read, parent_operation=False, registration_first=False, selected_header=False, startup_first=False, parent_withheld=False, post_marker=False,startup_census=False,selected_hardware=False):
    if selected_hardware:return ('coordinator-hid-genuine-input-consumer-20261030-r41','genuine-input-r41-attempt')
    if startup_census:return ('display-backboardd-hid-syscall-state-20261030-r27','syscall-state-r27-attempt')
    if post_marker:return ('display-backboardd-hid-material-controls-20261030-r25','material-controls-r25-attempt')
    if parent_withheld:return ('display-backboardd-hid-parent-withheld-20261029-r20','parent-withheld-r20-attempt')
    if startup_first:return ('display-backboardd-hid-startup-first-20261029-r19','startup-first-r19-attempt')
    if selected_header:return ('display-backboardd-hid-selected-header-20261029-r18','selected-header-r18-attempt')
    if registration_first:return ('display-backboardd-hid-registration-first-20261029-r17','registration-first-r17-attempt')
    if parent_operation:return ('display-backboardd-hid-parent-operation-20261029-r16','parent-operation-r16-attempt')
    return ('display-backboardd-hid-post-read-20261029-r15','post-read-r15-attempt') if post_read else ('display-backboardd-hid-proxy-exec-20261029-r14','proxy-exec-r14-attempt')

def phase_marker(phase, monotonic=None):
    row=dict(phase=phase,monotonic=time.monotonic() if monotonic is None else monotonic,unix_time=time.time())
    with (E/'controller-phases.jsonl').open('a') as out:out.write(json.dumps(row)+'\n')
    return row

def open_registration_gate(evidence, command, client, service, completed, start_parent):
    from observe_display_hid_parent import registration_success, registration_guard
    receipt=evidence/'register-parent.json'
    row=json.loads(receipt.read_text())
    if not registration_success(row):
        save('registration-refused',dict(parent_watcher_started=False,completed_monotonic=completed))
        return False
    gate=evidence/'registration-gate.json'
    with gate.open('x') as out:
        json.dump(dict(attempt=evidence.name,command=command,client=client,service=service,
                       phase='post-registration',completed_monotonic=completed,
                       receipt_sha256=sha(receipt),reservation_sha256=sha(evidence/'original-reserved.json')),out)
    registration_guard(gate,evidence.name)
    if start_parent is not None:start_parent()
    return True

def post_marker_qualification_inputs():
    from observe_display_hid_receiver import qualification_inputs
    inputs=qualification_inputs()
    inputs['dependencies'].append(ROOT/'tools/disk_floor.py')
    inputs['tests'].append(ROOT/'tests/test_disk_floor.py')
    return inputs


def absolute_bound(function):
    """Interrupt host Python I/O/dispatch at the existing absolute clock.

    Linux scheduling and uninterruptible filesystem waits are not real-time
    guarantees. Expiry stays failure; no refreshed observation time is granted.
    """
    from functools import wraps
    @wraps(function)
    def bounded(*args,**kwargs):
        import signal
        deadline=kwargs.get('deadline',args[2] if len(args)>2 else None)
        left=deadline-time.monotonic()
        if left<=0:raise TimeoutError('absolute host deadline exhausted')
        previous=signal.getsignal(signal.SIGALRM)
        def expired(*unused):raise TimeoutError('absolute host deadline exhausted')
        signal.signal(signal.SIGALRM,expired)
        old=signal.setitimer(signal.ITIMER_REAL,left)
        try:return function(*args,**kwargs)
        finally:
            signal.setitimer(signal.ITIMER_REAL,0);signal.signal(signal.SIGALRM,previous)
            if old[0]:signal.setitimer(signal.ITIMER_REAL,max(.000001,old[0]-(left-max(0,deadline-time.monotonic()))),old[1])
    return bounded

@absolute_bound
def deadline_record(name,command,deadline):
    """Stream output; bound remote census groups as well as their local client."""
    start=time.monotonic();proc=None;failure=None;code=None
    outpath=E/(name+'.stdout');errpath=E/(name+'.stderr')
    # Census/lifetime have no request supervisor. timeout owns their remote
    # process group even if Docker's local client is lost.
    if command[:len(D)]==D and '--post-marker-request' not in command:
        left=deadline-time.monotonic()-.05
        if left<=0:raise TimeoutError('remote dispatch reserve exhausted')
        command=D+['python3','-c',"import os,sys,time;left=float(sys.argv[1])-time.monotonic()-.05;left>0 or sys.exit(124);os.execvp('timeout',['timeout','-s','KILL',str(left)]+sys.argv[2:])",str(deadline)]+command[len(D):]
    try:
        with outpath.open('xb',buffering=0) as out,errpath.open('xb',buffering=0) as err:
            proc=subprocess.Popen(command,stdout=out,stderr=err)
            code=proc.wait(timeout=max(.000001,deadline-time.monotonic()))
    except BaseException as ex:
        failure=repr(ex)
        raise RuntimeError(name+' failed; durable output retained') from ex
    finally:
        if proc is not None and proc.poll() is None:
            proc.kill();proc.wait(timeout=.1)
        # Output was already streamed before these fallible publications.
        save(name,dict(command=command,exit_code=code,error=failure,
                       elapsed_seconds=time.monotonic()-start,deadline=deadline))
    if code or time.monotonic()>deadline:raise RuntimeError(name+' failed; durable output retained')
    return outpath.read_text(errors='replace')

@absolute_bound

def dispatch_fresh_marker(cursor,candidate,deadline,*,synthetic_image=None,hold=False,reserve=1.0,startup_context=None,selected_hardware=False,selected_fixture=None):
    """Shared production namespace/lifetime/request/CLI/durable result route."""
    from observe_display_backboardd_hid import clock_identity
    ids=next(l.split()[1:] for l in candidate['status'].splitlines() if l.startswith('NSpid:'))
    lifetime=json.loads(deadline_record('marker-lifetime',D+['python3','-c',"import sys,json;sys.path.insert(0,'/workspace/tools');from observe_display_backboardd_hid import process_lifetime;print(json.dumps(process_lifetime(int(sys.argv[1]))))",str(candidate['pid'])],deadline))
    if any(lifetime[k]!=candidate[k] for k in ('pid','birth','namespace')) or lifetime['nspid']!=ids:
        raise RuntimeError('marker census lifetime changed')
    request=dict(log=str(cursor.path),attempt=cursor.attempt,lifetime=lifetime,device=cursor.stat.st_dev,
                 inode=cursor.stat.st_ino,offset=cursor.offset,prefix_hex=cursor.prefix.hex(),deadline=deadline,
                 clock=clock_identity(),evidence='/workspace/'+str((E/'post-marker-durable').relative_to(ROOT)),reserve=reserve)
    if startup_context is not None:request.update(mode='startup-census',startup_context=startup_context)
    if selected_hardware:
        if startup_context is None:raise ValueError('selected hardware requires startup context')
        request.update(mode='selected-hardware')
        if selected_fixture is not None and synthetic_image is not None:request['selected_fixture']=selected_fixture
    if synthetic_image is not None:request.update(synthetic_image=synthetic_image,synthetic_hold=hold)
    if deadline-time.monotonic()<=reserve:raise TimeoutError('post-marker window exhausted')
    save('post-marker-request',request)
    if deadline-time.monotonic()<=reserve:raise TimeoutError('post-marker reserve consumed by publication')
    try:
        result=json.loads(deadline_record('post-marker-snapshot',D+['python3','/workspace/tools/observe_display_backboardd_hid.py','--post-marker-request','/workspace/'+str((E/'post-marker-request.json').relative_to(ROOT)),'--absolute-deadline',str(deadline)],deadline))
        save('post-marker-result',result)
        return result
    finally:
        # New client, same absolute clock: independently prove the original
        # target is still alive and every task detached after remote reap.
        code="import sys,json,pathlib;sys.path.insert(0,'/workspace/tools');import observe_display_backboardd_hid as h;p=int(sys.argv[1]);r=h.process_lifetime(p);assert r['birth']==sys.argv[2];tasks=[(t/'status').read_text() for t in (pathlib.Path('/proc')/str(p)/'task').iterdir()];assert tasks and all(next(l.split()[1] for l in s.splitlines() if l.startswith('TracerPid:'))=='0' for s in tasks);print(json.dumps(dict(lifetime=r,tasks=tasks)))"
        independent=json.loads(deadline_record('post-marker-independent-detach',D+['python3','-c',code,str(lifetime['pid']),lifetime['birth']],deadline))
        supervision=json.loads((E/'post-marker-request.supervision.json').read_text())
        if not supervision['group_reaped']:raise RuntimeError('remote observer group not reaped')
        save('post-marker-completion',dict(independent=independent,supervision=supervision,completed=time.monotonic(),deadline=deadline))
        if time.monotonic()>deadline:raise TimeoutError('independent completion crossed deadline')



@absolute_bound
def read_marker(cursor,attempt,deadline):
    suffix=cursor.suffix(attempt)
    save('marker-suffix-'+str(time.monotonic_ns()),suffix)
    return suffix


@absolute_bound
def continue_service_startup(deadline):
    request='/workspace/'+str((E/'post-marker-request.json').relative_to(ROOT))
    result=json.loads(deadline_record('service-startup',D+['python3','-c',
        "import sys,json;sys.path.insert(0,'/workspace/tools');import observe_display_backboardd_hid as h;print(json.dumps(h.service_startup_request(sys.argv[1],float(sys.argv[2]))))",
        request,str(deadline)],deadline))
    save('service-startup-result',result)
    return result



def input_command(name,command,deadline,cleanup=False):
    left=deadline-time.monotonic()
    if left<=0 and not cleanup:raise TimeoutError('input absolute deadline exhausted')
    start=time.monotonic()
    r=subprocess.run(command,capture_output=True,text=True,timeout=max(.05,left) if not cleanup else 1)
    save(name,dict(command=command,exit_code=r.returncode,stdout=r.stdout,stderr=r.stderr,started=start,elapsed_seconds=time.monotonic()-start))
    if r.returncode:raise RuntimeError(name+' failed')
    return r.stdout


def prepare_qt_input(display,viewer,frame,deadline,label_fixture=False):
    from observe_display_backboardd_hid import process_lifetime
    run=lambda name,args:input_command(name,['env','DISPLAY='+display,'xdotool',*args],deadline)
    # Send only the labelled transport fixture before querying its title.
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as sock:
        sock.settimeout(max(.05,deadline-time.monotonic()));sock.connect(str(frame))
        sock.sendall(struct.pack('<IIIIQIIIIQ',0x46535358,1,48,1,999,16,16,64,0x42475241,1024)+bytes((64,64,64,255))*256)
    window=run('qt-window-search',['search','--sync','--all','--onlyvisible','--pid',str(viewer.pid),'--name','^IOSurface transport diagnostic$']).splitlines()[0]
    if run('qt-window-owner',['getwindowpid',window]).strip()!=str(viewer.pid):raise RuntimeError('Qt window owner mismatch')
    geometry=run('qt-geometry',['getwindowgeometry','--shell',window]);geo=dict(l.split('=',1) for l in geometry.splitlines())
    w,h=int(geo['WIDTH']),int(geo['HEIGHT']);fit=min(w,h)
    result=dict(window=window,viewer=process_lifetime(viewer.pid),display=display,x=(w-fit)//2+fit//4,y=(h-fit)//2+fit*3//4,fixture='Grey Linux transport fixture; not an Apple frame or iOS screen')
    if label_fixture:run('qt-fixture-label',['set_window','--name','Linux transport fixture (not Apple GUI)',window])
    save('qt-input-geometry',result);return result


def qt_pointer_click(geometry,deadline):
    from observe_display_backboardd_hid import process_lifetime
    viewer=geometry['viewer']
    if process_lifetime(viewer['pid'])!=viewer:raise RuntimeError('Qt viewer birth changed')
    run=lambda name,args,cleanup=False:input_command(name,['env','DISPLAY='+geometry['display'],'xdotool',*args],deadline,cleanup)
    if run('qt-owner-before-input',['getwindowpid',geometry['window']]).strip()!=str(viewer['pid']):raise RuntimeError('Qt input window changed')
    down=False;started=time.monotonic()
    try:
        run('qt-focus',['windowfocus','--sync',geometry['window']])
        run('qt-move',['mousemove','--window',geometry['window'],str(geometry['x']),str(geometry['y'])])
        down=True;run('qt-down',['mousedown','1'])
        run('qt-up',['mouseup','1']);down=False
        result=dict(started=started,finished=time.monotonic(),move=1,down=1,up=1,balanced=True,geometry=geometry)
        save('qt-controlled-event',result);return result
    finally:
        if down:run('qt-emergency-up',['mouseup','1'],True)




def prepare_peer_tool():
    """Readonly copies of installed ss/loader/libs, outside prefix/provider state."""
    import shutil,re
    directory=B/'hid-whole-startup-ss-tool-20261030';manifest=directory/'manifest.json'
    if not manifest.exists():
        directory.mkdir(exist_ok=False)
        binary=Path('/usr/bin/ss');loader=Path('/lib64/ld-linux-x86-64.so.2')
        deps=subprocess.check_output(['ldd',str(binary)],text=True)
        files=[binary,loader]+[Path(x) for x in re.findall(r'=> (/[^ ]+)',deps)]
        rows={}
        for source in files:
            target=directory/source.name;shutil.copyfile(source,target);target.chmod(0o555 if source in (binary,loader) else 0o444)
            rows[target.name]=dict(source=str(source),sha256=sha(target))
        manifest.write_text(json.dumps(rows,indent=2));manifest.chmod(0o444)
    rows=json.loads(manifest.read_text())
    if manifest.stat().st_mode&0o222 or any(sha(directory/name)!=row['sha256'] or (directory/name).stat().st_mode&0o222 for name,row in rows.items()):raise RuntimeError('peer diagnostic tool hash/mode drift')
    result=dict(directory=str(directory),loader=str(directory/'ld-linux-x86-64.so.2'),ss=str(directory/'ss'),manifest_sha256=sha(manifest),files=rows)
    save('peer-diagnostic-tool',result);return result

def authenticate_qt_peer(endpoint,geometry,deadline,name,wait=False):
    from observe_display_backboardd_hid import process_lifetime
    viewer=geometry['viewer'];attempt=0
    tool=prepare_peer_tool() if wait and D else None
    while True:
        if process_lifetime(viewer['pid'])!=viewer:raise RuntimeError('endpoint Qt viewer identity changed')
        viewer_fds=[]
        if wait:
            for fd in Path('/proc',str(viewer['pid']),'fd').iterdir():
                try:target=os.readlink(fd)
                except OSError:continue
                if target.startswith('socket:['):viewer_fds.append(dict(fd=fd.name,inode=target[8:-1]))
        if tool:
            code="import os,sys;assert os.readlink('/proc/self/ns/net')==sys.argv[1];os.execv(sys.argv[2],sys.argv[2:])"
            command=D+['python3','-c',code,endpoint['network_namespace'],tool['loader'],'--library-path',tool['directory'],tool['ss'],'-xneH']
        else:command=['ss','-xenpH'] if wait else ['ss','-xnpH']
        text=input_command(name+('-'+str(attempt) if wait else ''),command,deadline)
        inodes={str(row['inode']) for row in endpoint['connected']};viewer_inodes={row['inode'] for row in viewer_fds}
        if wait:
            rows=[l for l in text.splitlines() if len(l.split())>=8 and l.split()[1]=='ESTAB' and l.split()[5] in viewer_inodes and l.split()[7] in inodes]
        else:rows=[l for l in text.splitlines() if 'ESTAB' in l and 'pid='+str(viewer['pid'])+',' in l and inodes.intersection(l.split())]
        if len(rows)>1 or (not rows and not wait):raise RuntimeError('endpoint Qt/bridge socket peer not unique')
        if rows:
            if process_lifetime(viewer['pid'])!=viewer:raise RuntimeError('endpoint Qt viewer birth changed during peer proof')
            result=dict(viewer=viewer,peer_row=rows[0],bridge_inodes=sorted(inodes),viewer_fds=viewer_fds,input_socket=endpoint['input_socket'],observations=attempt+1,
                        network_namespace=endpoint.get('network_namespace'),scope='owned viewer FD inode joined to registered bridge stream peer in its actual network namespace' if wait else 'owned viewer PID and peer inode')
            save(name+'-join',result);return result
        if time.monotonic()>=deadline:raise TimeoutError('actual Qt/bridge peer absent at input deadline')
        attempt+=1;time.sleep(min(.05,max(0,deadline-time.monotonic())))

def run_input_consumer(request_path,ready,geometry,deadline,fixture=None):
    """Qualified supervised hardware renderer and existing real Qt/XTEST route."""
    import threading
    from observe_display_backboardd_hid import process_lifetime
    request=json.loads(request_path.read_text());expected=request['lifetime']
    if not ready.get('ready') or ready['lifetime']!=expected:raise RuntimeError('consumer readiness identity mismatch')
    endpoint=dict(ready['endpoint']);endpoint['qt_peer']=authenticate_qt_peer(endpoint,geometry,deadline-request['reserve'],'qt-peer-before-arm',wait=request.get('whole_startup',False))
    if request.get('whole_startup'):
        endpoint['input_complete']=('/workspace/'+str((E/'qt-controlled-event.json').relative_to(ROOT))) if D else str(E/'qt-controlled-event.json')
        endpoint['input_transport']=dict(log=request['input_log'],before=request['input_log_before'])
    if request.get('dispatch_completion'):endpoint['dispatch_completion']=True
    request.update(mode='selected-hardware',consumer_endpoint=endpoint,bridge_lifetime=endpoint['bridge'],deadline=deadline,
        evidence=('/workspace/'+str((E/'consumer-capture').relative_to(ROOT))) if D else str(E/'consumer-capture'))
    if fixture:request['selected_fixture']=fixture
    path=E/'consumer-request.json';path.write_text(json.dumps(request))
    remote=lambda p:'/workspace/'+str(p.relative_to(ROOT)) if D else str(p)
    module='/workspace/tools' if D else str(ROOT/'tools')
    outcomes=[];stop=threading.Event()
    def inject_once():
        try:
            raw=E/'consumer-capture/raw.stdout'
            while not stop.is_set() and time.monotonic()<deadline-request['reserve']:
                if raw.exists():
                    armed=[json.loads(l.split(' ',1)[1]) for l in raw.read_text(errors='replace').splitlines(keepends=True) if l.endswith('\n') and l.startswith('SELECTED_ARMED ') and '"consumer": true' in l]
                    if armed:
                        row=armed[0]
                        if row['lifetime']!=expected or row['endpoint']!=endpoint or set(row['proofs'])!={'decode','service','dispatch'}:raise RuntimeError('consumer armed identity mismatch')
                        code="import sys,json;sys.path.insert(0,sys.argv[1]);import observe_display_backboardd_hid as h;r=json.load(open(sys.argv[2]));b=r['input_log_before'];f=open(r['input_log'],'rb');s=__import__('os').fstat(f.fileno());assert (s.st_dev,s.st_ino)==(b['device'],b['inode']) and s.st_size>=b['offset'];f.seek(b['offset']);print(json.dumps(h.authenticate_input_endpoint(r['lifetime'],r,f.read().decode())))"
                        fresh=json.loads(input_command('endpoint-before-input',D+['python3','-c',code,module,remote(path)],deadline-request['reserve']))
                        if any(fresh[k]!=endpoint[k] for k in ('original','bridge','port','generation','input_socket','network_namespace')):raise RuntimeError('input endpoint changed after arm')
                        authenticate_qt_peer(fresh,geometry,deadline-request['reserve'],'qt-peer-before-input',wait=request.get('whole_startup',False))
                        outcomes.append(qt_pointer_click(geometry,deadline-request['reserve']));return
                stop.wait(.005)
            raise TimeoutError('consumer arm absent before input deadline')
        except BaseException as ex:outcomes.append(dict(error=repr(ex)))
    thread=threading.Thread(target=inject_once);thread.start()
    try:
        capture=json.loads(deadline_record('consumer-observer',D+['python3',module+'/observe_display_backboardd_hid.py','--post-marker-request',remote(path),'--absolute-deadline',str(deadline)],deadline))
        save('consumer-observer-result',capture)
    finally:
        stop.set();thread.join(timeout=2);save('input-thread-result',outcomes)
        if thread.is_alive():raise RuntimeError('input thread failed to finish')
    supervision=json.loads(path.with_suffix('.supervision.json').read_text())
    if not supervision['group_reaped']:raise RuntimeError('consumer group not reaped')
    if len(outcomes)!=1 or 'error' in outcomes[0]:raise RuntimeError('input execution failed: '+repr(outcomes))
    hits=[json.loads(l.split(' ',1)[1]) for l in capture['stdout'].splitlines() if l.startswith('HID_SITE ')]
    returns=[json.loads(l.split(' ',1)[1]) for l in capture['stdout'].splitlines() if l.startswith('DISPATCH_RETURN ')]
    result=dict(endpoint=endpoint,event=outcomes[0],hits=hits,dispatch_hit=any(h['site']=='dispatch' for h in hits),
        capture=capture,supervision=supervision,acceptance=[False]*4,
        scope='authenticated site hits and raw arguments; no dispatch return or semaphore wake inferred')
    if request.get('dispatch_completion'):
        result.update(dispatch_returns=returns,balanced_dispatch_completed=[(r['packet']['sequence'],r['packet']['state']) for r in returns]==[(1,1),(2,2)],scope='actual selected down/up void-method caller continuations where reached; no numeric success status or downstream handling inferred')
    save('input-consumer-result',result);return result


def prepare_passive_input(candidate,context,deadline):
    from observe_display_backboardd_hid import clock_identity
    module='/workspace/tools' if D else str(ROOT/'tools')
    lifetime=json.loads(deadline_record('passive-lifetime',D+['python3','-c',
        "import sys,json;sys.path.insert(0,sys.argv[1]);from observe_display_backboardd_hid import process_lifetime;print(json.dumps(process_lifetime(int(sys.argv[2]))))",module,str(candidate['pid'])],deadline))
    if any(lifetime[k]!=candidate[k] for k in ('pid','birth','namespace')):raise RuntimeError('passive census lifetime changed')
    anchor=E/'passive-selection'
    request=dict(passive_startup=True,lifetime=lifetime,attempt=E.name,startup_context=context,
        deadline=deadline,reserve=1.,clock=clock_identity(),evidence='/workspace/'+str(anchor.relative_to(ROOT)) if D else str(anchor))
    save('passive-input-request',request);return E/'passive-input-request.json'


def startup_window(completed,whole=False,ui_completion=False):
    if ui_completion:
        return dict(deadline=completed+1200,old_checkpoint=completed+240,progress_checkpoint=completed+660,startup_seconds=1200,outer_seconds=1370,viewer_seconds=1560,reserve=1.)
    return dict(deadline=completed+(660 if whole else 240),old_checkpoint=completed+240,
                startup_seconds=660 if whole else 240,outer_seconds=830 if whole else 410,
                viewer_seconds=1020 if whole else 600,reserve=1.)


LSD_JOB_SHA='5fdb86a88d0b65fa614a9ea8521810bdae86581fb2eaa0305796fd8376d30205'


def catalogue_job_bytes(original,environment,runtime_root,stdout,stderr):
    """The existing original-job path/env/log transformations, fixed lsd only."""
    if __import__('hashlib').sha256(original).hexdigest()!=LSD_JOB_SHA:raise ValueError('original lsd plist differs')
    job=plistlib.loads(original)
    if job['Label']!='com.apple.lsd' or job['MachServices'].get('com.apple.lsd.mapdb') is not True:raise ValueError('original lsd declaration differs')
    job['RootedSimulatorPath']=True;job['ProgramArguments'][0]=runtime_root+job['ProgramArguments'][0]
    job['EnvironmentVariables']={**job.get('EnvironmentVariables',{}),**environment,'OBJC_PRINT_EXCEPTIONS':'YES','OBJC_PRINT_EXCEPTION_THROW':'YES','OS_ACTIVITY_DT_MODE':'YES'}
    job['StandardOutPath']=stdout;job['StandardErrorPath']=stderr
    return plistlib.dumps(job,sort_keys=False)


def catalogue_enumeration(text,lifetime,lookup_return):
    """Only original post-lookup AppDataStore count logs, with thread identity."""
    import re,datetime
    if lookup_return is None:return []
    result=[];pid=lifetime['nspid'][-1];thread=lookup_return['invocation']['thread_nspid'][-1]
    for line in text.splitlines():
        match=re.match(r'(\S+ \S+) SpringBoard\['+re.escape(pid)+r':(\d+)\].*LSEnumerator returned (zero|\d+) apps',line)
        if not match:continue
        stamp=datetime.datetime.fromisoformat(match[1]).timestamp()
        if stamp<lookup_return['unix_time']:continue
        result.append(dict(line=line,unix_time=stamp,apps=0 if match[3]=='zero' else int(match[3]),same_lookup_thread=match[2]==thread,original=lifetime,scope='original same-process post-lookup application enumeration log; same-thread relation recorded separately, not a traced enumerator return'))
    return result


def catalogue_failure_complete(lookup_return,daemon_terminal,outcomes):
    # Neither endpoint selection alone nor an unhit watch completes this round.
    return bool(lookup_return and outcomes and (lookup_return['raw_int_status']!=0 or daemon_terminal))


def catalogue_lookup_ready(sb,daemon,registered):
    return bool(registered and sb and sb.get('image') and sb.get('catalogue_xpc') and len(sb['tasks'])>1
                and daemon and daemon.get('image') and int(daemon['lifetime']['birth'])>int(sb['lifetime']['birth'])
                and daemon['lifetime']['namespace']==sb['lifetime']['namespace']
                and any(r['name'].startswith('com.apple.lsd.') and r['name'].endswith('.stderr.log') for r in daemon['log_routes']))


def observed_ui_terminals(rows):
    """A known process omitted by a passive scan can still be alive."""
    return {name:row for name,row in rows.items()
            if row.get('stat') is None or row['stat'].rsplit(')',1)[1].split()[0]=='Z'}


def catalogue_stage(evidence,*,restore=False,fixture_paths=None):
    """Install/remove only this absent original job and its separately owned logs."""
    import hashlib
    evidence=Path(evidence);evidence.mkdir(parents=True,exist_ok=True)
    if fixture_paths is None:
        configuration=C;logroot=A/'oslog';runtime=Path('/ios-mount-root')/owner.SUFFIX;binary=O/'usr/libexec/lsd';darwin_root=g(O)
        if evidence.parent.name!='coordinator-hid-mapdb-prerequisite-20261030-r48' or evidence.name not in ('attempt1','attempt2','attempt3'):raise ValueError('catalogue stage evidence owner differs')
        if sha(binary)!='c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1':raise ValueError('original lsd executable differs')
    else:
        configuration,logroot,runtime,binary,darwin_root=fixture_paths
        if not str(configuration).startswith('/mnt/DATA/xsim-linux-cache/display-backboardd-hid-container-deadline-20261030-r24/'):raise ValueError('catalogue stage fixture outside granted topic')
    job=configuration/'jobs/com.apple.lsd.plist';entry=evidence/'catalogue-stage-entry.json'
    if restore:
        state=json.loads(entry.read_text());removed=[];archives=[]
        if state['added_job'] and job.exists():
            if sha(job)!=state['job_sha256']:raise ValueError('catalogue staged job changed before restoration')
            job.unlink();removed.append(str(job))
        for name in state['added_logs']:
            path=Path(name)
            if path.exists():
                raw=path.read_bytes();st=path.stat();archive=evidence/('retired-'+path.name);archive.write_bytes(raw);archives.append(dict(source=str(path),archive=str(archive),inode=st.st_ino,device=st.st_dev,sha256=hashlib.sha256(raw).hexdigest(),size=len(raw)));path.unlink();removed.append(str(path))
        result=dict(restored=True,removed=removed,archives=archives,configuration=str(configuration),scope='only recorded added job/log paths removed; accepted entry files unchanged')
        (evidence/'catalogue-stage-restoration.json').write_text(json.dumps(result,indent=2)+'\n');return result
    original=(runtime/'System/Library/LaunchDaemons/com.apple.lsd.plist').read_bytes()
    if hashlib.sha256(original).hexdigest()!=LSD_JOB_SHA:raise ValueError('catalogue runtime job pin differs')
    stdout=logroot/('com.apple.lsd.r48-'+evidence.name+'.stdout.log');stderr=logroot/('com.apple.lsd.r48-'+evidence.name+'.stderr.log')
    intended=catalogue_job_bytes(original,json.loads((configuration/'environment.json').read_text()),darwin_root,g(stdout),g(stderr))
    present=job.exists();added_logs=[] if present else [str(stdout),str(stderr)]
    if any(Path(n).exists() for n in added_logs):raise ValueError('catalogue log path already exists; no overwrite')
    actual=job.read_bytes() if present else intended
    parsed=plistlib.loads(actual);source=plistlib.loads(original)
    for key in source:
        if key not in ('ProgramArguments','EnvironmentVariables') and parsed.get(key)!=source[key]:raise ValueError('catalogue existing original semantics differ: '+key)
    if parsed.get('ProgramArguments',[None])[0] not in ('/usr/libexec/lsd',darwin_root+'/usr/libexec/lsd'):raise ValueError('catalogue executable path differs')
    state=dict(path=str(job),sha256=hashlib.sha256(actual).hexdigest(),job_sha256=hashlib.sha256(actual).hexdigest(),source_sha256=LSD_JOB_SHA,original_hex=original.hex(),original=source,staged=parsed,added_job=not present,entry_present=present,added_logs=added_logs,binary_sha256=sha(binary),fixture=fixture_paths is not None)
    with entry.open('x') as out:json.dump(state,out,indent=2);out.write('\n')
    if not present:
        with job.open('xb') as out:out.write(intended)
        job.chmod(0o644)
        for n in added_logs:Path(n).touch(exist_ok=False);Path(n).chmod(0o666)
    return state


def retain_ui_frame(origin,png_bytes,directory):
    """Freeze this exact joined PNG and proof; never rename a later frame first."""
    import io,hashlib
    from PIL import Image
    report=origin['qt_report']
    if report.get('diagnostic'):raise ValueError('immutable UI frame is diagnostic')
    with Image.open(io.BytesIO(png_bytes)) as image:
        if hashlib.sha256(image.convert('RGBA').tobytes()).hexdigest()!=report['rgba_sha256']:raise ValueError('immutable UI frame pixels differ')
        width,height=image.size
    digest=hashlib.sha256(png_bytes).hexdigest();directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    stem='sequence-'+str(int(report['sequence']))+'-'+digest
    png=directory/(stem+'.png');proof=directory/(stem+'.json')
    row=dict(origin,png=dict(path=str(png),sha256=digest,rgba_sha256=report['rgba_sha256'],width=width,height=height),immutable_proof=str(proof))
    with png.open('xb') as out:out.write(png_bytes)
    png.chmod(0o444)
    with proof.open('x') as out:json.dump(row,out,indent=2);out.write('\n')
    proof.chmod(0o444)
    return row


class OriginalUIStartup:
    """One existing UI job composition, passive originals and real frame route."""
    def __init__(self,baseline,viewer,frame,*,completion=False,png=None,catalogue=None):
        from observe_display_backboardd_hid import process_lifetime
        self.viewer=process_lifetime(viewer.pid);self.frame=frame;self.known={};self.last=None;self.frames=[];self.retired=False;self.first_failure=None;self.index=0
        self.catalogue=catalogue;self.catalogue_attempted=False;self.catalogue_return=None;self.catalogue_terminal=None;self.catalogue_parent_held=False
        self.completion=completion;self.png=png;self.log_buffers={};self.log_hashes={};self.retained_sequences=set()
        logs={}
        for path in [*sorted((A/'oslog').glob('*.log')),A/'surface.log',A/'sfb.log',A/'hid.log']:
            raw=path.read_bytes();st=path.stat();self.log_hashes[path.name]=__import__('hashlib').sha256(raw);logs[path.name]=dict(path=str(path),device=st.st_dev,inode=st.st_ino,offset=len(raw),prefix_sha256=__import__('hashlib').sha256(raw).hexdigest())
        sfb=B/'display-hid-touch-property-host-handoff-20261024-sol-r1/sfb-listener'
        self.request=dict(baseline=baseline,logs=logs,known={},parent_configuration=g(C/'launchd_bootstrap.plist'),host_pins=dict(sfb=dict(path=str(sfb),sha256=sha(sfb))))
        if catalogue:self.request.update(include_lsd=True,catalogue_mode=True)
        save('ui-launch-preflight',dict(logs=logs,viewer=self.viewer,viewer_sha256=sha(HAND/'xsim-display'),jobs={name:dict(sha256=sha(C/'jobs'/('com.apple.'+name+'.plist')),plist=plistlib.loads((C/'jobs'/('com.apple.'+name+'.plist')).read_bytes())) for name in ('SpringBoard','backboardd')},staged_paths=[],input_requested=False))

    def poll(self,deadline):
        from observe_display_backboardd_hid import ui_frame_origin,process_lifetime
        self.request['known']=self.known
        if getattr(self,'completion',False):self.request['receive_context']=bool(self.frames)
        save('ui-probe-request',self.request)
        name='ui-passive-'+str(self.index);self.index+=1
        module='/workspace/tools' if D else str(ROOT/'tools');path='/workspace/'+str((E/'ui-probe-request.json').relative_to(ROOT)) if D else str(E/'ui-probe-request.json')
        result=json.loads(deadline_record(name,D+['python3',module+'/observe_display_backboardd_hid.py','--ui-probe',path],deadline));self.last=result
        for label,row in result['originals'].items():self.known[label]=row['lifetime']
        with (E/'ui-passive-samples.jsonl').open('a') as stream:stream.write(json.dumps(dict(monotonic=result['monotonic'],originals={k:dict(lifetime=v['lifetime'],image=v['image'],tasks=v['tasks'],operation=v.get('operation')) for k,v in result['originals'].items()},terminal=result['terminal']))+'\n')
        for label,row in result['logs'].items():
            raw=bytes.fromhex(row['raw_hex'])
            if getattr(self,'completion',False):
                with (E/('ui-'+label+'.raw')).open('ab') as stream:stream.write(raw)
                self.log_buffers[label]=self.log_buffers.get(label,b'')+raw
                self.log_hashes[label].update(raw);cursor=self.request['logs'][label];cursor.update(offset=cursor['offset']+len(raw),prefix_sha256=self.log_hashes[label].hexdigest())
                row['raw_hex']=self.log_buffers[label].hex()
            else:(E/('ui-'+label+'.raw')).write_bytes(raw)
        sb=result['originals'].get('SpringBoard')
        if sb and sb['image'] and self.first_failure is None:
            text=bytes.fromhex(result['logs'].get('com.apple.SpringBoard.stderr.log',{}).get('raw_hex','')).decode(errors='replace')
            import re
            lines=[l for l in text.splitlines() if re.search(r'SpringBoard\['+re.escape(sb['lifetime']['nspid'][-1])+r'[:\]]',l) and ('failure in Boolean BKSDisplayServicesStart' in l or 'Terminating app due to uncaught exception' in l)]
            if lines:
                self.first_failure=dict(lines=lines,original=sb,monotonic=result['monotonic'],scope='fresh original diagnostic with current descriptor routes; continuing this lifetime to frame/exit/bound')
                save('ui-first-original-diagnostic',self.first_failure)
        terminal=observed_ui_terminals({k:v for k,v in result['terminal'].items() if k in (('SpringBoard','backboardd','lsd') if getattr(self,'catalogue',None) else ('SpringBoard','backboardd'))})
        gaps={k:v for k,v in result['terminal'].items() if k not in observed_ui_terminals(result['terminal'])}
        if gaps:
            with (E/'ui-live-nonselection.jsonl').open('a') as out:out.write(json.dumps(dict(monotonic=result['monotonic'],rows=gaps,scope='known birth still nonterminal; current mapping selection unavailable in this sample'))+'\n')
        if terminal:
            save('ui-first-terminal',terminal)
            if getattr(self,'catalogue',None) and set(terminal)=={'lsd'}:
                self.catalogue_terminal=terminal
                if not self.catalogue_parent_held and result['originals'].get('parent',{}).get('image'):
                    save('catalogue-hold-parent-request',dict(parent=result['originals']['parent']['lifetime'],baseline=self.request['baseline']))
                    record('catalogue-hold-parent',D+['python3','/workspace/tools/observe_display_backboardd_hid.py','--ui-retire','/workspace/'+str((E/'catalogue-hold-parent-request.json').relative_to(ROOT))])
                    self.catalogue_parent_held=True
            else:self.retire();return True
        daemon=result['originals'].get('lsd')
        if getattr(self,'catalogue',None) and not self.catalogue_attempted and catalogue_lookup_ready(sb,daemon,(E/'registration-gate.json').exists()):
            from observe_display_backboardd_hid import clock_identity
            self.catalogue_attempted=True;self.request['catalogue_lookup_done']=True
            context=dict(baseline=self.request['baseline'],prefix=str(P),census_monotonic=result['monotonic'],registration_gate='/workspace/'+str((E/'registration-gate.json').relative_to(ROOT)),catalogue_original=True,catalogue_job=self.catalogue)
            import copy
            monitor=copy.deepcopy(self.request);monitor['known']={'lsd':daemon['lifetime']};monitor['baseline']['birth_floor']=int(daemon['lifetime']['birth']);monitor['host_pins']={};monitor['catalogue_lookup_done']=True
            monitor['logs']={k:v for k,v in monitor['logs'].items() if k.startswith('com.apple.lsd.r48-')}
            context['catalogue_monitor']=dict(request=monitor,parent=result['originals']['parent']['lifetime'],parent_baseline=self.request['baseline'])
            save('catalogue-first-authenticated-daemon',daemon)
            request=dict(mode='catalogue',attempt=E.name,lifetime=sb['lifetime'],startup_context=context,deadline=deadline,clock=clock_identity(),evidence='/workspace/'+str((E/'catalogue-lookup').relative_to(ROOT)),reserve=1.)
            save('catalogue-lookup-request',request)
            capture=json.loads(deadline_record('catalogue-lookup',D+['python3','/workspace/tools/observe_display_backboardd_hid.py','--post-marker-request','/workspace/'+str((E/'catalogue-lookup-request.json').relative_to(ROOT)),'--absolute-deadline',str(deadline)],deadline))
            save('catalogue-lookup-result',capture)
            state=capture.get('catalogue_daemon',{})
            if state.get('terminal'):self.catalogue_terminal={'lsd':state['terminal']}
            if state.get('parent_held'):self.catalogue_parent_held=True
            returns=[json.loads(line.split(' ',1)[1]) for line in capture['stdout'].splitlines() if line.startswith('CATALOGUE_RETURN ')]
            self.catalogue_return=returns[-1] if returns else None
            save('catalogue-original-lookup',dict(returned=self.catalogue_return,scope='actual original mapdb lookup call/caller; application enumeration remains separate'))
        if getattr(self,'catalogue',None) and sb and sb['image']:
            text=bytes.fromhex(result['logs'].get('com.apple.SpringBoard.stderr.log',{}).get('raw_hex','')).decode(errors='replace')
            outcomes=catalogue_enumeration(text,sb['lifetime'],self.catalogue_return)
            if outcomes:save('catalogue-enumeration-outcomes',outcomes)
            if catalogue_failure_complete(self.catalogue_return,self.catalogue_terminal,outcomes):
                save('catalogue-first-stopping-result',dict(lookup=self.catalogue_return,daemon_terminal=self.catalogue_terminal,enumeration=outcomes))
                return True
        report_path=E/'frame.json';host=result['originals'].get('sfb')
        if report_path.exists() and host:
            try:report=json.loads(report_path.read_text())
            except json.JSONDecodeError:return False
            qt=(E/'viewer.stderr').read_text(errors='replace')
            sfb=bytes.fromhex(result['logs']['sfb.log']['raw_hex']).decode(errors='replace')
            origin=ui_frame_origin(sfb,qt,report,result['originals'],host)
            if origin:
                from PIL import Image
                import hashlib,io
                png=self.png if getattr(self,'completion',False) else B/'coordinator-hid-r46-original-output-20261030/first-frame.png'
                try:
                    png_bytes=png.read_bytes()
                    with Image.open(io.BytesIO(png_bytes)) as pixels:
                        rgba=pixels.convert('RGBA')
                        if hashlib.sha256(rgba.tobytes()).hexdigest()!=report['rgba_sha256']:return False
                        origin['png']=dict(path=str(png),sha256=hashlib.sha256(png_bytes).hexdigest(),rgba_sha256=report['rgba_sha256'],width=rgba.width,height=rgba.height)
                except (OSError,ValueError):return False
                if process_lifetime(self.viewer['pid'])!=self.viewer:raise RuntimeError('UI Qt viewer birth changed')
                endpoint=dict(connected=host['connected'],network_namespace=host['network_namespace'],input_socket=str(self.frame))
                origin['qt_peer']=authenticate_qt_peer(endpoint,dict(viewer=self.viewer),deadline-1,'ui-frame-peer-'+str(self.index),wait=True)
                if getattr(self,'completion',False):
                    sequence=str(origin['qt_report']['sequence'])
                    if sequence not in self.retained_sequences:
                        origin=retain_ui_frame(origin,png_bytes,self.png.parent/'retained');self.retained_sequences.add(sequence);self.frames.append(origin)
                        save('ui-frame-evolution',[dict(sequence=f['qt_report']['sequence'],rgba_sha256=f['qt_report']['rgba_sha256'],source=f['source']['label'],png=f['png'],proof=f['immutable_proof']) for f in self.frames])
                    else:origin=next(f for f in self.frames if str(f['qt_report']['sequence'])==sequence)
                    save('ui-source-authenticated-frame',origin)
                    return False
                self.frames.append(origin);save('ui-source-authenticated-frame',origin)
                return origin['source']['label']=='SpringBoard' and origin['genuine_apple_output']
        return False

    def retire(self):
        if self.retired:return
        if not self.last or not self.last['originals'].get('parent',{}).get('image'):return
        save('ui-retire-request',dict(parent=self.last['originals']['parent']['lifetime'],baseline=self.request['baseline']))
        record('ui-parent-retirement-stop',D+['python3','/workspace/tools/observe_display_backboardd_hid.py','--ui-retire','/workspace/'+str((E/'ui-retire-request.json').relative_to(ROOT))],check=False)
        save('ui-retire-request',dict(parent=self.last['originals']['parent']['lifetime'],baseline=self.request['baseline'],terminate=True))
        record('ui-parent-retirement-kill',D+['python3','/workspace/tools/observe_display_backboardd_hid.py','--ui-retire','/workspace/'+str((E/'ui-retire-request.json').relative_to(ROOT))],check=False)
        self.retired=True

    def finish(self,timing):
        end=timing['deadline'];done=False
        while time.monotonic()<end-1:
            try:done=self.poll(end)
            except BaseException as ex:
                if getattr(self,'catalogue',None):save('catalogue-bounded-state',dict(error=repr(ex),deadline=end,last=self.last,lookup=self.catalogue_return,daemon_terminal=self.catalogue_terminal,frames=self.frames,scope='retained measured state at observer refusal/expiry; not a successful controller return'))
                raise
            if time.monotonic()>=timing['old_checkpoint'] and not (E/'old-240-checkpoint.json').exists():save('old-240-checkpoint',dict(planned=timing['old_checkpoint'],observed=time.monotonic(),continued_same_originals=True,originals=self.known,deadline=end))
            if getattr(self,'completion',False) and time.monotonic()>=timing['progress_checkpoint'] and not (E/'old-660-checkpoint.json').exists():save('old-660-checkpoint',dict(planned=timing['progress_checkpoint'],observed=time.monotonic(),continued_same_originals=True,originals=self.known,deadline=end))
            if done:break
            time.sleep(min(.5,max(0,end-1-time.monotonic())))
        result=dict(originals=self.known,last=self.last,frames=self.frames,first_original_diagnostic=self.first_failure,deadline=end,finished=time.monotonic(),ended_on_evidence=done,acceptance=[False]*4,input_generated=False,scope='actual UI lifetime/frame or concrete original boundary; missing frame alone has no backend diagnosis')
        save('ui-startup-result',result);return result

def main():
    global E
    if len(__import__('sys').argv)==3 and __import__('sys').argv[1]=='--catalogue-stage-request':
        request=json.loads(Path(__import__('sys').argv[2]).read_text());print(json.dumps(catalogue_stage(request['evidence'],restore=request.get('restore',False))),flush=True);return
    parser=argparse.ArgumentParser();parser.add_argument('--mapdb-prerequisite',action='store_true');parser.add_argument('--ui-completion',action='store_true');parser.add_argument('--ui-startup',action='store_true');parser.add_argument('--dispatch-completion',action='store_true');parser.add_argument('--whole-startup',action='store_true');parser.add_argument('--startup-verifier',action='store_true');parser.add_argument('--startup-operation',action='store_true');parser.add_argument('--passive-input',action='store_true');parser.add_argument('--genuine-input',action='store_true');parser.add_argument('--selected-hardware',action='store_true');parser.add_argument('--startup-census',action='store_true');parser.add_argument('--post-marker',action='store_true');parser.add_argument('--parent-withheld',action='store_true');parser.add_argument('--startup-first',action='store_true');parser.add_argument('--selected-header',action='store_true');parser.add_argument('--attempt',type=int,choices=(1,2,3,4),required=True);parser.add_argument('--registration-first',action='store_true');parser.add_argument('--parent-operation',action='store_true');parser.add_argument('--post-read',action='store_true');parser.add_argument('--initialization',action='store_true');parser.add_argument('--selection',action='store_true');parser.add_argument('--continuation',action='store_true');parser.add_argument('--parent-only',action='store_true');parser.add_argument('--loader',action='store_true');parser.add_argument('--registrar',action='store_true');parser.add_argument('--receiver',action='store_true');parser.add_argument('--qualification',type=Path);parser.add_argument('--baseline',type=Path);parser.add_argument('--replace-owned-receipt',type=Path);options=parser.parse_args()
    if options.mapdb_prerequisite:options.ui_completion=True
    if options.ui_completion:options.ui_startup=True
    if options.ui_startup:
        if options.dispatch_completion or options.startup_operation or options.startup_verifier:parser.error('ui-startup conflicts with completed input and intermediate tracing modes')
        options.whole_startup=True
    if options.dispatch_completion:options.whole_startup=True
    if options.whole_startup:
        if options.startup_verifier or options.startup_operation:parser.error('whole-startup conflicts with intermediate operation modes')
        options.passive_input=True
    if options.startup_verifier:options.startup_operation=True
    if options.startup_operation:options.passive_input=True
    if options.passive_input:
        if options.attempt not in ((1,2,3) if options.mapdb_prerequisite else ((2 if options.startup_verifier else 1),)):parser.error('passive-input is one original attempt; verifier continuation uses overall attempt2')
        options.genuine_input=True
    if options.genuine_input:
        options.selected_hardware=True
    if options.selected_hardware:
        if options.startup_census or options.post_marker:parser.error('selected-hardware conflicts with point snapshot modes')
        options.startup_census=True
    if options.startup_census and (options.post_marker or not (options.parent_withheld and options.registration_first and options.startup_first)):parser.error('startup-census requires parent-withheld registration-first startup-first and conflicts with post-marker')
    if options.post_marker and not (options.parent_withheld and options.registration_first and options.startup_first):parser.error('post-marker requires parent-withheld registration-first startup-first')
    if options.parent_withheld and not (options.registration_first and options.startup_first):parser.error('parent-withheld requires registration-first and startup-first')
    if options.startup_first and (not options.registration_first or options.selected_header or options.attempt>3):parser.error('startup-first requires registration-first, no selected-header, and attempt <=3')
    if options.selected_header and not options.registration_first:parser.error('selected-header requires registration-first')
    if options.registration_first:
        if any((options.parent_operation,options.post_read,options.receiver,options.loader,options.parent_only,options.registrar)):parser.error('registration-first conflicts with other observation modes')
        if not options.qualification:parser.error('registration-first requires exact qualification')
        from observe_display_hid_receiver import validate_qualification
        if options.post_marker or options.startup_census:
            from launch_qualified_observer import validate
            validate('suite-v1',options.qualification,**post_marker_qualification_inputs())
        else:validate_qualification(options.qualification)
        options.initialization=True
    if options.parent_operation and options.post_read:parser.error('distinct parent operation and post-read modes conflict')
    if options.parent_operation:options.initialization=True
    if options.post_read:options.initialization=True
    if options.initialization:options.selection=True
    if options.selection:options.continuation=True
    if options.continuation:
        if options.receiver or options.loader or options.registrar or options.parent_only:parser.error('continuation uses only parent and passive observation')
        if not options.baseline:parser.error('continuation requires current baseline')
        current_lifetimes(options.baseline)
    if options.selection:options.registrar=True
    if options.receiver:
        options.registrar=True
        if not options.qualification or not options.baseline:parser.error('receiver requires exact qualification and current baseline')
        from observe_display_hid_receiver import validate_qualification
        validate_qualification(options.qualification)
        current_lifetimes(options.baseline)
    if options.registrar and options.loader:parser.error('--registrar uses reduced parent tracing; --loader conflicts')
    E=ROOT/('.cache/evidence/'+topic_paths(options.post_read,options.parent_operation,options.registration_first,options.selected_header,options.startup_first,options.parent_withheld,options.post_marker,options.startup_census,options.selected_hardware)[0] if options.initialization else '.cache/evidence/display-backboardd-hid-credential-selection-20261029-r10' if options.selection else '.cache/evidence/display-backboardd-hid-continuation-20261029-r9' if options.continuation else '.cache/evidence/display-backboardd-hid-receiver-20261029-r8' if options.receiver else '.cache/evidence/display-backboardd-hid-registrar-20261029-r5' if options.registrar else '.cache/evidence/display-backboardd-hid-loader-20261029-r4' if options.loader else '.cache/evidence/display-backboardd-hid-alias-20261029-r3')/('attempt'+str(options.attempt));
    if options.genuine_input:E=ROOT/'.cache/evidence/coordinator-hid-genuine-input-consumer-20261030-r41/continuation'/('attempt'+str(options.attempt))
    if options.passive_input:E=ROOT/'.cache/evidence/coordinator-hid-passive-input-20261030-r42'/('attempt'+str(options.attempt))
    if options.startup_operation:E=ROOT/'.cache/evidence/coordinator-hid-startup-pending-call-20261030-r43'/('attempt'+str(options.attempt))
    if options.startup_verifier:E=ROOT/'.cache/evidence/coordinator-hid-startup-pending-call-20261030-r43/continuation'/('attempt'+str(options.attempt))
    if options.whole_startup:E=ROOT/'.cache/evidence/coordinator-hid-startup-to-input-20261030-r44'/('attempt'+str(options.attempt))
    if options.dispatch_completion:E=ROOT/'.cache/evidence/coordinator-hid-balanced-dispatch-completion-20261030-r45'/('attempt'+str(options.attempt))
    if options.ui_startup:E=ROOT/'.cache/evidence/coordinator-hid-original-springboard-output-20261030-r46'/('attempt'+str(options.attempt))
    if options.ui_completion:E=ROOT/'.cache/evidence/coordinator-hid-progress-to-springboard-ui-20261030-r47'/('attempt'+str(options.attempt))
    if options.mapdb_prerequisite:E=ROOT/'.cache/evidence/coordinator-hid-mapdb-prerequisite-20261030-r48'/('attempt'+str(options.attempt))
    E.mkdir(parents=True,exist_ok=False);owner.E=E
    record('previous-logs',D+['tar','-cf',str(A/(('mapdb-r48-attempt' if options.mapdb_prerequisite else 'ui-completion-r47-attempt' if options.ui_completion else 'original-ui-r46-attempt' if options.ui_startup else 'dispatch-completion-r45-attempt' if options.dispatch_completion else 'whole-startup-r44-attempt' if options.whole_startup else 'startup-operation-r43-attempt' if options.startup_operation else 'passive-input-r42-attempt' if options.passive_input else 'genuine-input-r41-attempt' if options.genuine_input else topic_paths(options.post_read,options.parent_operation,options.registration_first,options.selected_header,options.startup_first,options.parent_withheld,options.post_marker,options.startup_census,options.selected_hardware)[1] if options.initialization else 'credential-r10-attempt' if options.selection else 'receiver-r9-attempt' if options.continuation else 'receiver-r8-attempt' if options.receiver else 'registrar-r5-attempt' if options.registrar else 'loader-r4-attempt' if options.loader else 'alias-r3-attempt')+str(options.attempt)+'-previous-logs.tar')),'-C',str(A),'oslog','surface.log','sfb.log','hid.log'],check=False)
    if not C.exists():raise RuntimeError('existing owner configuration required; setup forbidden')
    m=json.loads((C/'manifest.json').read_text())
    if options.registration_first:save('configuration-before',{str(p.relative_to(C)):dict(sha256=sha(p),hex=p.read_bytes().hex()) for p in C.rglob('*') if p.is_file()})
    labels=[];streams=[];processes=[];registered=loaded=False;ui=None;catalogue=None;frame=A/'frame.sock';inp=A/'input.sock';tick=time.monotonic()
    launch=g(BR/'launchctl-context');inject=lambda names:':'.join(g(BR/n) for n in names)
    rv=g(B/'bootstrap-host-rendezvous-numeric-v53-v2/bootstrap-host-rendezvous');client=g(O/'usr/lib/system/host/liblaunch_sim.dylib')
    def start(name,cmd,env=None):
        output=E/(name+'.stdout')
        if (options.continuation or options.loader or options.registrar) and (name in ('parent-observer','registrar-observer') or name.startswith('initialization-')):
            destination=A/((topic_paths(options.post_read,options.parent_operation,options.registration_first,options.selected_header,options.startup_first,options.parent_withheld,options.post_marker,options.startup_census,options.selected_hardware)[1] if options.initialization else 'credential-r10-attempt' if options.selection else 'receiver-r9-attempt' if options.continuation else 'receiver-r8-attempt' if options.receiver else 'registrar-r5-attempt' if options.registrar else 'loader-r4-attempt')+str(options.attempt)+'-'+name+'.stdout');output.symlink_to(destination);output=destination
        out=output.open('x');err=(E/(name+'.stderr')).open('x');streams.extend([out,err]);p=subprocess.Popen(cmd,stdout=out,stderr=err,env=env);processes.append(p);save(name+'-start',dict(command=cmd,pid=p.pid,unix_time=time.time()));return p
    try:
        assert not census('originals-before')
        if options.startup_census:
            baseline=json.loads(record('startup-baseline',D+['python3','-c',"import os,time,json;print(json.dumps(dict(namespace=os.readlink('/proc/self/ns/pid'),monotonic=time.monotonic(),birth_floor=int(float(open('/proc/uptime').read().split()[0])*os.sysconf('SC_CLK_TCK')))))"]))
            owner_host=json.loads(record('startup-owner-host',D+['python3','-c',"import json,sys;sys.path.insert(0,'/workspace/tools');from observe_display_backboardd_hid import process_lifetime;print(json.dumps(process_lifetime(6831)))"]))
            if owner_host['birth']!='3894019':raise RuntimeError('retained launchd birth changed')
            baseline.update(observer_namespace=baseline['namespace'],namespace=owner_host['namespace'],owner_host=owner_host)
            baseline.update(attempt=E.name,originals=[],prefix=str(P))
            save('startup-baseline',baseline)
        record('mount-alias',D+['python3','/workspace/tools/run_display_hid_aux.py','alias','--original-sha',sha(B/'host-runtime-mount'/owner.SUFFIX/'usr/lib/system/libsystem_sim_kernel.dylib')]+(['--replace-owned-receipt',str(options.replace_owned_receipt)] if options.replace_owned_receipt else [])+(['--baseline','/workspace/'+str(options.baseline.resolve().relative_to(ROOT))] if options.baseline else []))
        xv=subprocess.Popen(['Xvfb','-displayfd','1','-screen','0','800x1000x24','-nolisten','tcp'],stdout=subprocess.PIPE,stderr=(E/'xvfb.stderr').open('w'),text=True);processes.append(xv)
        display=':'+xv.stdout.readline().strip();environment=dict(os.environ,DISPLAY=display,QT_QPA_PLATFORM='xcb',QT_XCB_NO_XI2='1')
        viewer_extra=[]
        if options.ui_startup:
            png=B/('coordinator-hid-r48-original-output-20261030/attempt'+str(options.attempt)+'/current-frame.png' if options.mapdb_prerequisite else 'coordinator-hid-r47-original-output-20261030/current-frame.png' if options.ui_completion else 'coordinator-hid-r46-original-output-20261030/first-frame.png')
            if png.exists():raise RuntimeError('UI output artifact already exists; one attempt only')
            png.parent.mkdir(parents=True,exist_ok=True);viewer_extra=['--save-frame',str(png)]
        viewer=start('viewer',[str(HAND/'xsim-display'),'--socket',str(frame),'--input-socket',str(inp),'--report',str(E/'frame.json'),'--timeout',str(startup_window(0,options.whole_startup,options.ui_completion)['viewer_seconds'])]+viewer_extra,environment)
        end=time.monotonic()+15
        while not frame.exists():
            assert viewer.poll() is None and time.monotonic()<end;time.sleep(.1)
        if options.ui_startup:
            windows=input_command('ui-window-search',['env','DISPLAY='+display,'xdotool','search','--sync','--onlyvisible','--pid',str(viewer.pid)],time.monotonic()+15).splitlines()
            if len(windows)!=1:raise RuntimeError('UI owned Qt window is not unique')
            input_command('ui-transport-label',['env','DISPLAY='+display,'xdotool','set_window','--name','Linux Qt transport: waiting for authenticated Apple output',windows[0]],time.monotonic()+15)
        if options.genuine_input and not options.ui_startup:input_geometry=prepare_qt_input(display,viewer,frame,time.monotonic()+15,label_fixture=options.whole_startup)
        base=['XSIM_HOST_BOOTSTRAP_CONTEXT=inherited','DYLD_FORCE_FLAT_NAMESPACE=1','DYLD_FRAMEWORK_PATH='+g(BR)]
        hosts={
            'surface':['DYLD_LIBRARY_PATH='+g(ADD),'DYLD_FRAMEWORK_PATH='+g(ADD)+':'+g(BR),'XSIM_HOST_XPC_STRING_WIRE=1','DYLD_INSERT_LIBRARIES='+inject(['XsimUlock.dylib','XsimXPCShmem.dylib','XsimXPCStringWire.dylib']),g(ADD/'iosurface-remote-server'),'--service','com.apple.IOSurface.Remote'],
            'sfb':['SIMULATOR_FRAMEBUFFER_FRAMEWORK=1','XSIM_SFB_TRACE_WIRE=1','DYLD_LIBRARY_PATH='+g(HAND),'DYLD_INSERT_LIBRARIES='+inject(['XsimLog.dylib','XsimWeakMap.dylib','XsimFence.dylib','XsimUlock.dylib']),g(B/'display-hid-touch-property-host-handoff-20261024-sol-r1/sfb-listener'),'com.apple.CoreSimulator.SimFramebufferServer',g(frame),'--runtime','--width','1170','--height','2532','--scale','3','--refresh-centihz','14388','--display-name','LCD','--apple-library',g(B/'apple-system26/Library/Developer/PrivateFrameworks/CoreSimulator.framework/Versions/A/Frameworks/SimFramebuffer.framework/Versions/A/SimFramebuffer'),'--trace-origin','1'],
            'hid':['XSIM_INDIGO_TRACE_ORIGIN=1',g(BR/'indigo-input-bridge'),g(inp)]}
        if options.genuine_input:
            input_stat=(A/'hid.log').stat()
            input_before=dict(device=input_stat.st_dev,inode=input_stat.st_ino,offset=input_stat.st_size)
            save('input-log-before',input_before)
        for name,args in hosts.items():
            label='org.xsim.DisplayHIDAux.r1.'+name;labels.append(label)
            record('submit-'+name,G+[launch,'submit','-l',label,'-o',g(A/(name+'.log')),'-e',g(A/(name+'.log')),'--','/usr/bin/env',*base,*args])
            wait_text(A/(name+'.log'),{'surface':'IOSurface.Remote ready','sfb':'presentation listener ready','hid':'registration listener ready'}[name])
        record('prepare-tmp',G+['/bin/mkdir','-p','/private/var/tmp']);record('prepare-tmp-mode',G+['/bin/chmod','1777','/private/var/tmp'])
        record('configuration-root-owner',D+['chown','-R','root:root',str(C),str(A/'device')])
        record('device-user-owner',D+['chown','-R','1000:1000',str(A/'device/data')])
        record('configuration-safe-mode',D+['chmod','-R','go-w',str(C)])
        def start_parent():
            ready=E/'parent-ready';parent_observer=start('parent-observer',D+['python3','/workspace/tools/observe_display_hid_parent.py','--ready','/workspace/'+str(ready.relative_to(ROOT))]+(['--loader'] if options.loader else [])+(['--parent-operation'] if options.parent_operation else [])+(['--registration-gate','/workspace/'+str((E/'registration-gate.json').relative_to(ROOT)),'--attempt',E.name] if options.registration_first else []))
            if not options.registration_first:wait_text(ready,'watching',10)
            phase_marker('parent-observer-started')
            return parent_observer
        parent_observer=None
        if not options.registration_first:parent_observer=start_parent()
        if options.receiver:
            server=current_lifetimes(options.baseline)[0]
            save('current-identities-before-attach',current_lifetimes(options.baseline))
            start('receiver-observer',D+['python3','/workspace/tools/observe_display_hid_receiver.py','--pid',str(server['pid']),'--birth',server['birth'],'--qualification','/workspace/'+str(options.qualification.resolve().relative_to(ROOT)),'--baseline','/workspace/'+str(options.baseline.resolve().relative_to(ROOT))])
            wait_text(E/'receiver-observer.stdout','RECEIVER_ARMED',15)
        startup_log=A/'oslog/com.apple.backboardd.stderr.log'
        marker_cursor=None
        if options.post_marker or options.startup_census:
            from observe_display_backboardd_hid import MarkerCursor
            marker_cursor=MarkerCursor(startup_log,E.name)
            save('marker-cursor-before',dict(device=marker_cursor.stat.st_dev,inode=marker_cursor.stat.st_ino,offset=marker_cursor.offset,prefix_hex=marker_cursor.prefix.hex()))
        startup_before=(startup_log.stat().st_ino,startup_log.stat().st_size) if startup_log.exists() else (None,0)
        save('startup-log-before',dict(inode=startup_before[0],size=startup_before[1]))
        if options.initialization and not options.startup_first:
            early_ready=E/'early-ready'
            start('initialization-early',D+['python3','/workspace/tools/observe_display_backboardd_hid.py','--initialization-watch','/workspace/'+str(early_ready.relative_to(ROOT))]+(['--selected-header'] if options.selected_header else []))
            wait_text(early_ready,'watching',10)
        if options.initialization and not options.passive_input:
            proxy_ready=E/'proxy-ready'
            start('initialization-proxy',D+['python3','/workspace/tools/observe_display_backboardd_hid.py','--proxy-watch','/workspace/'+str(proxy_ready.relative_to(ROOT))]+(['--post-read'] if options.post_read else [])+(['--parent-operation'] if options.parent_operation or options.registration_first else []))
            wait_text(proxy_ready,'watching',10)
            phase_marker('initialization-observers-ready')
        reserve_original(E)
        if not options.ui_startup:record('status-before-original',['python3',str(ROOT/'tools/status.py')])
        if options.mapdb_prerequisite:
            save('catalogue-stage-request',dict(evidence='/workspace/'+str(E.relative_to(ROOT))))
            catalogue=json.loads(record('catalogue-stage',D+['python3','/workspace/tools/verify_display_backboardd_hid.py','--catalogue-stage-request','/workspace/'+str((E/'catalogue-stage-request.json').relative_to(ROOT))]))
            save('configuration-staged',{str(p.relative_to(C)):dict(sha256=sha(p),hex=p.read_bytes().hex()) for p in C.rglob('*') if p.is_file()})
        if options.ui_startup:ui=OriginalUIStartup(baseline,viewer,frame,completion=options.ui_completion,png=png,catalogue=catalogue)
        record('disk-before-original',['python3',str(ROOT/'tools/disk_floor.py')])
        loaded=True;record('load-original',G+['/bin/launchctl','load',g(C/'parent-job.plist')])
        if options.parent_only:
            parent_observer.wait(timeout=45)
            save('parent-observer-exit',dict(exit_code=parent_observer.returncode))
            return
        registrar=G+ ['env','XSIM_BOOTSTRAP_REGISTRAR_EUID=1000',rv,'register-parent',client,m['parent_service']]
        if (options.loader or options.registrar) and not options.passive_input:
            registrar_ready=E/'registrar-ready'
            start('registrar-observer',D+['python3','/workspace/tools/'+('observe_display_hid_registrar.py' if options.registrar else 'observe_display_hid_loader.py'),'--output',str(A/((topic_paths(options.post_read,options.parent_operation,options.registration_first,options.selected_header,options.startup_first,options.parent_withheld,options.post_marker,options.startup_census,options.selected_hardware)[1] if options.initialization else 'credential-r10-attempt' if options.selection else 'receiver-r9-attempt' if options.continuation else 'receiver-r8-attempt' if options.receiver else 'registrar-r5-attempt' if options.registrar else 'loader-r4-attempt')+str(options.attempt)+'-registrar.trace')),'--ready','/workspace/'+str(registrar_ready.relative_to(ROOT))]+(['--selection'] if options.selection else []))
            wait_text(registrar_ready,'watching',10)
        record('disk-before-registrar',['python3',str(ROOT/'tools/disk_floor.py')])
        phase_marker('registration')
        registered=True
        startup_witness=None
        def collect_startup(rows):
            from observe_display_backboardd_hid import startup_suffix
            candidates=[r for r in rows if r['argv'].strip().endswith('/usr/libexec/backboardd')]
            def authenticate(row):
                return json.loads(record('startup-auth-'+str(row['pid']),D+['python3','/workspace/tools/observe_display_backboardd_hid.py','--passive','--pid',str(row['pid']),'--birth',row['birth']]))
            suffix=startup_suffix(startup_log,startup_before,candidates,strict=True,authenticate=authenticate)
            save('startup-log-suffix-'+str(time.monotonic_ns()),suffix)
            if suffix['matched']:
                save('startup-witness',dict(suffix=suffix,monotonic=time.monotonic(),phase='registration' if registration.poll() is None else 'post-registration'))
                return next(c for c in candidates if c['pid']==suffix['matched'][0])
        if options.selection:
            registration_tick=time.monotonic();registration=start('register-parent',registrar)
            early_selected=None
            while registration.poll() is None and time.monotonic()-registration_tick<160:
                rows=census('during-registration-'+str(time.monotonic_ns()))
                if ui is not None and ui.poll(registration_tick+160):
                    phase_marker('ui-original-terminal-during-registration');break
                if options.selected_hardware and not options.passive_input and early_selected is None:
                    candidates=[r for r in rows if r['argv'].strip().endswith('/usr/libexec/backboardd')]
                    if candidates:
                        launch=dict(command=registrar,monotonic=registration_tick,
                                    reservation='/workspace/'+str((E/'original-reserved.json').relative_to(ROOT)),
                                    reservation_sha256=sha(E/'original-reserved.json'))
                        context=dict(baseline=baseline,prefix=str(P),census_monotonic=time.monotonic(),registration_launch=launch)
                        phase_marker('early-selected-dispatch')
                        early_selected=dispatch_fresh_marker(marker_cursor,candidates[0],registration_tick+120,startup_context=context,selected_hardware=True)
                if options.startup_first and not options.startup_census and startup_witness is None:startup_witness=collect_startup(rows)
                time.sleep(.02 if options.selected_hardware else 2)
            if registration.poll() is None:registration.kill();registration.wait()
            registration_completed=time.monotonic()
            for stream in streams:stream.flush()
            save('register-parent',dict(command=registrar,exit_code=registration.returncode,elapsed_seconds=time.monotonic()-registration_tick,stdout=(E/'register-parent.stdout').read_text(),stderr=(E/'register-parent.stderr').read_text()))
        else:
            record('register-parent',registrar,check=not options.continuation)
            registration_completed=time.monotonic()
        completed=phase_marker('post-registration',registration_completed)['monotonic']
        timing=startup_window(completed,options.whole_startup,options.ui_completion);end=timing['deadline'];bb=startup_witness;authenticated=set()
        if options.whole_startup:save('startup-window',timing)
        def readiness():
            request_path=E/('passive-input-request.json' if options.passive_input else 'post-marker-request.json')
            request=json.loads(request_path.read_text());request.update(input_log=str(A/'hid.log'),input_log_before=input_before,input_socket=str(inp),current_operation=options.startup_operation,verifier_profile=options.startup_verifier)
            if options.whole_startup:request.update(whole_startup=True,old_checkpoint=timing['old_checkpoint'])
            if options.dispatch_completion:request['dispatch_completion']=True
            request_path.write_text(json.dumps(request))
            result=json.loads(deadline_record('input-readiness',D+['python3','-c',"import sys,json;sys.path.insert(0,'/workspace/tools');import observe_display_backboardd_hid as h;print(json.dumps(h.measure_input_readiness(sys.argv[1],float(sys.argv[2]))))",'/workspace/'+str(request_path.relative_to(ROOT)),str(end)],end))
            save('input-readiness-result',result)
            try:
                if options.startup_operation:
                    if result['final']['selection']['mappings'] or result['final']['selection']['registrations']:raise RuntimeError('HID readiness changed; absent-startup operation capture not applicable')
                    request.update(mode='selected-hardware',evidence='/workspace/'+str((E/'current-operation').relative_to(ROOT)),deadline=end)
                    save('current-operation-request',request)
                    result=json.loads(deadline_record('current-operation',D+['python3','/workspace/tools/observe_display_backboardd_hid.py','--post-marker-request','/workspace/'+str((E/'current-operation-request.json').relative_to(ROOT)),'--absolute-deadline',str(end)],end))
                elif result.get('ready'):result=run_input_consumer(request_path,result,input_geometry,end)
                save('measurement',result)
                if options.whole_startup and not (E/'old-240-checkpoint.json').exists():save('old-240-checkpoint',dict(planned=timing['old_checkpoint'],finished=time.monotonic(),status='whole operation ended before checkpoint; no retroactive sample'))
            finally:
                # Preserve host transport output on consumer failure as well.
                stat=(A/'hid.log').stat()
                if (stat.st_dev,stat.st_ino)!=(input_before['device'],input_before['inode']):raise RuntimeError('input transport log rotated')
                with (A/'hid.log').open('rb') as log:log.seek(input_before['offset']);(E/'input-transport.raw').write_bytes(log.read())
        if options.ui_startup:
            if registration.returncode==0:open_registration_gate(E,registrar,client,m['parent_service'],completed,None)
            result=ui.finish(timing);save('measurement',result);return
        if options.registration_first:
            open_registration_gate(E,registrar,client,m['parent_service'],completed,None if options.parent_withheld else start_parent)
            if (options.post_marker or options.startup_census) and not (E/'registration-gate.json').exists():raise RuntimeError('post-marker registration refused')
            if options.parent_withheld:phase_marker('parent-observer-withheld')
            if options.selected_hardware and early_selected is not None:
                if options.genuine_input:readiness();return
                startup=continue_service_startup(deadline=end)
                save('measurement',dict(early_selected=True,startup=startup,acceptance=[False]*4));return
        startup_log=A/'oslog/com.apple.backboardd.stderr.log'
        while bb is None and time.monotonic()<end:
            rows=(json.loads(deadline_record('census-'+str(time.monotonic_ns()),D+['python3','/workspace/tools/observe_display_backboardd_hid.py'],end)) if (options.post_marker or options.startup_census) else census('census-'+str(time.monotonic_ns())))
            candidates=[r for r in rows if r['argv'].strip().endswith('/usr/libexec/backboardd')]
            if options.whole_startup and not candidates and time.monotonic()>=timing['old_checkpoint'] and not (E/'old-240-checkpoint.json').exists():
                save('old-240-checkpoint',dict(planned=timing['old_checkpoint'],observed=time.monotonic(),phase='original mapping not yet selected',continued_same_launch=True,deadline=end))
            if options.continuation and not options.startup_first:
                for candidate in candidates:
                    key=(candidate['pid'],candidate['birth'])
                    if key not in authenticated:
                        record('backboardd-auth-'+str(candidate['pid']),D+['python3','/workspace/tools/observe_display_backboardd_hid.py','--passive','--pid',str(candidate['pid']),'--birth',candidate['birth']]);authenticated.add(key)
            if options.startup_census:
                if candidates:
                    context=dict(baseline=baseline,prefix=str(P),census_monotonic=time.monotonic(),
                                 registration_gate='/workspace/'+str((E/'registration-gate.json').relative_to(ROOT)))
                    if options.passive_input:
                        prepare_passive_input(candidates[0],context,end);readiness();return
                    dispatch_fresh_marker(marker_cursor,candidates[0],end,startup_context=context,selected_hardware=options.selected_hardware)
                    if options.genuine_input:readiness();return
                    startup=continue_service_startup(deadline=end) if options.selected_hardware else None
                    save('measurement',dict(startup_census=True,startup=startup,acceptance=[False]*4));return
            if options.post_marker:
                import re
                suffix=read_marker(marker_cursor,E.name,end)
                for candidate in candidates:
                    ids=next(l.split()[1:] for l in candidate['status'].splitlines() if l.startswith('NSpid:'))
                    if re.search(rb'backboardd\['+ids[-1].encode()+rb'(?::|\])[^\n]*StartWindowServer: main display info:',bytes.fromhex(suffix['raw_hex'])):
                        dispatch_fresh_marker(marker_cursor,candidate,end)
                        save('measurement',dict(post_marker=True,acceptance=[False]*4));return
            log=startup_log
            if options.startup_first:
                bb=collect_startup(rows)
                if bb:break
            elif options.registration_first:
                from observe_display_backboardd_hid import startup_suffix
                suffix=startup_suffix(log,startup_before,candidates)
                save('startup-log-suffix',suffix)
                if suffix['matched']:
                    bb=next(c for c in candidates if c['pid']==suffix['matched'][0]);break
            elif candidates and log.exists() and 'startup complete' in log.read_bytes()[startup_before[1] if log.stat().st_ino==startup_before[0] else 0:].decode(errors='replace'):
                bb=candidates[0];break
            time.sleep(min(.02,max(0,end-time.monotonic())) if (options.post_marker or options.startup_census) else 2)
        if not bb and options.passive_input:
            save('measurement',dict(pointer_generated=False,consumer_hit=False,missing='no original backboardd executable mapping selected before absolute deadline',deadline=end,acceptance=[False]*4));return
        if not bb:raise RuntimeError('original backboardd startup complete not observed within 240 seconds')
        if options.initialization and not options.startup_first:
            output=E/'initialization-early.stdout'
            from observe_display_backboardd_hid import initialization_join
            if not output.exists() or (not initialization_join(output.read_text(),bb) if options.registration_first else '"name": "backboardd_main"' not in output.read_text()):
                raise RuntimeError('startup log lacks executed original backboardd main join')
        save('backboardd-startup',bb)
        if options.registration_first:
            save('measurement',dict(backboardd=bb,acceptance=[False]*4));return
        if options.continuation and not options.initialization:
            save('measurement',dict(backboardd=bb,authenticated_births=sorted(authenticated),acceptance=[False]*4));return
        observer=start('observer',D+['python3','/workspace/tools/observe_display_backboardd_hid.py','--pid',str(bb['pid']),'--birth',bb['birth']])
        wait_text(E/'observer.stdout','HID_OBSERVER_ARMED')
        qt_pointer_click(prepare_qt_input(display,viewer,frame,end),end)
        time.sleep(5);save('after-input',census('after-input-census'))
        # Signal the owned GDB, whose detach leaves the original running.
        record('observer-interrupt',D+['pkill','-INT','-x','gdb']);observer.wait(timeout=20)
        save('measurement',dict(pointer_generated=True,consumer_verified='HID_SITE dispatch' in (E/'observer.stdout').read_text(),backboardd=bb,acceptance=[False]*4,fixture='Linux transport viewport, not an Apple frame'))
    except BaseException as ex:
        import traceback
        save('failure',dict(error=repr(ex),traceback=traceback.format_exc()));raise
    finally:
        if 'marker_cursor' in locals() and marker_cursor is not None:marker_cursor.close()
        phase_marker('cleanup')
        if ui is not None:ui.retire()
        if options.registration_first and 'startup_before' in locals():
            from observe_display_backboardd_hid import startup_suffix
            save('startup-log-final',startup_suffix(startup_log,startup_before,[]))
        save('cleanup-start',dict(unix=time.time(),monotonic=time.monotonic()))
        record('detach-gdb',D+['pkill','-INT','-x','gdb'],check=False)
        if registered:
            if ui is not None and ui.retired:save('unregister-after-ui-retirement',dict(skipped=True,reason='fresh original child launcher forcibly retired to prevent KeepAlive replay; host parent job unload follows, endpoint disappearance independently checked'))
            else:
                record('disk-before-unregister',['python3',str(ROOT/'tools/disk_floor.py')])
                record('unregister',G+['env','XSIM_BOOTSTRAP_REGISTRAR_EUID=1000',rv,'unregister-parent',client,m['parent_service']],check=False)
        if loaded:
            record('disk-before-unload',['python3',str(ROOT/'tools/disk_floor.py')])
            record('unload',G+['/bin/launchctl','unload',g(C/'parent-job.plist')],check=False)
        # Only original processes in this private container are eligible for cleanup.
        for row in census('cleanup-survivors'):
            record('cleanup-'+str(row['pid']),D+['python3','-c',"import os,pathlib,signal,sys;p=pathlib.Path('/proc')/sys.argv[1];assert(p/'stat').read_text().rsplit(')',1)[1].split()[19]==sys.argv[2];f=os.pidfd_open(int(sys.argv[1]));signal.pidfd_send_signal(f,signal.SIGKILL);os.close(f)",str(row['pid']),row['birth']],check=False)
        for label in reversed(labels):record('remove-'+label,G+[launch,'remove',label],check=False)
        for p in reversed(processes):
            if p.poll() is None:
                p.terminate()
                try:p.wait(timeout=8)
                except subprocess.TimeoutExpired:p.kill();p.wait()
        save('background-process-exits',[dict(pid=p.pid,command=p.args,exit_code=p.returncode) for p in processes])
        for f in streams:f.close()
        for path in (frame,inp):path.unlink(missing_ok=True)
        if options.mapdb_prerequisite and (E/'catalogue-stage-entry.json').exists():
            save('catalogue-stage-request',dict(evidence='/workspace/'+str(E.relative_to(ROOT)),restore=True))
            record('catalogue-stage-restore',D+['python3','/workspace/tools/verify_display_backboardd_hid.py','--catalogue-stage-request','/workspace/'+str((E/'catalogue-stage-request.json').relative_to(ROOT))])
        if options.registration_first:save('configuration-final',{str(p.relative_to(C)):dict(sha256=sha(p),hex=p.read_bytes().hex()) for p in C.rglob('*') if p.is_file()})
        census('originals-final');record('final-inventory',D+['ps','-eo','pid,ppid,stat,args'])
        save('controller-exit',dict(elapsed_seconds=time.monotonic()-tick,acceptance=[False]*4))
if __name__=='__main__':main()
