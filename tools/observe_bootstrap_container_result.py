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




def user_resource_config(original):
    """Phased user caller return, decoded path and native resource boundaries."""
    from copy import deepcopy
    config=deepcopy(original)
    config.pop('helper_directory',None)
    old=config['stages']
    config['initial']=['user_entry','user_path','call']
    stages={}
    stages['user_entry']=dict(vm=0xc15ac,remember=True,select_thread=True,
        capture=dict(object='opaque(rdi)',caller='word(rsp)',entry_rsp='rsp'),
        next_address='word(rsp)',add=['user_outer_return'])
    stages['user_path']=dict(vm=0xc1687,capture=dict(path='string(rax)',path_address='rax'))
    stages['user_outer_return']=dict(vm=0,selected_only=True,
        capture=dict(value='opaque(rax)',entry="saved['user_entry']"),remove=['user_path'])
    stages['call']=deepcopy(old['call'])
    stages['call']['static_add']=['resource_entry','returned']
    stages['call']['remove']=['user_entry','user_path']
    stages['resource_entry']=deepcopy(old['resource_entry'])
    stages['resource_entry'].update(remove=['returned'],static_add=['url_entry'])
    stages['resource_return']=deepcopy(old['resource_return'])
    stages['resource_return'].pop('next_stage',None)
    stages['resource_return'].update(remove=['url_entry','url_return'],static_add=['returned','resource_entry'])
    stages['url_entry']=dict(vm=0xf857,selected_only=True,remember=True,
        capture=dict(url='opaque(rdi)',key='opaque(rsi)',key_text='opaque(word(rsi+16),128)',
                     value_out='rdx',error_out='rcx',frame='rbp'),static_add=['url_return'])
    stages['url_return']=dict(vm=0xf863,selected_only=True,
        capture=dict(result_bool='rax & 0xff',entry="saved['url_entry']",
          value="opaque(word(saved['url_entry']['value_out'])) if saved['url_entry']['value_out'] else opaque(0)",
          error="opaque(word(saved['url_entry']['error_out'])) if saved['url_entry']['error_out'] else opaque(0)",
          local_value='opaque(word(rbp-0x58))',local_error='opaque(word(rbp-0x60))'))
    stages['returned']=deepcopy(old['returned'])
    stages['returned'].update(remove=['resource_entry','resource_return','url_entry','url_return'],add=[],finish=True)
    config['stages']=stages
    return config


def controlled_debugger(command, stop_path, timeout_seconds, stdout, stderr):
    """Signal only our own debugger child, then require completed detach output."""
    import subprocess
    import signal
    from pathlib import Path
    started=time.time()
    with Path(stdout).open('x') as out, Path(stderr).open('x') as err:
        child=subprocess.Popen(command,stdout=out,stderr=err)
        deadline=time.monotonic()+timeout_seconds
        reason='completed'
        while child.poll() is None:
            if Path(stop_path).exists() or time.monotonic()>=deadline:
                reason='owner-cleanup' if Path(stop_path).exists() else 'deadline'
                child.send_signal(signal.SIGINT)
                try:child.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    child.kill();child.wait();reason+='-forced-kill'
                break
            time.sleep(.1)
    return dict(command=command,exit_code=child.returncode,started_unix=started,
                elapsed_seconds=time.time()-started,end_reason=reason,finished_unix=time.time())


def volume_producer_config(original):
    """CSI's volume-ID constructor, derived from its pinned property table."""
    config=user_resource_config(original)
    config['images']['csi']=dict(image='/System/Library/PrivateFrameworks/CoreServicesInternal.framework/CoreServicesInternal',
        sha256='291d08eefd4157b20fc158d860876a90fd31c0e3a1f365be9cdb81e18fe3c9c2',text_vm=0,fat_offset=16384)
    s=config['stages']
    s['url_entry']['next_stage']="'volume_producer' if string(word(rsi+16))=='_NSURLVolumeIDKey' else None"
    s['volume_producer']=dict(vm=0x1980b,image='csi',selected_only=True,remember=True,
        capture=dict(url='opaque(rdi,256)',attributes='opaque(rsi,256)',output='rdx',
                     device_word='word(rsi+0x70) & 0xffffffff',caller='word(rsp)'),
        next_address='word(rsp)',add=['volume_producer_return'])
    s['volume_producer_return']=dict(vm=0,selected_only=True,
        capture=dict(result_bool='rax & 0xff',value="opaque(word(saved['volume_producer']['output']))",
                     entry="saved['volume_producer']"))
    s['url_return']['next_stage']="'missing_value_error' if string(word(saved['url_entry']['registers']['rsi']+16))=='_NSURLVolumeIDKey' else None"
    s['missing_value_error']=dict(vm=0xf933,selected_only=True,remember=True,
        capture=dict(domain='opaque(rdi)',domain_text='opaque(word(rdi+16))',code='rsi',
            user_info='opaque(rdx)',function='string(rcx)',source='string(r8)',line='r9',
            local_value='opaque(word(rbp-0x58))',local_error='opaque(word(rbp-0x60))'),
        static_add=['missing_value_error_return'])
    s['missing_value_error_return']=dict(vm=0xf938,selected_only=True,
        capture=dict(error='opaque(rax)',construction="saved['missing_value_error']"))
    s['resource_return']['remove']+=['volume_producer','volume_producer_return','missing_value_error','missing_value_error_return']
    return config


def volume_preparation_config(original):
    """Observe real conversion, producer and executed field store before caching."""
    config=volume_producer_config(original)
    config['max_events']=384
    s=config['stages']
    s['url_entry'].pop('next_stage')
    s['url_entry']['static_add']=['preparation_init','preparation_path','volume_producer']
    s['volume_producer_return']['static_add']=['url_return']
    def stage(vm, capture, following=None, remember=False):
        spec=dict(vm=vm,image='csi',selected_only=True,capture=capture,remember=remember)
        if following:spec['static_add']=[following]
        return spec
    s['preparation_init']=stage(0x6bff,dict(attributes='opaque(rdi,272)',size='rdx',fill='rsi',caller='word(rsp)'),remember=True)
    s['preparation_init'].update(selected_only=False,next_address='word(rsp)',add=['preparation_init_return'])
    s['preparation_init_return']=dict(vm=0,selected_only=False,capture=dict(
        attributes="opaque(saved['preparation_init']['attributes']['address'],272)",entry="saved['preparation_init']"),static_add=['preparation_init'])
    s['preparation_path']=stage(0x19f51,dict(url='opaque(rdi,256)',buffer='rdx',capacity='rcx',resolve='rsi'),
                                'preparation_path_return',True)
    s['preparation_path']['remove']=['preparation_init','preparation_init_return']
    s['preparation_path_return']=stage(0x19f56,dict(result_bool='rax & 0xff',
        entry="saved['preparation_path']",path="string(saved['preparation_path']['buffer']) if rax & 0xff else None"),
        'preparation_attributes')
    s['preparation_attributes']=stage(0x19fe6,dict(request="attr_request('getattrlist',r)"),
                                     'preparation_attributes_return',True)
    s['preparation_attributes_return']=stage(0x19feb,dict(response="attr_result(saved['preparation_attributes']['request'],rax)"),
                                            'preparation_parse')
    s['preparation_parse']=stage(0x1c485,dict(path='string(rsi)',masks='attrlist(rdx)',
        raw='opaque(rcx,512)',attributes='opaque(r9,256)',mount='opaque(r8,256)',caller='word(rsp)'),
        'preparation_branch',True)
    s['preparation_branch']=stage(0x1ce63,dict(attributes='opaque(rbx,256)',flags='rax & 0xffffffff',
        bit14='(rax >> 14) & 1',parse="saved['preparation_parse']"),remember=True)
    s['preparation_branch']['next_stage']="'preparation_zero' if rax & 0x4000 else 'preparation_prepare'"
    s['preparation_zero']=stage(0x1cec0,dict(attributes='opaque(rbx,256)',field_before='word(rbx+0x70) & 0xffffffff'),
                               'preparation_zero_written')
    s['preparation_zero_written']=stage(0x1cec7,dict(attributes='opaque(rbx,256)',field_after='word(rbx+0x70) & 0xffffffff'),
                                       'preparation_parse')
    s['preparation_prepare']=stage(0x1cf1b,dict(slot='rdi',slot_before='word(rdi)',
        fsid='rdx & 0xffffffff',override='rsi & 0xffffffff',storage='opaque(rcx,3024)',
        flags='r8',url='r9',error_out='word(rsp)',attributes='opaque(rbx,256)',
        parse="saved['preparation_parse']"),remember=True)
    s['preparation_prepare']['static_add']=['preparation_prepare_return','preparation_table']
    s['preparation_table']=stage(0x26356,dict(slot='rdi',flags='rsi',fsid='r15 & 0xffffffff'),
        'preparation_table_return',True)
    s['preparation_table_return']=stage(0x2635b,dict(count='rax & 0xffffffff',
        table="opaque(word(saved['preparation_table']['slot']), (rax & 0xffffffff)*2168) if 0 < rax < 1024 else opaque(0)",
        entry="saved['preparation_table']"),'preparation_table_decision')
    s['preparation_table_decision']=stage(0x263b1,dict(internal_error='r12 & 0xffffffff',
        matched_entry='opaque(rsi,2168) if (r12 & 0xffffffff)==0 else opaque(0)'),
        'preparation_mount_attributes')
    s['preparation_mount_attributes']=stage(0x26406,dict(request="attr_request('getattrlist',r)"),'preparation_mount_attributes_return',True)
    s['preparation_mount_attributes_return']=stage(0x2640b,dict(response="attr_result(saved['preparation_mount_attributes']['request'],rax)"),'preparation_failure')
    s['preparation_failure']=stage(0x26424,dict(internal_error='r12 & 0xffffffff',storage='opaque(word(rbp-0x6c8),3024)'))
    s['preparation_prepare_return']=stage(0x1cf20,dict(result_bool='rax & 0xff',
        slot_value="word(saved['preparation_prepare']['slot'])",
        storage_after="opaque(saved['preparation_prepare']['storage']['address'],3024)",
        mount="opaque(word(saved['preparation_prepare']['slot']),3024)",
        attributes='opaque(rbx,256)',entry="saved['preparation_prepare']"),remember=True)
    s['preparation_prepare_return']['remove']=['preparation_table','preparation_table_return','preparation_table_decision','preparation_mount_attributes','preparation_mount_attributes_return','preparation_failure']
    s['preparation_prepare_return']['next_stage']="'preparation_mount' if rax & 0xff else None"
    s['preparation_mount']=stage(0x1cf4b,dict(mount='opaque(rdi,512)',slot='rbp-0x88',
        slot_value='word(rbp-0x88)',attributes='opaque(rbx,256)'), 'preparation_mount_return',True)
    s['preparation_mount_return']=stage(0x1cf50,dict(mount_id_result='rax & 0xffffffff',
        entry="saved['preparation_mount']",attributes='opaque(rbx,256)'), 'preparation_mount_written')
    s['preparation_mount_written']=stage(0x1cf53,dict(attributes='opaque(rbx,256)',field_after='word(rbx+0x70) & 0xffffffff'),
                                        'preparation_parse')
    prep=[name for name in s if name.startswith('preparation_')]
    s['missing_value_error_return']['remember']=True
    s['resource_entry']['remove']+=['error_conversion','error_conversion_return']
    s['resource_return']['next_stage']="'error_conversion' if 'missing_value_error_return' in saved else None"
    s['error_conversion']=dict(vm=0xfde5d,selected_only=True,remember=True,
        capture=dict(error='opaque(rdi,256)',
            constructed_error="saved['missing_value_error_return']['error']",
            same_constructed_error="rdi==saved['missing_value_error_return']['error']['address']"),
        next_address='word(rsp)',add=['error_conversion_return'])
    s['error_conversion_return']=dict(vm=0,selected_only=True,
        capture=dict(status='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff',
                     entry="saved['error_conversion']"),static_add=['error_conversion'])
    s['returned']['remove']+=['error_conversion','error_conversion_return']
    s['url_return']['remove']=prep
    s['resource_return']['remove']+=prep
    return config


def mount_attributes_config(original, prepared):
    """Derive lower sites from the exact frozen provider instructions and symbols."""
    from pathlib import Path
    from xsim.macho import MachO
    config=volume_preparation_config(original)
    root=Path(prepared);provider=root/'provider'
    kernel=MachO.open(provider/'libsystem_kernel.dylib')
    adapter_path=root/'overlay/usr/lib/system/libxsim_kernel.dylib'
    adapter=MachO.open(adapter_path)
    def code(image,vm,n):
        off=image.file_offset(vm);return image.data[off:off+n]
    wrapper=kernel.symbols['_getattrlist'];cerror=kernel.symbols['_cerror_nocancel']
    expected=bytes.fromhex('b8dc000000e8')
    if not code(kernel,wrapper,6)==expected:raise ValueError('getattrlist wrapper changed')
    if code(kernel,wrapper+10,8)!=bytes.fromhex('483d01f0ffff720b'):raise ValueError('raw return changed')
    err=code(kernel,cerror,94)
    if err[:8]!=bytes.fromhex('897c24e48b4424e4') or err[8:10]!=bytes.fromhex('8905'):
        raise ValueError('errno global store changed')
    if err[48:54]!=bytes.fromhex('0f840b000000') or err[63:65]!=bytes.fromhex('8908'):
        raise ValueError('errno TLS branch/store changed')
    global_errno=cerror+14+struct.unpack_from('<i',err,10)[0]
    config['images']['provider'].update(sha256=hashlib.sha256((provider/'libsystem_kernel.dylib').read_bytes()).hexdigest())
    config['images']['adapter'].update(image=str(adapter_path),sha256=hashlib.sha256(adapter_path.read_bytes()).hexdigest())
    s=config['stages']
    def stage(vm,image,capture,following=None,remember=False):
        result=dict(vm=vm,image=image,selected_only=True,capture=capture,remember=remember)
        if following:result['static_add']=[following]
        return result
    s['preparation_mount_attributes']['static_add']=['preparation_mount_attributes_return','lower_adapter']
    s['preparation_mount_attributes']['remove']=['volume_producer','resource_return']
    s['preparation_prepare_return']['static_add']=['volume_producer']
    s['preparation_prepare_return'].update(next_address="saved['resource_entry']['caller']",add=['resource_return'])
    s['lower_adapter']=stage(adapter.symbols['_xsim_sys_getattrlistat'],'adapter',dict(request="attr_request('getattrlistat',r)"),remember=True)
    s['lower_adapter']['static_add']=['lower_raw','lower_linux']
    s['lower_raw']=stage(wrapper+10,'provider',dict(response="attr_result(saved['lower_adapter']['request'],rax)"),'lower_cerror',True)
    s['lower_raw']['remove']=['lower_linux','lower_linux_return']
    s['lower_linux']=stage(kernel.symbols['___linux_syscall'],'provider',dict(number='rdi',args='[rsi,rdx,rcx,r8,r9,word(rsp+8)]',
        path="string(rdx) if rdi==257 else None",descriptor='rsi'),remember=True)
    s['lower_linux'].update(next_address='word(rsp)',add=['lower_linux_return'])
    s['lower_linux_return']=dict(vm=0,selected_only=True,capture=dict(result='rax',entry="saved['lower_linux']"),static_add=['lower_linux'])
    s['lower_cerror']=stage(cerror,'provider',dict(errno_argument='rdi'),'lower_errno_global',True)
    s['lower_errno_global']=stage(cerror+14,'provider',dict(global_storage='opaque(rip+%d,4)'%(global_errno-(cerror+14))),'lower_errno_tls')
    s['lower_errno_tls']=stage(cerror+48,'provider',dict(pointer='word(rsp-0x28)',before='opaque(word(rsp-0x28),4)'),'lower_errno_done',True)
    s['lower_errno_done']=stage(cerror+65,'provider',dict(tls_storage="opaque(saved['lower_errno_tls']['pointer'],4)"),remember=True)
    s['preparation_mount_attributes_return']['capture']['errno_storage']="saved['lower_errno_done'] if 'lower_errno_done' in saved else None"
    # Keep the actual consumer return armed while the lower call runs. All
    # lower stages replace themselves, leaving at most four hardware sites.
    extra=[name for name in s if name.startswith('lower_')]
    for name in ('resource_return','url_return','preparation_prepare_return'):
        s[name].setdefault('remove',[]).extend(extra)
    config['max_events']=1024
    config['derived_lower_sites']=dict(wrapper=wrapper,cerror=cerror,global_errno=global_errno,
        adapter=adapter.symbols['_xsim_sys_getattrlistat'],kernel_sha256=config['images']['provider']['sha256'],
        adapter_sha256=config['images']['adapter']['sha256'],wrapper_bytes=code(kernel,wrapper,30).hex(),cerror_bytes=err.hex())
    return config


def validate_detach(text, record, status):
    results=[json.loads(line.split('XSIM_REGISTRATION_RESULT ',1)[1]) for line in text.splitlines()
             if line.startswith('XSIM_REGISTRATION_RESULT ')]
    if len(results)!=1:raise ValueError('missing unique actual observer result')
    result=results[0]
    tracer=next(int(line.split()[1]) for line in status.splitlines() if line.startswith('TracerPid:'))
    if record['exit_code'] or result.get('error') or not result.get('detach') or tracer:
        raise ValueError('observer did not cleanly detach')
    if result['outcome']!='following-operation':raise ValueError('observer did not finish registration')
    return dict(validated=True,outcome=result['outcome'],detach=result['detach'],tracer_pid=tracer)


def capture_user_resource(output, volume=False, preparation=False, mount_attributes=False):
    from pathlib import Path
    from tools import run_bootstrap_lsd_user_container as c
    from tools.observe_lsd_registration import render
    c.OUT=Path(output)
    c.save(c.OUT/'observer-required.json',dict(unix_time=time.time()))
    try:
        deadline=time.monotonic()+600
        while time.monotonic()<deadline:
            if (c.OUT/'observer-stop-request.json').exists():raise RuntimeError('cleanup before attach')
            receipts=list(c.OUT.glob('identity-*-lsd.json'))
            if receipts:
                identity=json.loads(receipts[0].read_text());p=identity['process']
                maps=Path('/proc',str(p['pid']),'maps').read_text()
                if '/CoreServices.framework/CoreServices' in maps:break
            time.sleep(.2)
        else:raise RuntimeError('current CoreServices unavailable')
        c.authenticate_original(p,maps,'/RuntimeRoot/usr/libexec/lsd',identity['image_sha256'])
        original=json.loads((c.OLD/'capture/registration-config.json').read_text())
        config=volume_preparation_config(original) if preparation else volume_producer_config(original) if volume else user_resource_config(original)
        if mount_attributes:config=mount_attributes_config(original,c.LARGE/'bootstrap-platform-return-20261028-r1/prepared')
        config.update(pid=p['pid'],start_ticks=p['start'])
        c.save(c.OUT/'user-resource-config.json',config)
        script=c.OUT/'user-resource.gdb';script.write_text(render(config,c.ROOT))
        debugger=c.LARGE/'bootstrap-sqlite-lock-20261024-r36/observer-development/host-gdb/gdb'
        assert c.sha(debugger)=='fe31575e5f07065869db9d9b1e1b49892370a18dd8771d019443aa2fd59d2074'
        record=controlled_debugger([str(debugger),'-q','-nx','-batch','-p',str(p['pid']),'-x',str(script)],
            c.OUT/'observer-stop-request.json',480,c.OUT/'user-resource.stdout',c.OUT/'user-resource.stderr')
        for name in ('stdout','stderr'):record[name+'_sha256']=c.sha(c.OUT/('user-resource.'+name))
        c.save(c.OUT/'user-resource-observer.json',record)
        c.save(c.OUT/'observer-detach-validation.json',validate_detach(
            (c.OUT/'user-resource.stdout').read_text(),record,Path('/proc',str(p['pid']),'status').read_text()))
    finally:c.save(c.OUT/'observer-finished.json',dict(unix_time=time.time()))


if __name__=='__main__':
    import argparse
    import sys
    from pathlib import Path
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    parser=argparse.ArgumentParser()
    parser.add_argument('--capture',type=Path,required=True)
    parser.add_argument('--attempt',default='outer')
    parser.add_argument('--user-resource',action='store_true')
    parser.add_argument('--volume-producer',action='store_true')
    parser.add_argument('--volume-preparation',action='store_true')
    parser.add_argument('--mount-attributes',action='store_true')
    args=parser.parse_args()
    if args.user_resource or args.volume_producer or args.volume_preparation or args.mount_attributes:capture_user_resource(args.capture,args.volume_producer,args.volume_preparation or args.mount_attributes,args.mount_attributes)
    else:capture(args.capture,args.attempt)
