#!/usr/bin/env python3
"""Reexport the native MIG adapter from a checked copy of Darling's kernel dylib."""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from xsim.macho import MachO

LIBRARY="/usr/lib/system/libxsim_kernel.dylib"
TRAPS=("_mach_eventlink_signal","_mach_eventlink_wait_until",
       "_mach_eventlink_signal_wait_until")
WORK_INTERVAL_FUNCTIONS=tuple("_work_interval_instance_"+name for name in
                             ("alloc","clear","free","set_start","set_deadline",
                              "set_finish","start","update","finish"))


def uleb(value):
    output=bytearray()
    while True:
        byte=value&127
        value>>=7
        output.append(byte|(128 if value else 0))
        if not value:
            return bytes(output)


def set_platform(path, platform):
    """Tag our Mach ABI adapter for its host or simulator loader context."""
    image=MachO.open(path)
    platform_commands={0x24,0x25,0x2f,0x30,0x32}
    commands=[image.data[offset:offset+size] for kind,offset,size in image.commands
              if kind not in platform_commands]
    data=bytearray(image.data)
    content=b"".join(commands)+struct.pack("<6I",0x32,24,platform,0x0d0000,0x0d0000,0)
    if len(content)>image.command_size and any(data[32+image.command_size:32+len(content)]):
        raise ValueError("no empty header space for the platform command")
    data[32:32+max(image.command_size,len(content))]=content.ljust(max(image.command_size,len(content)),b"\0")
    struct.pack_into("<II",data,16,len(commands)+1,len(content))
    MachO(bytes(data))
    path.write_bytes(data)


def patch_current_signal(original, destination):
    """Add only the reviewed signal handler to the measured accepted client.

    Keep the accepted provider dependency, redirects, syscall tables and all
    existing bind records. The new handler lives in a separate small library.
    """
    from tools.build_sigexc import CURRENT_KERNEL_SHA
    if original.resolve() == destination.resolve():
        raise ValueError('destination must differ from accepted client')
    if hashlib.sha256(original.read_bytes()).hexdigest() != CURRENT_KERNEL_SHA:
        raise ValueError('current signal patch requires measured accepted bytes')
    image = MachO.open(original)
    start = image.symbols['_sigexc_handler']
    output = bytearray(image.data)
    library = b'/usr/lib/system/libxsim_signal.dylib'
    size = (24 + len(library) + 1 + 7) // 8 * 8
    header_end = 32 + image.command_size
    if any(output[header_end:header_end + size]) or header_end + size > 5008:
        raise ValueError('no safe current-client load-command padding')
    command = struct.pack('<6I', 0xc, size, 24, 0, 0x10000, 0x10000) + library + b'\0'
    output[header_end:header_end + size] = command.ljust(size, b'\0')
    struct.pack_into('<II', output, 16, image.command_count + 1, image.command_size + size)
    info = next(offset for kind, offset, _ in image.commands if kind == 0x80000022)
    bind_offset, bind_size = struct.unpack_from('<II', output, info + 16)
    binds = bytes(output[bind_offset:bind_offset + bind_size]).rstrip(b'\0')
    if not binds or binds[-1] != 0x90:
        raise ValueError('unsupported current-client binding termination')
    ordinal = 1 + sum(kind in (0xc, 0x80000018, 0x8000001f, 0x80000023)
                      for kind, _, _ in image.commands)
    segment = next(segment for segment in image.segments if segment.name == '__XSIM_KERN')
    index = image.segments.index(segment)
    if ordinal > 15 or index > 15:
        raise ValueError('current signal binding needs a small ordinal')
    segment_command = next(offset for kind, offset, _ in image.commands if kind == 0x19
        and output[offset + 8:offset + 24].rstrip(b'\0') == b'__XSIM_KERN')
    section = segment_command + 72
    old_size = struct.unpack_from('<Q', output, section + 40)[0]
    slot = (old_size + 7) // 8 * 8
    if slot + 8 > segment.file_size or any(output[segment.file_offset + slot:segment.file_offset + slot + 8]):
        raise ValueError('no unused current adapter pointer slot')
    struct.pack_into('<Q', output, section + 40, slot + 8)
    binds += bytes([0x10 | ordinal, 0x40]) + b'_xsim_sigexc_handler\0'
    binds += b'\x51\x60\0' + bytes([0x70 | index]) + uleb(slot) + b'\x90\0'
    # dyld validates the order of bind/weak/lazy/export streams. Grow the
    # existing stream in place and relocate every subsequent linkedit offset.
    binds = binds.ljust((len(binds) + 7) // 8 * 8, b'\0')
    bind_end = bind_offset + bind_size
    growth = len(binds) - bind_size
    output[bind_offset:bind_end] = binds
    offset_fields = {2: (8, 16), 0xb: (32, 40, 48, 56, 64, 72),
                     0x80000022: (8, 16, 24, 32, 40),
                     0x1d: (8,), 0x1e: (8,), 0x26: (8,), 0x29: (8,),
                     0x2b: (8,), 0x2e: (8,), 0x80000033: (8,), 0x80000034: (8,)}
    for kind, offset, _ in image.commands:
        for field in offset_fields.get(kind, ()):
            value = struct.unpack_from('<I', output, offset + field)[0]
            if value >= bind_end:
                struct.pack_into('<I', output, offset + field, value + growth)
    struct.pack_into('<I', output, info + 20, len(binds))
    link = next(segment for segment in image.segments if segment.name == '__LINKEDIT')
    link_command = next(offset for kind, offset, _ in image.commands if kind == 0x19
        and output[offset + 8:offset + 24].rstrip(b'\0') == b'__LINKEDIT')
    length = len(output) - link.file_offset
    struct.pack_into('<Q', output, link_command + 32, (length + 4095) // 4096 * 4096)
    struct.pack_into('<Q', output, link_command + 48, length)
    off = image.file_offset(start)
    if output[off:off + 11] != bytes.fromhex('554889e54881ec20030000'):
        raise ValueError('unsupported current signal handler prologue')
    output[off:off + 8] = b'\xff\x25' + struct.pack('<i', segment.address + slot - start - 6) + b'\x90\x90'
    MachO(bytes(output))
    destination.write_bytes(output)
    return dict(accepted_sha256=CURRENT_KERNEL_SHA,
                added_library=library.decode(), added_binding_segment=index,
                added_binding_offset=slot, patched_entry_vm=start,
                patched_entry_hex=output[off:off+11].hex(),
                prior_binding_sha256=hashlib.sha256(image.data[bind_offset:bind_offset+bind_size]).hexdigest())


def patch(original, destination, with_work_interval=False, with_kernel_init=False,
          with_platform_locks=False, with_workqueue=False, with_workloop=False, with_bootargs=False,
          with_activity=False, with_proc_info=False, with_filesystem=False, with_afunix=False, with_signal_redelivery=False,
          with_anonymous_vm=False, with_fileport=False,with_sync_ipc_backend=False,with_sandbox=False,with_csops_status=False,
          with_thread_credentials=False):
    if with_fileport and not with_filesystem:
        raise ValueError("the fileport backend replaces the filesystem makefd binding")
    if with_thread_credentials and not with_proc_info:
        raise ValueError("thread credentials extend the typed credential adapter")
    if original.resolve()==destination.resolve():
        raise ValueError("destination must differ from the original")
    image=MachO.open(original)
    redirects=TRAPS+(WORK_INTERVAL_FUNCTIONS if with_work_interval else ())
    if with_kernel_init: redirects+=("___libkernel_init","_getiopolicy_np")
    if with_platform_locks: redirects+=("_os_unfair_lock_lock","_os_unfair_lock_unlock")
    if with_workqueue: redirects+=("_sys_kevent_qos","_kqueue_impl","_kevent_impl","_kevent64_impl",
                                     "_kqueue_close","_kqueue_closed_fd","_kqueue_dup","___ulock_wait","___ulock_wake")
    if with_workloop: redirects+=("_host_create_mach_voucher_trap",)
    if with_sync_ipc_backend: redirects+=("_sys_setpriority",)
    if with_csops_status: redirects+=("_sys_csops","_sys_csops_audittoken")
    if with_activity: redirects+=("_mach_generate_activity_id",)
    if with_anonymous_vm:
        redirects+=("_mach_vm_map","_mach_vm_deallocate","_mach_vm_purgable_control",
                    "_sys_fork","_sys_mmap","_sys_munmap","_mach_make_memory_entry_64",
                    "_sys_mprotect","_mach_vm_protect")
    if with_signal_redelivery:
        if hashlib.sha256(original.read_bytes()).hexdigest() != "7c4fb3bdf9093cca7e7e6d6533bf8f3595133b30480740fd29d47f199224f5c6":
            raise ValueError("signal redirection requires the exact pinned client")
        redirects+=("_sigexc_handler",)
    credential_symbols=("_sys_getuid","_sys_geteuid","_sys_getgid","_sys_getegid",
                        "_sys_setuid","_sys_seteuid","_sys_setgid","_sys_setegid")
    if with_proc_info: redirects+=credential_symbols
    if struct.unpack_from("<I", image.data, 12)[0]!=6:
        raise ValueError("expected a dynamic library")
    for kind, offset, size in image.commands:
        if kind in (0xc, 0x8000001f):
            name_offset=struct.unpack_from("<I", image.data, offset+8)[0]
            if image.data[offset+name_offset:offset+size].split(b"\0",1)[0]==LIBRARY.encode():
                raise ValueError("input already loads the adapter")
    size=(24+len(LIBRARY)+1+7)//8*8
    end=32+image.command_size
    first_section=min(struct.unpack_from("<I",image.data,offset+72+48)[0]
                      for kind,offset,command_size in image.commands
                      if kind==0x19 and command_size>=152 and
                      struct.unpack_from("<I",image.data,offset+64)[0])
    if end+size+152>first_section or any(image.data[end:end+size+152]):
        raise ValueError("no safe load-command padding")
    if any(segment.name=="__XSIM_KERN" for segment in image.segments):
        raise ValueError("input already redirects event-link traps")
    command=struct.pack("<6I",0x8000001f,size,24,0,0,0x10000)+LIBRARY.encode()+b"\0"
    output=bytearray(image.data)
    output[end:end+size]=command.ljust(size,b"\0")
    info=next(offset for kind,offset,_ in image.commands if kind==0x80000022)
    bind_offset,bind_size=struct.unpack_from("<II",image.data,info+16)
    if bind_offset>len(image.data) or bind_size>len(image.data)-bind_offset:
        raise ValueError("binding data outside file")
    binds=image.data[bind_offset:bind_offset+bind_size].rstrip(b"\0")
    if not binds or binds[-1]!=0x90:
        raise ValueError("unsupported binding stream termination")
    dependencies=sum(kind in (0xc,0x80000018,0x8000001f,0x80000023)
                     for kind,_,_ in image.commands)
    ordinal=dependencies+1
    segment_index=len(image.segments)-1 # place adapter data before __LINKEDIT
    if ordinal>15 or segment_index>15:
        raise ValueError("adapter binding requires a small library and segment ordinal")
    for index,symbol in enumerate(redirects):
        target="_xsim_libkernel_init" if symbol=="___libkernel_init" else symbol
        if symbol=="_sys_kevent_qos": target="_xsim_sys_kevent_qos"
        if symbol=="_sys_setpriority": target="_xsim_sys_setpriority"
        if symbol in ("_sys_csops", "_sys_csops_audittoken"):
            target="_xsim"+symbol
        if symbol=="_getiopolicy_np": target="_xsim_getiopolicy_np"
        if symbol in ("_kqueue_impl","_kevent_impl","_kevent64_impl","_kqueue_close","_kqueue_closed_fd","_kqueue_dup"):
            target="_xsim"+symbol
        if symbol=="_kqueue_closed_fd": target="_xsim_workqueue_closed_fd"
        if symbol in ("___ulock_wait","___ulock_wake"): target="_xsim_ulock"+symbol[8:]
        if symbol=="_host_create_mach_voucher_trap": target="_xsim_host_create_mach_voucher_trap"
        if symbol=="_mach_generate_activity_id": target="_xsim_mach_generate_activity_id"
        if symbol=="_sigexc_handler": target="_xsim_sigexc_handler"
        if symbol in ("_mach_vm_map","_mach_vm_deallocate","_mach_vm_purgable_control",
                      "_sys_fork","_sys_mmap","_sys_munmap","_mach_make_memory_entry_64",
                    "_sys_mprotect","_mach_vm_protect"):
            target="_xsim"+symbol
        if symbol=="_sys_fork" and with_thread_credentials: target="_xsim_credential_sys_fork"
        if symbol in credential_symbols: target="_xsim"+symbol
        if symbol in ("_os_unfair_lock_lock","_os_unfair_lock_unlock"):
            target="_xsim"+symbol
        binds+=bytes([0x10|ordinal,0x40])+target.encode()+b"\0"
        binds+=b"\x51\x60\0"+bytes([0x70|segment_index])+uleb(index*8)+b"\x90"
    syscall_bindings=[]
    requests=[]
    if with_kernel_init:
        requests.append((244,"_xsim_sys_posix_spawn",image.symbols["_sys_posix_spawn"]))
        requests.append((322,"_xsim_sys_iopolicysys",image.symbols["_sys_iopolicysys"]))
    if with_filesystem:
        requests.extend(((220,"_xsim_sys_getattrlist",image.symbols["_sys_getattrlist"]),
                         (476,"_xsim_sys_getattrlistat",image.symbols["_sys_getattrlistat"]),
                         (431,"_xsim_sys_fileport_makefd",image.symbols["_sys_fileport_makefd"])))
    if with_fileport:
        requests.append((430,"_xsim_sys_fileport_makeport",image.symbols["_sys_fileport_makeport"]))
    if with_afunix:
        for number,name in ((27,"recvmsg"),(28,"sendmsg"),(29,"recvfrom"),(30,"accept"),
                            (31,"getpeername"),(32,"getsockname"),(98,"connect"),(104,"bind"),
                            (133,"sendto"),(401,"recvmsg_nocancel"),(402,"sendmsg_nocancel"),
                            (403,"recvfrom_nocancel"),(404,"accept_nocancel"),
                            (409,"connect_nocancel"),(413,"sendto_nocancel")):
            requests.append((number,"_xsim_sys_"+name,image.symbols["_sys_"+name]))
    if with_workloop: requests.extend(((375,"_xsim_sys_kevent_id",0),
                                      (530,"_xsim_sys_kqueue_workloop_ctl",0)))
    if with_sync_ipc_backend: requests.append((96,"_xsim_sys_setpriority",image.symbols["_sys_setpriority"]))
    if with_sandbox: requests.append((381,"_xsim_sys_sandbox_ms",0))
    if with_csops_status:
        requests.extend(((169,"_xsim_sys_csops",image.symbols['_sys_csops']),
                         (170,"_xsim_sys_csops_audittoken",image.symbols['_sys_csops_audittoken'])))
    if with_bootargs: requests.append((274,"_xsim_sysctlbyname_bootargs",image.symbols["_sys_sysctlbyname"]))
    if with_bootargs: requests.append((202,"_xsim_sysctl_bootargs",image.symbols["_sys_sysctl"]))
    if with_proc_info:
        requests.append((336,"_xsim_sys_proc_info",image.symbols["_sys_proc_info"]))
        for number,name in ((23,"setuid"),(24,"getuid"),(25,"geteuid"),(43,"getegid"),(47,"getgid"),
                            (126,"setreuid"),(127,"setregid"),(181,"setgid"),(182,"setegid"),(183,"seteuid")):
            requests.append((number,"_xsim_sys_"+name,image.symbols.get("_sys_"+name,0)))
    if with_thread_credentials:
        # Thread overrides, the group authority and creation inheritance
        # replace Darling's process-wide gettid/settid and groups caches.
        for number,name in ((79,"getgroups"),(80,"setgroups"),(243,"initgroups"),(285,"settid"),
                            (286,"gettid"),(360,"bsdthread_create")):
            requests.append((number,"_xsim_sys_"+name,image.symbols["_sys_"+name]))
    for number,target,expected_pointer in requests:
        # Bind only checked writable slots to our actual backends, retaining
        # original implementation addresses for every forwarding path.
        expected="2e237e1b52b48f626ef50029af1a18aaed9dd72c0d2dbd841e6e996b91748f11"
        if hashlib.sha256(image.data).hexdigest()!=expected:
            raise ValueError("syscall table binding requires the checked official kernel image")
        entry=image.symbols["___bsd_syscall_table"]+number*8
        if struct.unpack_from("<Q",image.data,image.file_offset(entry))[0]!=expected_pointer:
            raise ValueError(f"unexpected original syscall{number} table pointer")
        data_index=next(index for index,segment in enumerate(image.segments)
                        if segment.address<=entry<segment.address+segment.file_size)
        data_segment=image.segments[data_index]
        command_offset=next(offset for kind,offset,_ in image.commands
                            if kind==0x19 and struct.unpack_from("<Q",image.data,offset+24)[0]==data_segment.address)
        if not struct.unpack_from("<I",image.data,command_offset+60)[0]&2:
            raise ValueError("syscall table must be writable at loader binding")
        binds+=bytes([0x10|ordinal,0x40])+target.encode()+b"\0"
        binds+=b"\x51\x60\0"+bytes([0x70|data_index])+uleb(entry-data_segment.address)+b"\x90"
        syscall_bindings.append({"number":number,"address":entry,"target":target,"original":expected_pointer})
    binds+=b"\0"
    binds=binds.ljust((len(binds)+7)//8*8,b"\0")
    bind_end=bind_offset+bind_size
    growth=len(binds)-bind_size
    output[bind_offset:bind_end]=binds
    offset_fields={2:(8,16),0xb:(32,40,48,56,64,72),
                   0x80000022:(8,16,24,32,40),
                   0x1d:(8,),0x1e:(8,),0x26:(8,),0x29:(8,),0x2b:(8,),0x2e:(8,),
                   0x80000033:(8,),0x80000034:(8,)}
    for kind,offset,_ in image.commands:
        for field in offset_fields.get(kind,()):
            value=struct.unpack_from("<I",output,offset+field)[0]
            if value>=bind_end:
                struct.pack_into("<I",output,offset+field,value+growth)
    struct.pack_into("<I",output,info+20,len(binds))
    linkedit=next(segment for segment in image.segments if segment.name=="__LINKEDIT")
    link_command=next(offset for kind,offset,_ in image.commands
                      if kind==0x19 and image.data[offset+8:offset+24].split(b"\0",1)[0]==b"__LINKEDIT")
    new_link_size=len(output)-linkedit.file_offset
    if max(s.address+s.size for s in image.segments)!=linkedit.address+linkedit.size:
        raise ValueError("linkedit must be the final virtual memory segment")
    link_span=(new_link_size+4095)//4096*4096
    struct.pack_into("<Q",output,link_command+32,link_span)
    struct.pack_into("<Q",output,link_command+48,new_link_size)
    address=linkedit.address
    struct.pack_into("<Q",output,link_command+24,address+4096)
    # Reuse the checked page of file padding before __LINKEDIT. Keeping
    # __LINKEDIT last in both file and memory is required by Darling's dyld.
    file_offset=linkedit.file_offset-4096
    if file_offset<max(s.file_offset+s.file_size for s in image.segments
                       if s.name!="__LINKEDIT") or any(image.data[file_offset:linkedit.file_offset]):
        raise ValueError("no empty file page before linkedit")
    for index,symbol in enumerate(redirects):
        function=image.symbols[symbol]
        offset=image.file_offset(function)
        if symbol in ("___ulock_wait","___ulock_wake","_host_create_mach_voucher_trap","_mach_generate_activity_id"):
            number={"___ulock_wait":515,"___ulock_wake":516,"_host_create_mach_voucher_trap":-70,
                    "_mach_generate_activity_id":-43}[symbol]
            dispatcher="__darling_mach_syscall" if number<0 else "__darling_bsd_syscall"
            expected=b"\xb8"+struct.pack("<i",number)+b"\xe8"+struct.pack("<i",image.symbols[dispatcher]-function-10)
            if output[offset:offset+10]!=expected:
                raise ValueError(f"unsupported {symbol} assembly syscall wrapper")
        elif output[offset:offset+4]!=bytes.fromhex("554889e5"):
            raise ValueError(f"unsupported {symbol} prologue; refusing to patch")
        if symbol=="_sigexc_handler" and output[offset:offset+11]!=bytes.fromhex("554889e54881ec20030000"):
            raise ValueError("unsupported signal handler prologue")
        if symbol=="___libkernel_init" and output[offset:offset+8]!=bytes.fromhex("554889e54883ec30"):
            raise ValueError("unsupported kernel initializer trampoline prologue")
        output[offset:offset+8]=b"\xff\x25"+struct.pack("<i",address+index*8-function-6)+b"\x90\x90"
    fork_error_branches=[]
    if with_thread_credentials:
        # These checked Darling-generated wrappers compare raw negative BSD
        # errno against zero with unsigned JAE, which always skips cerror.
        # Fork preparation now has a real EAGAIN path. Preserve the raw
        # sys_fork ABI for spawn, and fix only the public fork/vfork error branches.
        for symbol,delta,move_delta,expected in (("___fork",0x12,0x14,b"\x73\x14"),("_vfork",0x2e,0x3b,b"\x73\x13")):
            branch=image.symbols[symbol]+delta
            offset=image.file_offset(branch)
            if bytes(image.data[offset:offset+2])!=expected:
                raise ValueError(f"unsupported {symbol} error branch; refusing to patch")
            output[offset]=0x7d # signed JGE, raw negative errors reach cerror
            move=image.file_offset(image.symbols[symbol]+move_delta)
            if bytes(image.data[move:move+3])!=b"\x48\x89\xc7":
                raise ValueError(f"unsupported {symbol} cerror argument; refusing to patch")
            # cerror takes a positive errno. NEG EAX; XCHG EAX,EDI fits
            # the checked three-byte MOV RAX,RDI without moving any code.
            output[move:move+3]=b"\xf7\xd8\x97"
            fork_error_branches.append({"symbol":symbol,"address":branch,"from":expected.hex(),
                                        "to":bytes(output[offset:offset+2]).hex(),
                                        "errno_argument_address":image.symbols[symbol]+move_delta,
                                        "errno_argument_from":"4889c7","errno_argument_to":"f7d897"})
    segment=struct.pack("<II16s4Q4I",0x19,152,b"__XSIM_KERN",address,4096,
                        file_offset,4096,3,3,1,0)
    segment+=struct.pack("<16s16s2Q8I",b"__data",b"__XSIM_KERN",address,len(redirects)*8,
                         file_offset,3,0,0,0,0,0,0)
    updated_linkedit=bytes(output[link_command:link_command+72])
    commands=[]
    for _,offset,command_size in image.commands:
        commands.append(segment if offset==link_command else bytes(output[offset:offset+command_size]))
    commands.extend((command.ljust(size,b"\0"),updated_linkedit))
    content=b"".join(commands)
    output[32:32+len(content)]=content
    struct.pack_into("<II",output,16,len(commands),len(content))
    flags=struct.unpack_from("<I",output,24)[0]
    struct.pack_into("<I",output,24,flags&~0x100000) # MH_NO_REEXPORTED_DYLIBS
    MachO(bytes(output))
    destination.parent.mkdir(parents=True,exist_ok=True)
    destination.write_bytes(output)
    destination.chmod(0o755)
    report={"original":str(original.resolve()),
            "original_sha256":hashlib.sha256(original.read_bytes()).hexdigest(),
            "patched_sha256":hashlib.sha256(output).hexdigest(),
            "reexport":LIBRARY,"architecture":"x86_64",
            "redirected_functions":list(redirects)}
    if syscall_bindings: report["syscall_table_bindings"]=syscall_bindings
    if fork_error_branches: report["fork_error_branches"]=fork_error_branches
    destination.with_suffix(".json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original",type=Path)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--with-work-interval",action="store_true")
    args=parser.parse_args()
    patch(args.original,args.destination,args.with_work_interval)
