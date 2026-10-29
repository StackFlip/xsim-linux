#!/usr/bin/env python3
"""Reversible aux-only paired volume provider measurement. Never enters bootstrap."""
import errno
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import struct
import sys
import threading
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import run_native_lsd_resource_identifier as r
from tools.observe_native_volume_attributes import capture
D=r.DATA
PREVIOUS=D/'native-lsd-volume-attributes-20261028-r1'
OUT=D/'native-lsd-volume-mount-20261028-r2'
BUILD=PREVIOUS/'build-attempt1'
BASE=D/'bootstrap-platform-return-20261028-r1/prepared'
STAGE=PREVIOUS/'prepared'
PREFIX=D/'va1p'
PIN='800519f41d4518ce59237187e47c9b6b52e1530a6235a98aef82e7d9630c5e9a'
PROVIDER_PIN='65425a4d23c7bcc2255bdfab0426b8f5ba32c003f27e59810b4915099df43f18'
DMG='/mnt/DATA/xsim-linux-cache/runtime26-original-readonly.dmg'
SELECTED='/mnt/DATA/xsim-linux-cache/host-runtime-mount'
# The exact path the original expansion opened last round (Linux openat -2).
TARGET=PREFIX/'mnt/DATA/xsim-linux-cache/host-runtime-mount'
RUNTIME_ROOT='root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'
APFS=str(D/'apfs-fuse/build/apfs-fuse')
PRIOR_ROW=str(Path(__file__).resolve().parents[1]/'.cache/evidence/native-lsd-volume-attributes-20261028-r1/artifacts/measured-summary.json')

def verify_candidate_provider(provider, expected):
    """Bind the candidate to the caller's expected snapshot, before lifecycle work."""
    if not expected:raise ValueError('expected candidate snapshot required')
    return r.verify(Path(provider),expected)

def relocate(value):
    if isinstance(value,str):return value.replace(str(BASE),str(STAGE)).replace(str(D/'bprp'),str(PREFIX))
    if isinstance(value,list):return [relocate(v) for v in value]
    if isinstance(value,dict):return {k:relocate(v) for k,v in value.items()}
    return value

def relocate_overlay(source, destination):
    changed=[]
    for original in source.rglob('*'):
        if not original.is_symlink():continue
        target=Path(os.path.normpath(str(original.parent/os.readlink(original))))
        link=destination/original.relative_to(source)
        before=os.readlink(link)
        after=os.path.relpath(target,link.parent)
        link.unlink();link.symlink_to(after)
        changed.append(dict(path=str(link),before=before,after=after))
    return changed


def prepare():
    assert not STAGE.exists() and not PREFIX.exists()
    STAGE.mkdir()
    r.run('clone-prefix',['cp','-a','--reflink=always',str(D/'ri1p'),str(PREFIX)])
    marker=PREFIX/'.init.pid'
    if marker.exists():marker.rename(PREFIX/'.init.pid.retained-copy')
    for name in ['configuration','device']:
        r.run('clone-'+name,['cp','-a','--reflink=always',str(BASE/name),str(STAGE/name)])
    # Reuse only aux's existing adapter overlay, with checked original links.
    r.run('clone-overlay',['cp','-a','--reflink=always',str(D/'native-lsd-resource-identifier-20261028-r1/overlay'),str(STAGE/'overlay')])
    r.save('overlay-relocation',relocate_overlay(D/'native-lsd-resource-identifier-20261028-r1/overlay',STAGE/'overlay'))
    for name,source in [('libxsim_kernel.dylib','libxsim_kernel_sim.dylib'),('libsystem_sim_kernel.dylib','libsystem_sim_kernel.dylib')]:
        target=STAGE/'overlay/usr/lib/system'/name
        target.unlink();shutil.copyfile(BUILD/'provider'/source,target)
    for p in (STAGE/'configuration').rglob('*.plist'):
        p.write_bytes(plistlib.dumps(relocate(plistlib.loads(p.read_bytes())),sort_keys=False))
    manifest=relocate(json.loads((BASE/'configuration/manifest.json').read_bytes()))
    (STAGE/'generated-staging.json').write_text(json.dumps(manifest))
    (STAGE/'provider').symlink_to(BUILD/'provider')


def mount_rows(mountinfo):
    """Parse mountinfo rows into identity fields; never guess an object by label."""
    rows=[]
    for line in mountinfo.splitlines():
        parts=line.split()
        if len(parts)<6 or '-' not in parts:continue
        options=parts[5].lstrip('(').rstrip(')').split(',')
        tail=parts[parts.index('-')+1:]
        if len(tail)<2:continue
        rows.append(dict(mount_point=parts[4],root=parts[3],options=options,
                         filesystem=tail[0],source=tail[1],
                         super_options=tail[2].lstrip('(').rstrip(')').split(',') if len(tail)>2 else []))
    return rows

def selected_row(rows, mount_point=SELECTED):
    matching=[row for row in rows if row['mount_point']==mount_point]
    assert len(matching)==1,'expected exactly one %s row, found %d'%(mount_point,len(matching))
    row=matching[0]
    assert row['filesystem']=='fuse' and row['source']==DMG,'row is not the pinned read-only FUSE object: %r'%row
    assert 'ro' in row['options'],'row is not read-only: %r'%row
    return row

def stat_source():
    st=os.stat(DMG)
    return dict(path=DMG,size=st.st_size,inode=st.st_ino,device=st.st_dev,mode=oct(st.st_mode),
                mtime_ns=st.st_mtime_ns,dmg_sha256=r.DMG_PIN or r.sha(DMG),
                pin_origin='inherited full hash from attempt2 original-pins' if r.DMG_PIN else 'fresh full hash')

def image_digest(path):
    digest=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1<<20),b''):digest.update(block)
    return digest.hexdigest()

def expose_selected_mount():
    """Expose the exact selected read-only FUSE object where the real expansion looks.

    Layer 1 binds the selected mount itself at the expanded path. Only if that
    object's own FUSE connection denies this container's processes (measured,
    never assumed) is layer 2 mounted: the same pinned DMG source, read-only
    with allow_other, at the same expanded path. No other row or path is chosen.
    """
    rows=mount_rows(Path('/proc/self/mountinfo').read_text())
    row=selected_row(rows)
    r.save('selected-source',dict(row=row,source_stat=stat_source()))
    if (r.OUT/'live-staging.json').exists():
        raise RuntimeError('pending exposure recovery; refuse new transaction')
    created=[]
    missing=TARGET
    while not missing.exists():
        created.append(str(missing));missing=missing.parent
    record=dict(target=str(TARGET),selected=SELECTED,created_directories=created)
    r.save('live-staging',record)
    try:
        TARGET.mkdir(parents=True,exist_ok=True)
        r.run('selected-bind',['mount','--bind',SELECTED,str(TARGET)],60)
        r.run('selected-bind-readonly',['mount','-o','remount,bind,ro',str(TARGET)],60)
        bind_row=selected_row(mount_rows(Path('/proc/self/mountinfo').read_text()),str(TARGET))
        assert 'ro' in bind_row['options'],'bind layer not read-only'
        probe=r.run('selected-bind-access',[r.PYTHON,'-B',str(Path(__file__).resolve()),'--access-check',str(TARGET/RUNTIME_ROOT/'usr/libexec/lsd')],10,False)
        record.update(layer='bind',bind_row=bind_row,bind_access_exit=probe)
        r.save('live-staging',record)
        if probe==0:
            r.save('selected-exposure',record);return
        if probe not in (errno.EACCES,errno.EPERM):
            raise RuntimeError('bind access unrelated failure: %s'%probe)
        record.update(bind_access_refused=True,
                      note='bind layer kept the exact FUSE object but its connection denied this container; unwound')
        r.run('selected-bind-unwind',['umount',str(TARGET)],60)
        if any(row['mount_point']==str(TARGET) for row in mount_rows(Path('/proc/self/mountinfo').read_text())):
            raise RuntimeError('bind remains mounted; refuse second connection')
        r.save('live-staging',record)
        # Layer 2: same pinned DMG source, read-only, traversable, same path.
        r.run('selected-exposure-mount',['sh','-c','exec '+APFS+' -o ro,allow_other '+DMG+' '+str(TARGET)+' > '+str(r.OUT/'selected-exposure-fuse.log')+' 2>&1 &'],60,False)
        mounted=False
        for _ in range(300):
            rows=mount_rows(Path('/proc/self/mountinfo').read_text())
            if any(item['mount_point']==str(TARGET) for item in rows):mounted=True;break
            time.sleep(.1)
        assert mounted,'exposure mount did not appear'
        exposed=selected_row(rows,str(TARGET))
        assert 'ro' in exposed['options'] and 'allow_other' in exposed['super_options'],'exposure is not read-only allow_other'
        prior=json.loads((PREVIOUS/'attempt2/original-pins.json').read_text())['images']
        served={name:image_digest(TARGET/RUNTIME_ROOT/name) for name in prior}
        assert all(served[name]==prior[name] for name in prior),'exposure does not serve the pinned originals: %r'%served
        record.update(layer='fuse',exposure_row=exposed,exposure_images_match_prior_pins=True,
                      served_image_sha256=served)
        r.save('live-staging',record);r.save('selected-exposure',record)
    except BaseException as error:
        record['failure']=repr(error)
        r.save('live-staging-failure',record)
        raise

def daemon_pids():
    return [row['pid'] for row in r.processes() if 'apfs-fuse' in row['argv'] and str(TARGET) in row['argv']]

def unwind_layers():
    """Explicitly unwind every transaction layer and directory before restoration."""
    if not (r.OUT/'live-staging.json').exists():return
    record=json.loads((r.OUT/'live-staging.json').read_text())
    target=Path(record['target'])
    result=dict(layer=record.get('layer'),unmounted=False,directory_removed=False,daemons=[])
    result['unmount_exit']=r.run('exposure-unmount',['umount',str(target)],60,False)
    result['unmounted']=not any(row['mount_point']==str(target) for row in mount_rows(Path('/proc/self/mountinfo').read_text()))
    if not result['unmounted']:
        result['lazy_exit']=r.run('exposure-unmount-lazy',['umount','-l',str(target)],60,False)
        result['unmounted']=not any(row['mount_point']==str(target) for row in mount_rows(Path('/proc/self/mountinfo').read_text()))
    r.save('live-unwind',result)
    if not result['unmounted']:
        raise RuntimeError('exposure remains mounted; recovery retained; restoration blocked')
    for pid in daemon_pids():
        result['daemons'].append(dict(pid=pid,signal='SIGTERM'))
        r.run('exposure-daemon-terminate',['kill','-TERM',str(pid)],30,False)
    for directory in record['created_directories']:
        path=Path(directory)
        if path.exists():path.rmdir()
    result['directory_removed']=str(target) in record['created_directories']
    r.save('live-unwind',result)
    (r.OUT/'live-staging.json').unlink()


def access_check(path):
    """Read at most one byte; exit with the actual errno, never dump the image."""
    try:
        with open(path,'rb') as stream:stream.read(1)
    except OSError as error:
        print(json.dumps(dict(errno=error.errno,error=str(error))))
        return error.errno if error.errno and error.errno<124 else 125
    print(json.dumps(dict(errno=0,bytes_read_at_most=1)))
    return 0


def authenticate_selected_table():
    """Authenticate the selected row and the exposure inside the live server namespace."""
    server=next(p for p in r.processes() if p['comm']=='darlingserver')
    rows=mount_rows(Path('/proc',str(server['pid']),'mountinfo').read_text())
    selected=selected_row(rows)
    indices={row['mount_point']:i for i,row in enumerate(rows)}
    assert str(TARGET) in indices,'exposure row absent from the server mount table'
    assert indices[SELECTED] < indices[str(TARGET)],'exposure row precedes the selected row; selection order would change'
    earlier_fuse=[i for i,row in enumerate(rows[:indices[SELECTED]]) if row['filesystem']=='fuse']
    assert not earlier_fuse,'earlier fuse rows %r would displace the selected row'%earlier_fuse
    r.save('server-selected-table',dict(server=server,selected=selected,selected_index=indices[SELECTED],
        exposure_index=indices[str(TARGET)],row_count=len(rows),prior_row_count=46,
        exposure=selected_row(rows,str(TARGET))))


def row_identity(prior_hex, new_hex):
    """Compare complete selected rows on identity fields; index/stat words may move."""
    prior=bytes.fromhex(prior_hex);new=bytes.fromhex(new_hex)
    fields={'fsid':(48,56),'fstypename':(72,88),'mntonname':(88,1112),'mntfromname':(1112,2136)}
    equal={name:prior[a:b]==new[a:b] for name,(a,b) in fields.items()}
    changed=[offset for offset in range(min(len(prior),len(new))) if prior[offset]!=new[offset]]
    return dict(identity_equal=len(prior)==len(new)==2168 and all(equal.values()),fields=equal,changed_byte_offsets=changed,
                length_prior=len(prior),length_new=len(new),
                scope='fsid/fstype/mount/source identity; capacity and free-space words may differ between runs')

def expected_record():
    """The conservative packed record for the exact request: fixed136/full140."""
    record=bytearray(140)
    struct.pack_into('<6I',record,0,140,0x80000000,0x20000,0,0,0)
    struct.pack_into('<iI',record,40,96,1)
    return bytes(record)

def summarize(attempt):
    """Decode the captured original run; a successful syscall alone is insufficient."""
    directory=OUT/attempt
    text=(directory/'volume.stdout').read_text()
    events=[json.loads(line.split('XSIM_REGISTRATION_EVENT ',1)[1]) for line in text.splitlines() if line.startswith('XSIM_REGISTRATION_EVENT ')]
    def last(kind):
        for event in reversed(events):
            if event.get('kind')==kind:return event
    summary=dict(pid=last('user_entry')['thread'][0],events=len(events),outcome='captured')
    table_event=last('preparation_table_return')
    table=bytes.fromhex(table_event['table']['bytes'])
    summary['table_rows']=len(table)//2168
    decision=last('preparation_table_decision')
    matched=bytes.fromhex(decision['matched_entry']['bytes']) if decision.get('matched_entry',{}).get('bytes') else b''
    summary['matched_length']=len(matched)
    if matched:
        summary['selected_row']=dict(index=table.find(matched)//2168,
                                     fsid=list(struct.unpack_from('<ii',matched,48)),
                                     mount=matched[88:1112].split(b'\0')[0].decode(),
                                     source=matched[1112:2136].split(b'\0')[0].decode())
        prior=json.loads(Path(PRIOR_ROW).read_text())['selected_rows'][0]
        summary['selected_row']['identity']=row_identity(prior['bytes'],matched.hex())
    starts=[i for i,event in enumerate(events) if event.get('kind')=='preparation_mount_attributes']
    nested=[]
    for position,start in enumerate(starts):
        end=starts[position+1] if position+1<len(starts) else len(events)
        window=events[start:end]
        response=next((e for e in window if e.get('kind')=='preparation_mount_attributes_return'),None)
        openat=next((e for e in window if e.get('kind')=='lower_linux' and e.get('number')==257),None)
        identity=next((e.get('openat_identity') or e.get('fd_identity') for e in window
                       if e.get('kind')=='lower_linux_return' and (e.get('openat_identity') or e.get('fd_identity'))),None)
        entry=dict(path=window[0]['request']['path'],options=window[0]['request']['options'],
                   capacity=window[0]['request']['capacity'],
                   linux_openat=None,joined_fd_identity=identity,packed_exact=None,packed=None)
        if openat:entry['linux_openat']=dict(path=openat.get('path'),descriptor=openat.get('descriptor'))
        if response:
            buffer_after=bytes.fromhex(response['response']['buffer_after'].get('bytes','') or '')
            entry['raw']=response['response']['raw_result_signed64']
            if len(buffer_after)>=140:
                entry['packed_exact']=buffer_after[:140]==expected_record()
                entry['packed']=dict(words=struct.unpack_from('<6I',buffer_after,0),
                                     name_reference=struct.unpack_from('<iI',buffer_after,40),
                                     capabilities_all_zero=not any(buffer_after[48:80]),
                                     unknown_capabilities='individual capability validity bits are the zeros at 48..80')
        nested.append(entry)
    summary['nested']=nested
    summary['nested_count']=len(nested)
    summary['preparation_results']=[event['result_bool'] for event in events if event.get('kind')=='preparation_prepare_return']
    getter=last('volume_getter')
    mount_return=last('preparation_mount_return')
    if getter:
        summary['FSID_getter']=dict(site='0x26a4f statfs+0x30',statfs_fsid=getter.get('statfs_fsid'),
            selected_mount=getter.get('selected_mount'),
            return_value=mount_return['mount_id_result'] if mount_return else None,
            query_owner='observer memory reads only; no inferior call')
    stored=last('preparation_mount_written')
    if stored:summary['FSID_store']=dict(site='0x1cf50 attributes+0x70',field_after=stored.get('field_after'))
    producer=last('volume_producer')
    if producer:
        returned=last('volume_producer_return')
        summary['VolumeID']=dict(device_word=producer.get('device_word'),
            result_bool=returned.get('result_bool') if returned else None,
            value=returned.get('value') if returned else None)
    error=last('missing_value_error_return')
    if error:summary['error_object']=error.get('error')
    summary['returned']=last('returned')
    (directory/'measured-summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    return summary


def boundary_capture(controller, stop):
    """Passive current-call evidence while retaining qualified volume continuation."""
    from tools.observe_native_launchctl_request import observe
    ready=threading.Event()
    errors=[]
    def passive():
        try:observe(controller.OUT/'passive',controller.PREFIX/'private/var/log/dserver.log',stop,ready)
        except BaseException as error:errors.append(repr(error));ready.set()
    worker=threading.Thread(target=passive)
    startup=None
    trampoline=None
    reply=None
    try:
        worker.start()
        if '--parent-readiness' in sys.argv and '--parent-startup' in sys.argv:raise ValueError('competing parent observers')
        if '--parent-readiness' in sys.argv or '--parent-startup' in sys.argv:
            from tools.observe_native_launchctl_request import trace_current_parent
            if '--parent-readiness' in sys.argv:
                from tools.observe_native_parent_readiness import observe as trace_current_parent
            startup_ready=threading.Event()
            def startup_trace():
                try:trace_current_parent(controller,stop,startup_ready)
                except BaseException as error:errors.append(repr(error));startup_ready.set()
            startup=threading.Thread(target=startup_trace);startup.start()
            if not startup_ready.wait(10):raise RuntimeError('startup trace readiness deadline')
        if '--trampoline-request' in sys.argv:
            from tools.observe_native_trampoline import capture as trace
            trace_ready=threading.Event()
            trampoline=threading.Thread(target=trace,args=(controller,stop,trace_ready))
            trampoline.start()
            if not trace_ready.wait(10):raise RuntimeError('trampoline readiness deadline')
            deadline=time.monotonic()+6
            while not all((controller.OUT/('trampoline/'+name)).exists() for name in ['armed','server-armed']) and time.monotonic()<deadline:time.sleep(.05)
            if not all((controller.OUT/('trampoline/'+name)).exists() for name in ['armed','server-armed']):
                raise RuntimeError('trampoline not armed before helper')
        if '--trampoline-request' not in sys.argv and not getattr(controller,'USER_CONTAINER',False):
            from tools.observe_native_launchctl_reply import capture as reply_trace
            reply_ready=threading.Event()
            reply=threading.Thread(target=reply_trace,args=(controller,stop,reply_ready))
            reply.start()
            if not reply_ready.wait(15):raise RuntimeError('parent reply observer readiness deadline')
            if not list((controller.OUT/'reply').glob('parent-*/armed')):raise RuntimeError('parent reply observer refused before helper')
        if not ready.wait(10):raise RuntimeError('passive readiness deadline')
        if errors:raise RuntimeError(errors)
        controller.save('passive-ready',dict(unix=time.time()))
        # Same qualified volume renderer; stop immediately when the helper ends.
        try:
            if getattr(controller,'USER_CONTAINER',False):
                from tools.observe_native_user_container import capture_prepared
                capture_prepared(controller,stop)
            else:capture(controller,stop)
        except RuntimeError:
            if not stop.is_set():raise
    finally:
        stop.set();worker.join(10)
        if startup:startup.join(5)
        if trampoline:trampoline.join(25)
        if reply:reply.join(25)
        controller.save('passive-completion',dict(alive=worker.is_alive(),errors=errors))
        if worker.is_alive() or (trampoline and trampoline.is_alive()) or (reply and reply.is_alive()) or (startup and startup.is_alive()) or errors:raise RuntimeError('observer completion failed: '+repr(errors))


def restoration_state():
    """Independent read-only comparison inputs for this owner's transactions."""
    def entry(path):
        st=path.lstat()
        row=dict(mode=st.st_mode,uid=st.st_uid,gid=st.st_gid,inode=st.st_ino,mtime_ns=st.st_mtime_ns)
        if path.is_symlink():row['link']=os.readlink(path)
        elif path.is_file():row['sha256']=r.sha(path)
        return row
    device=STAGE/'device'
    paths={**r.PATHS,**{'overlay-'+name:r.OLD/'overlay/usr/lib/system'/name for name in ('libxsim_kernel.dylib','libsystem_sim_kernel.dylib')}}
    return dict(providers={name:entry(Path(path)) for name,path in paths.items()},
        device={str(p.relative_to(device)):entry(p) for p in [device,*sorted(device.rglob('*'))]},
        exposure=[row for row in mount_rows(Path('/proc/self/mountinfo').read_text()) if row['mount_point']==str(TARGET)])


def disk_guarded_run(run):
    """Recheck the DATA floor immediately before each original launch."""
    def guarded(name, command, timeout=120, check=True):
        if name in ('candidate-start', 'load-original', 'genuine-start'):
            code=run('disk-floor-before-'+name,
                     [r.PYTHON, str(r.ROOT/'tools/disk_floor.py')], 30, False)
            if code:raise RuntimeError('disk floor refused '+name)
        return run(name, command, timeout, check)
    return guarded


def main():
    if '--access-check' in sys.argv:
        return access_check(sys.argv[sys.argv.index('--access-check')+1])
    global OUT
    boundary='--start-boundary' in sys.argv
    if boundary:OUT=D/('native-trampoline-port-join-20261028-r1' if '--trampoline-request' in sys.argv else 'native-lsd-start-boundary-20261028-r1')
    if '--output' in sys.argv:
        OUT=Path(sys.argv[sys.argv.index('--output')+1]).resolve()
    verify_candidate_provider(BUILD/'provider',PROVIDER_PIN)
    forwarded=[flag for flag in ['--attempt5','--attempt4','--attempt3','--attempt2'] if flag in sys.argv]
    attempt=forwarded[0][2:] if forwarded else 'attempt1'
    if boundary:forwarded.append('--start-boundary')
    if '--user-container' in sys.argv:forwarded.append('--user-container')
    if '--parent-startup' in sys.argv:forwarded.append('--parent-startup')
    if '--parent-readiness' in sys.argv:
        if '--user-container' not in sys.argv or '--parent-startup' in sys.argv or '--trampoline-request' in sys.argv:raise ValueError('parent readiness requires sole parent debugger and user-container path')
        forwarded.append('--parent-readiness')
    forwarded.extend(['--output',str(OUT)])
    if '--trampoline-request' in sys.argv:forwarded.append('--trampoline-request')
    r.OUT=OUT/attempt
    if '--inner' not in sys.argv and '--summarize' not in sys.argv and r.OUT.exists():raise ValueError('fresh attempt output required')
    r.OUT.mkdir(parents=True,exist_ok=True)
    r.PREFIX=PREFIX;r.PREPARED=STAGE;r.FROZEN=BUILD;r.PIN=PIN;r.PREPARED_PROVIDER_PIN=PROVIDER_PIN
    if '--summarize' in sys.argv:
        r.save('summarize-receipt',summarize(attempt));return 0
    if attempt:
        prior=json.loads((PREVIOUS/'attempt2/original-pins.json').read_text())
        r.DMG_PIN=prior['dmg_sha256']
        r.save('inherited-dmg-pin',dict(source=str(PREVIOUS/'attempt2/original-pins.json'),source_sha256=r.sha(PREVIOUS/'attempt2/original-pins.json'),dmg_sha256=r.DMG_PIN))
    r.USER_CONTAINER='--user-container' in sys.argv
    r.BOUNDARY=boundary
    r.BOUNDARY_GRACE=180 if boundary else 60
    r.CAPTURE=boundary_capture if boundary else capture
    def after_start():
        authenticate_selected_table()
        if r.USER_CONTAINER:
            from tools.observe_native_user_container import prepare_capture,start_capture
            prepare_capture(r)
            start_capture(r)
    r.AFTER_START=after_start
    r.AFTER_MOUNT=expose_selected_mount;r.BEFORE_RESTORE=unwind_layers
    if '--repair-overlay' in sys.argv:
        r.save('overlay-relocation-correction',relocate_overlay(D/'native-lsd-resource-identifier-20261028-r1/overlay',STAGE/'overlay'));return 0
    if '--inner' in sys.argv:
        if not STAGE.exists():prepare()
        before=restoration_state();r.save('independent-baseline',before)
        original_run=r.run
        r.run=disk_guarded_run(original_run)
        try:return r.inner()
        finally:
            r.run=original_run
            if r.USER_CONTAINER:
                from tools.observe_native_user_container import finish_capture
                finish_capture(r)
            after=restoration_state()
            r.save('independent-restoration',dict(before=before,after=after,equal=before==after))
            if before!=after:raise RuntimeError('independent restoration mismatch')
    r.run('container-start',['docker','start','xsim-native-aux'])
    try:
        return r.run('measurement',['docker','exec','--user','root','xsim-native-aux',r.PYTHON,'-B',str(Path(__file__).resolve()),'--inner',*forwarded],800,False)
    finally:
        r.run('container-stop',['docker','stop','xsim-native-aux'],120,False)
        r.run('container-final',['docker','inspect','-f','{{.State.Status}}','xsim-native-aux'])
if __name__=='__main__':sys.exit(main())
