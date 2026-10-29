"""Read-only GDB helpers for exact Mach extents; no inferior calls."""
GDB_HELPERS = r'''
def mapped_read(address, length):
    if length < 0 or length > 1048576: raise ValueError('extent exceeds 1 MiB bound')
    end=address+length
    cursor=address
    for line in pathlib.Path('/proc/%d/maps'%pid).read_text().splitlines():
        fields=line.split(); lo,hi=(int(x,16) for x in fields[0].split('-'))
        if lo<=cursor<hi and fields[1][0]=='r': cursor=min(end,hi)
        if cursor==end: return memory(address,length)
    raise ValueError('extent crosses unreadable mapping')
def mach_message(address):
    result=dict(address=address,complete=False)
    try:
        header=mapped_read(address,24)
        bits,size,remote,local,voucher,ident=struct.unpack('<6I',header)
        result.update(bits=bits,size=size,remote=remote,local=local,voucher=voucher,id=ident)
        if size<24: raise ValueError('short Mach header extent')
        data=mapped_read(address,size); result['bytes']=data.hex()
        offset=24; descriptors=[]; result['descriptors']=descriptors
        if bits & 0x80000000:
            if size<28: raise ValueError('missing descriptor count')
            count=struct.unpack_from('<I',data,24)[0];offset=28
            if count>(size-28)//12: raise ValueError('descriptor count exceeds message')
            for index in range(count):
                if offset+12>size: raise ValueError('short descriptor')
                kind=data[offset+11]; width=12 if kind==0 else 16
                if offset+width>size: raise ValueError('short descriptor extent')
                d=dict(offset=offset,type=kind,bytes=data[offset:offset+width].hex());descriptors.append(d)
                if kind in (1,2,3):
                    pointer=struct.unpack_from('<Q',data,offset)[0]
                    n=struct.unpack_from('<I',data,offset+12)[0]
                    length=n*4 if kind==2 else n
                    d.update(address=pointer,length=length,bytes_ool=mapped_read(pointer,length).hex() if length else '')
                elif kind!=0: raise ValueError('unsupported descriptor type')
                offset+=width
        result.update(body_offset=offset,body=data[offset:].hex(),complete=True)
    except Exception as error: result['error']=repr(error)
    return result
def xpc_object(address):
    result=dict(address=address,type='unproved')
    if not address: return dict(result,type='null')
    try:
        isa=int.from_bytes(mapped_read(address,8),'little');result['isa']=isa
        # Original x86_64 libxpc class symbols; direct ISA only. No guessed masks.
        image=CONFIG.get('images',{}).get('xpc',CONFIG)
        maps=pathlib.Path('/proc/%d/maps'%pid).read_text()
        row=next(l.split(maxsplit=5) for l in maps.splitlines() if 'r-x' in l and l.endswith(image['image']))
        base=int(row[0].split('-')[0],16)-(image['text_vm']+int(row[2],16)-image['fat_offset'])
        result['type']={base+0x4b4b0:'OS_xpc_dictionary',base+0x4b500:'OS_xpc_error'}.get(isa,'unproved')
        result['known_error']={base+0x46628:'connection_interrupted',base+0x46680:'connection_invalid'}.get(address)
        result['object_head']=mapped_read(address,64).hex()
    except Exception as error: result['error']=repr(error)
    return result
# Consumer joins: thread lifetimes, backing rows and bounded frame chains.
def thread_birth():
    result=dict(ptid=list(gdb.selected_thread().ptid))
    try:
        raw=pathlib.Path('/proc/%d/task/%d/stat'%(pid,result['ptid'][1])).read_text()
        result['start_ticks']=raw[raw.rindex(')')+2:].split()[19]
    except Exception as error: result['error']=repr(error)
    return result
def mapping_row(address):
    for line in pathlib.Path('/proc/%d/maps'%pid).read_text().splitlines():
        fields=line.split(maxsplit=5); lo,hi=(int(x,16) for x in fields[0].split('-'))
        if lo<=address<hi:
            return dict(address=address,line=line,low=lo,high=hi,perms=fields[1],offset=int(fields[2],16),
                        inode=int(fields[4]),path=fields[5] if len(fields)>5 else '')
    return dict(address=address,line=None)
def mapped_word(address):
    # Observer read after the original operation; bounded by a readable row.
    result=dict(address=address,scope='observer read; not an original load')
    try:
        result['mapping']=mapping_row(address); result['bytes']=mapped_read(address,4).hex()
    except Exception as error: result['error']=repr(error)
    return result
def return_chain(frame, limit=128):
    if not 1 <= limit <= 128: raise ValueError("frame limit outside 1..128")
    rows=[]
    try:
        for index in range(limit):
            if not frame: break
            ret=int.from_bytes(mapped_read(frame+8,8),'little'); row=mapping_row(ret)
            rows.append(dict(frame=frame,ret=ret,path=row.get('path'),
                             file_offset=ret-row['low']+row['offset'] if row['line'] else None))
            parent=int.from_bytes(mapped_read(frame,8),'little')
            if parent<=frame or parent-frame>1048576: break
            frame=parent
    except Exception as error: rows.append(dict(frame=frame,error=repr(error)))
    return rows
def first_return_in(frame):
    # Next return into the declared main image; absence is an observer error.
    for row in return_chain(frame):
        if row.get('path') and row['path'].endswith(CONFIG['image']): return row['ret']
    raise ValueError('no declared main-image return in bounded frame chain')
def tsd_errno():
    # Darwin x86_64 errno pointer is TSD slot __TSD_ERRNO=1 at %gs:8.
    result=dict(scope='observer read of TSD errno slot after return')
    try:
        base=int(gdb.parse_and_eval('$gs_base')); result['gs_base']=base
        slot=int.from_bytes(mapped_read(base+8,8),'little'); result['slot']=slot
        if slot: result['value']=struct.unpack('<i',mapped_read(slot,4))[0]
    except Exception as error: result['error']=repr(error)
    return result
'''


def extend(script):
    script=script.replace('def evaluate(expression, registers):',GDB_HELPERS+'\ndef evaluate(expression, registers):')
    script=script.replace('word=word, string=string, opaque=opaque, slide=slide,',
                          'mach_message=mach_message, xpc_object=xpc_object, thread_birth=thread_birth, mapping_row=mapping_row, mapped_word=mapped_word, return_chain=return_chain, first_return_in=first_return_in, tsd_errno=tsd_errno, word=word, string=string, opaque=opaque, slide=slide,')
    # An exit event supplies an actual exit code when GDB has one. Unknown stays unknown.
    script=script.replace('def stopped(event):',"def exchange_exited(event):\n    state['process_exit']=dict(exit_code=getattr(event,'exit_code',None),unix_time=time.time(),monotonic_ns=time.monotonic_ns())\ndef stopped(event):")
    script=script.replace('gdb.events.stop.connect(stopped)', 'gdb.events.exited.connect(exchange_exited)\n    gdb.events.stop.connect(stopped)')
    script=script.replace('if connected: gdb.events.stop.disconnect(stopped)', 'if connected:\n        gdb.events.exited.disconnect(exchange_exited)\n        gdb.events.stop.disconnect(stopped)')
    return script
