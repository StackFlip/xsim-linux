#!/usr/bin/env python3
"""One selected startup request's copyin result; no discovery or lifecycle.

The v89 image, source archive and DWARF are authenticated before rendering.
Entry 18cce0 -> result 18ce4a (EAX, before epilogue); the only accepted caller
returns to 1aae0a, with original user address at caller RBP-18. See the prep
report for bounded assembly and source citations. All addresses are image VMs.

Controller contract: arm against an explicit server lifetime, then atomically
publish one selection from the stopped original at libdispatch 20d84. Wait for
selection acknowledgement before releasing that original. No old port names,
proximity joins, receiver-union guesses, inferior calls or inferior writes.
"""

import hashlib
import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import tarfile
import tempfile
import time

from tools.observe_lsd_registration import HEADER
from tools.observe_bootstrap_startup_container import (
    Memory, thread_identity, same_identity, select_image_anchor,
    configuration as startup_configuration,
)
from tools.observer_mapped_image import checked_image_site
from tools.observe_bootstrap_container_result import controlled_debugger

SERVER_SHA = '99d0e2e48cbc35a1257d6a7c4e557799c208aa4057a8326a27a323471cfa46d7'
PROVIDER_SHA = '270792d13b1e06c0563ed63b885240b73708369b33d9d65d50ac08a278bf2b3e'
SENDER_SHA = '2a5d782f1945fe80ef9e73539ce1a7bb97255cc77c981b5f314b8b5d2c6881e3'
ARCHIVE_SHA = 'e54c065378ef922d2159d08bb133eecc256668a5acf4f9048f0e348e1188df46'
DISPATCH_SHA = 'c8916ca8cc53d106df692b89a087324a6ce0b7b74e0772d95b6f1fbf3351c459'
LSD_SHA = 'c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1'
BODY = bytes.fromhex(
    '3f6370780500000000f00000fc00000009000000436f6e7461696e6572436c6173730000'
    '004000000c00000000000000506c6174666f726d00000000004000000700000000000000'
    '4964656e7469666965727341727261790000000000e000001c0000000100000000900000'
    '0e000000636f6d2e6170706c652e6c7364000000466c6167730000000040000003000000'
    '090000004578706c69636974000000000040000023000000000000005072697661746546'
    '6c616773000000000040000003000000000000005472616e7369656e7400000000200000'
    '00000000506572736f6e614b65726e656c494400004000000000000000000000436f6d6d'
    '616e6400004000002700000000000000')
BODY_SHA = 'bbb7120f152b8a6955c0e091eebf7860c225036aafd80d6eb3404cea5ba75587'
SITES = dict(entry=0x18cce0, result=0x18ce4a, caller=0x1aae0a)
CHAIN_MAX_PORTS = 16  # Root included: at most 15 in-transit links.
CHAIN_MAX_READS = 96
CHAIN_MAX_BYTES = 1024
SEND_BYTES = {0x20d84: 'e84dae01004883c4104189c7448b4d8c',
              0x20d89: '4883c4104189c7448b4d8c41f6c10474'}

# Each offset is checked against this exact image's DWARF, both offline and in
# the attached debugger. No print/dereference of an entire union or C++ object.
FIELDS = {
    'k_header': ('struct ipc_kmsg', 'ikm_header', 24),
    'bits': ('struct ipc_port', 'ip_object.io_bits', 0),
    'refs': ('struct ipc_port', 'ip_object.io_references', 4),
    'queue': ('struct ipc_port', 'ip_messages', 40),
    'name': ('struct ipc_port', 'ip_messages.data.port.receiver_name', 124),
    'receiver': ('struct ipc_port', 'data.receiver', 144),
    'destination': ('struct ipc_port', 'data.destination', 144),
    'timestamp': ('struct ipc_port', 'data.timestamp', 144),
    'kobject': ('struct ipc_port', 'kdata.kobject', 152),
    'kolabel': ('struct ipc_port', 'kdata.kolabel', 152),
    'space_bits': ('struct ipc_space', 'is_bits', 32),
    'space_task': ('struct ipc_space', 'is_task', 64),
    'active': ('struct task', 'active', 36),
    'ipc_active': ('struct task', 'ipc_active', 37),
    'audit': ('struct task', 'audit_token', 164),
    'task_space': ('struct task', 'itk_space', 848),
    'xnu_task': ('struct dtape_task', 'xnu_task', 5536),
    'context': ('struct dtape_task', 'context', 0),
    'saved_pid': ('struct dtape_task', 'saved_pid', 8),
    'task_eid': ('struct dtape_task', 'p_ident.eid', 104),
    'pid': ('DarlingServer::Process', '_pid', 24),
    'nspid': ('DarlingServer::Process', '_nspid', 28),
    'process_eid': ('DarlingServer::Process', '_eid', 32),
    'dtask': ('DarlingServer::Process', '_dtapeTask', 216),
    'tid': ('DarlingServer::Thread', '_tid', 24),
    'nstid': ('DarlingServer::Thread', '_nstid', 28),
    'thread_process': ('DarlingServer::Thread', '_process', 40),
    'dthread': ('DarlingServer::Thread', '_dtapeThread', 1248),
    'xnu_thread': ('struct dtape_thread', 'xnu_thread', 1144),
    'thread_task': ('struct thread', 'task', 1736),
}
DEPENDENCIES = ('tools/observe_bootstrap_startup_destination.py',
                'tools/observe_bootstrap_startup_container.py',
                'tools/observe_lsd_registration.py', 'tools/observer_mapped_image.py',
                'tools/observe_bootstrap_container_result.py')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def publish(path, value):
    """One exclusive, atomically visible handshake; return its exact byte hash."""
    path = Path(path)
    raw = (json.dumps(value, sort_keys=True) + '\n').encode()
    temporary = path.with_suffix(path.suffix + '.tmp')
    if path.exists():
        raise ValueError('handshake already published: ' + str(path))
    with temporary.open('xb') as stream:
        stream.write(raw)
    temporary.replace(path)
    return hashlib.sha256(raw).hexdigest()


def read_handshake(path):
    with Path(path).open('rb') as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError('handshake exceeds bounded size')
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def validate_ack(ack, selection, digest, server, deadline):
    if (ack != dict(selection_sha256=digest, server=server,
                    sender=selection['sender'], sequence=selection['sequence'], deadline=deadline)):
        raise ValueError('selection acknowledgement bytes/lifetime/scope mismatch')


def dwarf_layout(gdb, *, kernel_bridge=False):
    result = {}
    for key, (typ, field, _) in FIELDS.items():
        result[key] = int(gdb.parse_and_eval('&((%s*)0)->%s' % (typ, field)))
    result['header_size'] = int(gdb.parse_and_eval('sizeof(mach_msg_header_t)'))
    result['tls_size'] = int(gdb.parse_and_eval('sizeof(currentThreadVar)'))
    if kernel_bridge:
        from tools.bootstrap_launchd_kernel_bridge import FIELDS as bridge_fields
        for key, (typ, field, _) in bridge_fields.items():
            result[key] = int(gdb.parse_and_eval('&((%s*)0)->%s' % (typ, field)))
        result['entry_size'] = int(gdb.parse_and_eval('sizeof(struct ipc_entry)'))
        for key, typ, field in (('entry_bits_size', 'ipc_entry', 'ie_bits'),
                                ('entry_object_size', 'ipc_entry', 'ie_object'),
                                ('table_size_width', 'ipc_space', 'is_table_size')):
            result[key] = int(gdb.parse_and_eval('sizeof(((struct %s*)0)->%s)' % (typ, field)))
    return result


def elf_bytes(path, address, size):
    data = Path(path).read_bytes()
    if data[:6] != b'\x7fELF\x02\x01':
        raise ValueError('requires little-endian ELF64')
    phoff = struct.unpack_from('<Q', data, 32)[0]
    entsize, count = struct.unpack_from('<HH', data, 54)
    for i in range(count):
        kind, flags, off, vm, _, filesz, _, _ = struct.unpack_from('<IIQQQQQQ', data, phoff+i*entsize)
        if kind == 1 and flags & 1 and vm <= address and address+size <= vm+filesz:
            return data[off+address-vm:off+address-vm+size]
    raise ValueError('site outside file-backed executable segment')


def inspect_image(image, sites=SITES, *, kernel_bridge=False):
    """Offline DWARF inspection only. Returned fixtures require explicit opt-in."""
    root = str(Path(__file__).resolve().parents[1])
    code = ('import sys,json;sys.path.insert(0,'+repr(root)+');'
            'from tools.observe_bootstrap_startup_destination import dwarf_layout;'
            'print("XSIM_LAYOUT "+json.dumps(dwarf_layout(gdb,kernel_bridge='+repr(kernel_bridge)+')))')
    argv = ['gdb', '-nx', '-batch', str(image), '-ex', 'python '+code]
    result = subprocess.run(argv, capture_output=True, text=True, timeout=20)
    rows = [json.loads(s[12:]) for s in result.stdout.splitlines() if s.startswith('XSIM_LAYOUT ')]
    if result.returncode or len(rows) != 1:
        raise ValueError('DWARF prerequisite missing: '+result.stdout+result.stderr)
    return dict(image=str(Path(image).resolve()), image_sha256=sha(image), sites=sites,
                layout=rows[0], site_bytes={k: elf_bytes(image, v, 16).hex() for k, v in sites.items()},
                dwarf_command=argv, dwarf_stdout=result.stdout, dwarf_stderr=result.stderr,
                dwarf_exit=result.returncode)


def authenticate_provider(provider, sender, *, kernel_bridge=False):
    """Rehash retained manifests, frozen leaves, build receipt, source and DWARF."""
    provider, sender = Path(provider), Path(sender)
    receipts = {}
    for directory, pin in ((provider, PROVIDER_SHA), (sender, SENDER_SHA)):
        if sha(directory/'snapshot.json') != pin:
            raise ValueError('snapshot SHA mismatch')
        manifest = json.loads((directory/'snapshot.json').read_text())
        names = list(manifest['files']) if directory == provider else [
            'darlingserver', 'server-source.tar.gz', 'posix-shm-qualification/build-server.json',
            'build-provenance.json', 'posix-shm-source/tools/build_sandbox_posix_shm_v89_server.py']
        for name in names:
            path = directory/name
            if path.stat().st_mode & 0o222 or sha(path) != manifest['files'][name]:
                raise ValueError('mutable/mismatched frozen leaf: '+str(path))
            receipts[str(path)] = manifest['files'][name]
    if sha(provider/'darlingserver') != SERVER_SHA or sha(sender/'server-source.tar.gz') != ARCHIVE_SHA:
        raise ValueError('server/source prerequisite mismatch')
    provenance = json.loads((sender/'build-provenance.json').read_text())
    if provenance['binary_sha256'] != SERVER_SHA:
        raise ValueError('build provenance names a different server')
    members = {}
    with tarfile.open(sender/'server-source.tar.gz') as archive:
        names = ('duct-tape/xnu/osfmk/ipc/ipc_kmsg.c', 'duct-tape/xnu/osfmk/ipc/mach_msg.c',
                     'duct-tape/xnu/osfmk/ipc/ipc_port.h', 'duct-tape/xnu/osfmk/ipc/ipc_object.h',
                     'duct-tape/xnu/osfmk/ipc/ipc_space.h',
                     'duct-tape/src/task.c', 'src/process.cpp', 'src/thread.cpp',
                     'internal-include/darlingserver/process.hpp', 'internal-include/darlingserver/thread.hpp')
        if kernel_bridge:
            names += ('duct-tape/xnu/osfmk/ipc/ipc_entry.h', 'duct-tape/xnu/osfmk/ipc/ipc_entry.c',
                      'duct-tape/xnu/osfmk/ipc/ipc_object.c', 'duct-tape/xnu/osfmk/mach/port.h')
        for name in names:
            key = 'darlingserver/'+name
            member = archive.getmember('source/'+key)
            if not member.isfile() or member.size > 2*1024*1024:
                raise ValueError('invalid bounded source member')
            digest = hashlib.sha256(archive.extractfile(member).read()).hexdigest()
            if digest != provenance['posix_shm_v89_source_after'][key]['sha256']:
                raise ValueError('archive differs from actual build source: '+key)
            members[key] = digest
    result = inspect_image(provider/'darlingserver', kernel_bridge=kernel_bridge)
    expected = {k: row[2] for k, row in FIELDS.items()}
    expected.update(header_size=32, tls_size=16)
    if kernel_bridge:
        from tools.bootstrap_launchd_kernel_bridge import FIELDS as bridge_fields
        expected.update({k: row[2] for k, row in bridge_fields.items()}, entry_size=24)
        expected.update(entry_bits_size=4, entry_object_size=8, table_size_width=4)
    if result['layout'] != expected:
        raise ValueError('current image DWARF differs from authenticated layout')
    result.update(kind='frozen-v89', provider_sha256=PROVIDER_SHA, source_archive_sha256=ARCHIVE_SHA,
                  sources=receipts, build_source_members=members)
    if kernel_bridge:
        result['kernel_bridge_layout'] = True
    return result


def select_request(process, sequence, registers, read_memory, maps, startup_event):
    """Call inside the existing client's stopped final-send callback.

    `startup_event` is its already joined dispatch_entry event. The owner keeps
    the existing startup-call selection; this adapter selects no new process.
    """
    if (not same_identity(thread_identity(process['pid'], process['tid']), process)
            or startup_event.get('kind') != 'dispatch_entry'
            or startup_event.get('joined') is not True
            or not same_identity(startup_event.get('context', {}), process)
            or startup_event['request']['object'] != registers['r14']):
        raise ValueError('original startup invocation/lifetime is not joined')
    memory = Memory(read_memory, maps)
    prior = startup_event['registers']
    frame = prior['rsp']-8
    chain = memory.walk(registers['rbp'])
    link = next((f for f in chain['frames'] if f['frame'] == frame
                 and f['saved_frame'] == prior['rbp']), None)
    if link is None:
        raise ValueError('final send lost selected dispatch frame')
    proofs, anchors = {}, {}
    images = startup_configuration(process, sequence)['images']
    for name in ('lsd', 'dispatch'):
        anchors[name] = select_image_anchor(maps, images[name], {})
    if registers['rip'] != anchors['dispatch']['slide']+0x20d84:
        raise ValueError('not stopped at exact final send')
    for name, image, address in (
        ('lsd', images['lsd'], anchors['lsd']['address']),
        ('send', images['dispatch'], registers['rip']),
        ('post', images['dispatch'], anchors['dispatch']['slide']+0x20d89),
    ):
        proofs[name] = checked_image_site(process['pid'], maps, image['suffix'], address,
                                          image['sha256'], read_memory)
    obj = registers['r14']
    mode = memory.integer(obj+0x48, 4)
    header = memory.integer(obj+0x58) if mode else obj+0x58
    if header != registers['rbx']:
        raise ValueError('dispatch message/header identity mismatch')
    channel = memory.integer(registers['rbp']-0x70)
    if channel != startup_event['channel']:
        raise ValueError('dispatch channel changed at final send')
    selection = dict(schema='startup-destination-selection-v1', sender=process, sequence=sequence,
        user_address=header, dispatch_message=obj, channel=channel,
        selected_monotonic_ns=time.monotonic_ns(), wire=memory.exact(header, 292).hex(),
        lsd_sha256=LSD_SHA, dispatch_sha256=DISPATCH_SHA, send_vm=0x20d84, post_vm=0x20d89,
        selector_kind='authenticated-original-send', image_validations=proofs,
        dispatch_frame=frame, dispatch_caller_frame=prior['rbp'], dispatch_return_pc=link['return_pc'],
        final_frame=registers['rbp'], frame_chain=chain,
        startup_event_sha256=hashlib.sha256(json.dumps(startup_event, sort_keys=True).encode()).hexdigest())
    validate_selection(selection)
    if not same_identity(thread_identity(process['pid'], process['tid']), process):
        raise ValueError('original lifetime changed during selection')
    return selection


def validate_selection(selection, *, fixture=False):
    """One exact populated send, never a body hash or numeric-port-only selector."""
    if not isinstance(selection, dict) or selection.get('schema') != 'startup-destination-selection-v1':
        raise ValueError('one explicit selection object required (no ambiguous lists)')
    sender = selection['sender']
    if not same_identity(sender, sender) or any(int(sender[k]) <= 0 for k in ('pid', 'start', 'tid', 'thread_start')):
        raise ValueError('incomplete sender lifetime')
    if type(selection['sequence']) is not int or selection['sequence'] < 0:
        raise ValueError('explicit external sequence required')
    if any(type(selection[k]) is not int or selection[k] <= 0
           for k in ('user_address', 'dispatch_message', 'channel', 'selected_monotonic_ns')):
        raise ValueError('fresh stopped request identity required')
    raw = bytes.fromhex(selection['wire'])
    if len(raw) != 292 or raw[24:] != BODY or hashlib.sha256(BODY).hexdigest() != BODY_SHA:
        raise ValueError('full bounded Command39/class12/com.apple.lsd body mismatch')
    bits, size, remote, local, voucher, mid = struct.unpack('<6I', raw[:24])
    # Voucher may be populated by dispatch, but every bit/name is subsequently
    # compared exactly to copyin entry. Complex/unknown disposition bits refuse.
    if (size != 292 or mid != 0x40000000 or remote in (0, 0xffffffff)
            or local in (0, 0xffffffff) or bits & 0xffe00000 or bits & 0xffff != 0x1513
            or (bits >> 16) & 31 not in (0, 19) or bool(voucher) != bool((bits >> 16) & 31)):
        raise ValueError('populated simple header/dispositions required')
    if selection.get('dispatch_sha256') != DISPATCH_SHA or selection.get('lsd_sha256') != LSD_SHA:
        raise ValueError('original image pins required')
    if selection.get('send_vm') != 0x20d84 or selection.get('post_vm') != 0x20d89:
        raise ValueError('exact final send sites required')
    if fixture:
        if selection.get('selector_kind') != 'authored-host-fixture':
            raise ValueError('fixture selection must be explicitly labelled')
    else:
        if selection.get('selector_kind') != 'authenticated-original-send':
            raise ValueError('authenticated original selection required')
        proofs = selection['image_validations']
        if proofs['lsd']['sha256'] != LSD_SHA or proofs['lsd']['file_offset'] != 0x4000:
            raise ValueError('original lsd anchor not authenticated')
        for name, vm in (('send', 0x20d84), ('post', 0x20d89)):
            p = proofs[name]
            if (p['sha256'] != DISPATCH_SHA or p['file_offset'] != 0x4000+vm
                    or p['instruction_bytes'] != SEND_BYTES[vm]):
                raise ValueError('original dispatch site/bytes not authenticated')
        if len(selection.get('startup_event_sha256', '')) != 64:
            raise ValueError('joined startup selection receipt required')
        if (any(type(selection.get(k)) is not int or selection[k] <= 0 for k in
                ('dispatch_frame', 'dispatch_caller_frame', 'dispatch_return_pc', 'final_frame'))
                or not any(f['frame'] == selection['dispatch_frame']
                           and f['saved_frame'] == selection['dispatch_caller_frame']
                           and f['return_pc'] == selection['dispatch_return_pc']
                           for f in selection['frame_chain']['frames'])):
            raise ValueError('exact selected dispatch frame proof required')
    return raw


def configuration(authentication, server, selection_path, armed_path, acknowledged_path,
                  stop_path, deadline, *, mapped_image=None, max_events=512, allow_fixture=False,
                  scope=None, kernel_bridge=None):
    if authentication.get('kind') != 'frozen-v89' and not allow_fixture:
        raise ValueError('authenticated current provider required')
    if authentication.get('kind') != 'frozen-v89' and authentication['image_sha256'] == SERVER_SHA:
        raise ValueError('fixture contract cannot target the original server')
    if authentication.get('kind') == 'frozen-v89' and authentication['image_sha256'] != SERVER_SHA:
        raise ValueError('wrong server image')
    if authentication.get('kind') == 'frozen-v89' and authentication['sites'] != SITES:
        raise ValueError('wrong authenticated server boundary')
    if mapped_image is None:
        if authentication.get('kind') == 'frozen-v89':
            raise ValueError('explicit installed server image path required')
        mapped_image = authentication['image']
    if not Path(mapped_image).is_absolute():
        raise ValueError('absolute installed server image path required')
    if not same_identity(server, server) or server['pid'] <= 0:
        raise ValueError('explicit server process/thread lifetime required')
    if not math.isfinite(deadline) or not 0 < deadline-time.monotonic() <= 60:
        raise ValueError('absolute bounded deadline <=60s required')
    if type(max_events) is not int or not 1 <= max_events <= 4096:
        raise ValueError('bounded event count required')
    paths = list(map(Path, (selection_path, armed_path, acknowledged_path, stop_path)))
    if len(set(paths)) != 4 or any(p.exists() for p in paths):
        raise ValueError('distinct fresh handshake paths required')
    root = Path(__file__).resolve().parents[1]
    if scope is not None and (scope['client_deadline'] != deadline
            or not same_identity(scope['sender'], scope['sender'])
            or type(scope['sequence']) is not int):
        raise ValueError('selected client scope differs')
    result = dict(authentication=authentication, server=server, mapped_image=str(mapped_image),
                selection_path=str(selection_path),
                armed_path=str(armed_path), acknowledged_path=str(acknowledged_path),
                stop_path=str(stop_path), deadline=deadline, max_events=max_events,
                source_pins={name: sha(root/name) for name in DEPENDENCIES}, scope=scope)
    if kernel_bridge is not None:
        from tools.bootstrap_launchd_kernel_bridge import validate_option, DEPENDENCIES as bridge_dependencies
        validate_option(kernel_bridge, authentication, deadline)
        result['kernel_bridge'] = kernel_bridge
        result['source_pins'].update({name: sha(root/name) for name in bridge_dependencies})
    return result


class ReadLimitError(ValueError):
    def __init__(self, reason):
        super().__init__('read budget exhausted ('+reason+')')
        self.reason = reason


class Reader:
    """Per-event aggregate budget as well as per-read map/range bounds."""
    def __init__(self, read, maps, layout, *, max_reads=256, max_bytes=16384):
        self.memory = Memory(read, maps)
        self.layout = layout
        self.reads = self.bytes = 0
        self.max_reads, self.max_bytes = max_reads, max_bytes

    def raw(self, address, size):
        if self.reads >= self.max_reads:
            raise ReadLimitError('read-bound')
        if self.bytes+size > self.max_bytes:
            raise ReadLimitError('byte-bound')
        self.reads += 1
        self.bytes += size
        return self.memory.exact(address, size)

    def integer(self, address, size=8):
        return int.from_bytes(self.raw(address, size), 'little')

    def field(self, address, name, size=8):
        return self.integer(address+self.layout[name], size)


def task_identity(reader, task, space):
    """No methods invoked: reciprocal dtape/Process links plus actual /proc birth."""
    out = dict(task=task, space=space, proof='unproved')
    try:
        out['space_bits'] = reader.field(space, 'space_bits', 4)
        # Authenticated v89 ipc_space.h:110-135, not modern XNU's layout.
        if out['space_bits'] & 0x40000000 or not out['space_bits'] & 0x0fffffff:
            raise ValueError('inactive or unreferenced receive space')
        out['active'] = reader.field(task, 'active', 1)
        out['ipc_active'] = reader.field(task, 'ipc_active', 1)
        out['audit'] = list(struct.unpack('<8I', reader.raw(task+reader.layout['audit'], 32)))
        out['task_space'] = reader.field(task, 'task_space')
        dtask = task-reader.layout['xnu_task']
        out['dtape_task'] = dtask
        out['saved_pid'] = reader.field(dtask, 'saved_pid', 4)
        out['eternal_id'] = reader.field(dtask, 'task_eid')
        process = reader.field(dtask, 'context')
        out['process'] = process
        out['pid'] = reader.field(process, 'pid', 4)
        out['namespace_pid'] = reader.field(process, 'nspid', 4)
        out['process_eternal_id'] = reader.field(process, 'process_eid')
        out['process_dtask'] = reader.field(process, 'dtask')
        if (not out['active'] or not out['ipc_active'] or out['task_space'] != space
                or out['process_dtask'] != dtask or not out['eternal_id']
                or out['process_eternal_id'] != out['eternal_id']
                or out['audit'][5] != out['saved_pid'] or out['saved_pid'] != out['namespace_pid']
                or not out['audit'][7]):
            raise ValueError('nonreciprocal or inactive task/process generation')
        out['host'] = thread_identity(out['pid'], out['pid'])
        root = Path('/proc')/str(out['pid'])
        # These name the actual host process reached by the reciprocal bridge.
        # A launcher executable/argv is not proof of a mapped Apple image hash.
        with (root/'cmdline').open('rb') as stream:
            cmdline = stream.read(4097)
        out['process_observation'] = dict(exe=str((root/'exe').readlink()),
                                         cmdline_hex=cmdline[:4096].hex(),
                                         cmdline_truncated=len(cmdline) > 4096)
        if not same_identity(out['host'], thread_identity(out['pid'], out['pid'])):
            raise ValueError('process lifetime changed during bridge read')
        out['proof'] = 'reciprocal-task-process-and-proc-lifetime'
    except (ValueError, OSError, RuntimeError) as error:
        out['unavailable'] = str(error)
        if isinstance(error, ReadLimitError):
            out['stop_reason'] = error.reason
    return out


def sender_identity(reader, space, current_thread):
    task = reader.field(space, 'space_task')
    out = task_identity(reader, task, space)
    if out['proof'] == 'unproved':
        return out
    try:
        process = reader.field(current_thread, 'thread_process')  # shared_ptr first word
        dt = reader.field(current_thread, 'dthread')
        out.update(thread=current_thread, dtape_thread=dt,
                   tid=reader.field(current_thread, 'tid', 4),
                   namespace_tid=reader.field(current_thread, 'nstid', 4))
        if process != out['process'] or reader.field(dt+reader.layout['xnu_thread'], 'thread_task') != task:
            raise ValueError('current thread does not belong to sender task')
        out['host'] = thread_identity(out['pid'], out['tid'])
    except (ValueError, OSError, RuntimeError) as error:
        out.update(proof='unproved', unavailable=str(error))
    return out


def port_snapshot(reader, port):
    out = dict(address=port, state='unknown', ownership='unproved',
               conditional_field=None, stop_reason='unreadable')

    def conditional(name, size=8):
        field = out['conditional_field'] = dict(name=name, address=port+reader.layout[name],
                                               size=size, read=False)
        value = reader.field(port, name, size)
        field.update(read=True, value=value)
        return value

    try:
        if port in (0, 0xffffffffffffffff):
            out['stop_reason'] = 'invalid-port'
            raise ValueError('invalid translated port')
        bits = out['bits'] = reader.field(port, 'bits', 4)
        refs = out['references'] = reader.field(port, 'refs', 4)
        if bits & 0x7fff0000 or not refs:
            out['stop_reason'] = 'invalid-object' if bits & 0x7fff0000 else 'zero-references'
            raise ValueError('wrong object type or zero references')
        if not bits & 0x80000000:
            out['state'] = 'inactive'
            out['death_timestamp'] = conditional('timestamp', 4)
        elif bits & 0x800:
            key = 'kolabel' if bits & 0x400 else 'kobject'
            out.update(state='kernel-object', kobject_type=bits & 0x3ff)
            out[key] = conditional(key)
        elif bits & 0x7ff:
            out['stop_reason'] = 'contradictory-tags'
            out['receive_name'] = reader.field(port, 'name', 4)
            raise ValueError('kernel type/label without kernel-object tag')
        else:
            name = out['receive_name'] = reader.field(port, 'name', 4)
            out['queue_address'] = port+reader.layout['queue']
            if name == 0:
                dest = conditional('destination')
                out.update(state='transit' if dest else 'limbo', forwarding_destination=dest)
            elif name != 0xffffffff:
                space = conditional('receiver')
                if not space:
                    out['stop_reason'] = 'contradictory-state'
                    raise ValueError('named receiver has no space')
                out.update(state='in-space', receiver_space=space)
                out['space_bits'] = reader.field(space, 'space_bits', 4)
                out['receiver'] = task_identity(reader, reader.field(space, 'space_task'), space)
                out['ownership'] = out['receiver']['proof']
            else:
                out['stop_reason'] = 'contradictory-state'
                raise ValueError('invalid receive name')
        # Retain the raw scalar for dead/kernel ports too, but never use it to
        # choose their union member. Failure cannot erase the known root state.
        if 'receive_name' not in out:
            out['receive_name'] = reader.field(port, 'name', 4)
        receiver = out.get('receiver', {})
        out['stop_reason'] = receiver.get('stop_reason',
            'in-space-owner-unproved' if receiver.get('proof') == 'unproved' else out['state'])
    except (ValueError, OSError, RuntimeError) as error:
        out['unavailable'] = str(error)
        if isinstance(error, ReadLimitError):
            out['stop_reason'] = error.reason
    return out


def destination_chain_snapshot(reader, port):
    """One all-stop receive-right chain, not a message forwarding trace.

    Frozen ipc_port.h:96-108 and ipc_port.c:1173-1186,1294-1295 describe
    ip_destination as the referenced destination of the message carrying the
    receive right. Only active, non-kobject, unnamed ports select that member.
    No address/identity from an earlier stop or capture is reused.
    """
    bounded = Reader(reader.raw, reader.memory.maps_text, reader.layout,
                     max_reads=CHAIN_MAX_READS, max_bytes=CHAIN_MAX_BYTES)
    root = port_snapshot(bounded, port)
    chain = dict(schema='in-transit-receive-right-chain-v1', root_address=port,
                 limits=dict(ports=CHAIN_MAX_PORTS, depth=CHAIN_MAX_PORTS-1,
                             reads=CHAIN_MAX_READS, bytes=CHAIN_MAX_BYTES),
                 hops=[], terminal=None, terminal_holder=None)
    seen, current = {}, root
    while True:
        hop = dict(current, depth=len(chain['hops']))
        for field in ('bits', 'references', 'receive_name'):
            hop.setdefault(field, None)  # Unavailable raw fields are never invented.
        seen[hop['address']] = hop['depth']
        chain['hops'].append(hop)
        if hop['state'] != 'transit':
            chain['terminal'] = dict(depth=hop['depth'], address=hop['address'], state=hop['state'])
            if hop['state'] == 'in-space' and hop['ownership'] != 'unproved':
                chain['terminal_holder'] = dict(port_address=hop['address'], depth=hop['depth'],
                                                receiver=hop['receiver'])
            break
        following = hop['forwarding_destination']
        if following in seen:
            hop.update(stop_reason='repeated-pointer', next_address=following,
                       repeated_depth=seen[following])
            break
        if len(chain['hops']) == CHAIN_MAX_PORTS:
            hop.update(stop_reason='depth-bound', next_address=following)
            break
        hop['stop_reason'] = 'followed-in-transit-destination'
        current = port_snapshot(bounded, following)
    chain.update(stop_reason=hop['stop_reason'], reads=bounded.reads, bytes=bounded.bytes)
    return root, chain


def entry_snapshot(reader, registers, sites, selection, current_thread, *, fixture=False):
    raw = validate_selection(selection, fixture=fixture)
    # Before prologue RBP is the caller frame; RSP holds its exact return PC.
    frame = registers['rbp']
    if (reader.integer(registers['rsp']) != sites['caller']
            or reader.integer(frame-0x18) != selection['user_address']
            or reader.integer(frame-0x20, 4) != len(raw)):
        return None
    kmsg, space = registers['rdi'], registers['rsi']
    header = reader.field(kmsg, 'k_header')
    expanded = reader.raw(header, 300)
    bits, size, remote, local, voucher, mid = struct.unpack('<IIQQII', expanded[:32])
    user = struct.pack('<6I', bits, size-8, remote & 0xffffffff, local & 0xffffffff, voucher, mid)
    if remote >> 32 or local >> 32 or size != 300 or user != raw[:24] or expanded[32:] != raw[24:]:
        return None
    identity = sender_identity(reader, space, current_thread)
    if identity['proof'] == 'unproved' or not same_identity(identity['host'], selection['sender']):
        return None
    return dict(kmsg=kmsg, header=header, header_bytes=expanded[:32].hex(), body_sha256=BODY_SHA,
                body=expanded[32:].hex(), user_header=raw[:24].hex(), user_address=selection['user_address'],
                sender=identity, entry_rsp=registers['rsp'], caller_frame=frame,
                copyin_frame=registers['rsp']-8, server_tid=registers['server_tid'],
                selection=selection, monotonic_ns=time.monotonic_ns())


def result_snapshot(reader, registers, entry, current_thread):
    raw_result = registers['rax'] & 0xffffffff
    out = dict(raw_result=raw_result, result_register_64=registers['rax'],
               entry=entry, destination=None, identity='unproved', monotonic_ns=time.monotonic_ns())
    if registers['rbp'] != entry['copyin_frame'] or registers['server_tid'] != entry['server_tid']:
        raise ValueError('copyin result frame/thread mismatch')
    # Failure never reads even the kmsg/header: cleaned rights are not objects.
    if raw_result:
        out['identity'] = 'paired-copyin-frame-failure'
        return out
    try:
        if reader.integer(registers['rbp']-0x10) != entry['kmsg']:
            raise ValueError('copyin kmsg identity changed')
        if callable(current_thread):
            current_thread = current_thread()
        identity = sender_identity(reader, entry['sender']['space'], current_thread)
        if identity != entry['sender']:
            raise ValueError('sender/task generation changed during copyin')
        header = reader.field(entry['kmsg'], 'k_header')
        raw = reader.raw(header, 300)
        bits, size, port, reply, voucher, mid = struct.unpack('<IIQQII', raw[:32])
        out.update(header=header, header_bytes=raw[:32].hex(), body=raw[32:].hex(),
                   translated_remote_port=port, translated_local_port=reply,
                   header_bits=bits, header_size=size, voucher=voucher, message_id=mid)
        if header != entry['header'] or size != 300 or mid != 0x40000000 or raw[32:].hex() != entry['body']:
            raise ValueError('successful kmsg/header/body identity mismatch')
        out['identity'] = 'paired-copyin-success'
        out['destination'], out['destination_chain'] = destination_chain_snapshot(reader, port)
    except (ValueError, OSError, RuntimeError) as error:
        out['unavailable'] = str(error)
    return out


def render(config, source_root=None):
    root = str(source_root or Path(__file__).resolve().parents[1])
    return (HEADER+'\nset may-call-functions off\npython\n'
            'import sys;sys.path.insert(0,'+repr(root)+')\n'
            'from tools.observe_bootstrap_startup_destination import observe_gdb\n'
            'observe_gdb('+repr(config)+')\nend\n')


def observe_gdb(config):
    import gdb
    import threading
    import signal

    done = threading.Event()
    sites, breaks = {}, []
    pending = last_signal = selection = entry = None
    result = dict(schema='startup-destination-result-v1', outcome='authentication', error=None,
                  events=0, rejections=0, traps=[], snapshot=None, validations=[], detach='unproved')
    pid = gdb.selected_inferior().pid
    auth = config['authentication']
    started = time.monotonic()

    def identity():
        return thread_identity(pid, config['server']['tid'])

    def read(address, size):
        try:
            return bytes(gdb.selected_inferior().read_memory(address, size))
        except gdb.error as error:
            raise ValueError(str(error)) from error

    def reader():
        with open('/proc/%d/maps' % pid) as f:
            maps = f.read(4*1024*1024+1)
        if len(maps) > 4*1024*1024:
            raise ValueError('maps bound')
        return Reader(read, maps, auth['layout'])

    def registers():
        r = {key: int(gdb.parse_and_eval('$'+key)) for key in ('rax', 'rbp', 'rsp', 'rdi', 'rsi', 'pc')}
        r['server_tid'] = gdb.selected_thread().ptid[1]
        return r

    def current(rr):
        # Address expression only; TLS resolves for the actual stopped worker.
        return rr.integer(int(gdb.parse_and_eval('&currentThreadVar')))

    class Site(gdb.Breakpoint):
        def __init__(self, role):
            super().__init__('*%#x' % sites[role], gdb.BP_HARDWARE_BREAKPOINT, internal=True)
            self.role = role

        def stop(self):
            nonlocal pending
            pending = self.role
            return True

    def stopped(event):
        nonlocal last_signal
        last_signal = getattr(event, 'stop_signal', None)
        if last_signal is None and pending is None:
            try:
                if int(gdb.parse_and_eval('$_siginfo.si_signo')) == signal.SIGTRAP:
                    last_signal = 'SIGTRAP'
            except gdb.error:
                pass

    def tick():
        if done.is_set():
            return
        try:
            if (time.monotonic() >= config['deadline'] or Path(config['stop_path']).exists()
                    or selection is None and Path(config['selection_path']).exists()):
                if gdb.selected_thread() is not None and gdb.selected_thread().is_running():
                    gdb.execute('interrupt')
        except gdb.error:
            pass

    def timer():
        signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT})
        while not done.wait(.05):
            gdb.post_event(tick)

    connected = False
    try:
        root = Path(__file__).resolve().parents[1]
        if gdb.parameter('non-stop'):
            raise ValueError('all-stop debugger required')
        if any(sha(root/name) != pin for name, pin in config['source_pins'].items()):
            raise ValueError('observer source authentication failed')
        if pid != config['server']['pid'] or not same_identity(identity(), config['server']):
            raise ValueError('server lifetime mismatch')
        if dwarf_layout(gdb, kernel_bridge='kernel_bridge' in config) != auth['layout']:
            raise ValueError('attached image DWARF mismatch')
        r = reader()
        mappings = []
        for line in Path('/proc/%d/maps' % pid).read_text().splitlines():
            row = line.split(maxsplit=5)
            if len(row) == 6 and row[5] == config['mapped_image'] and 'x' in row[1]:
                mappings.append(row)
        # Resolve using ELF executable segments, never an assumed text base.
        for role, vm in auth['sites'].items():
            candidates = []
            for row in mappings:
                lo, hi = (int(x, 16) for x in row[0].split('-'))
                offset = int(row[2], 16)
                data = Path(auth['image']).read_bytes()
                phoff = struct.unpack_from('<Q', data, 32)[0]
                entsize, count = struct.unpack_from('<HH', data, 54)
                for i in range(count):
                    kind, flags, off, base, _, n, _, _ = struct.unpack_from('<IIQQQQQQ', data, phoff+i*entsize)
                    if kind == 1 and flags & 1 and base <= vm < base+n:
                        address = lo+(off+vm-base)-offset
                        if lo <= address and address+16 <= hi:
                            candidates.append(address)
            if len(candidates) != 1:
                raise ValueError('ambiguous/missing executable mapping')
            sites[role] = candidates[0]
            fact = checked_image_site(pid, Path('/proc/%d/maps' % pid).read_text(),
                                      config['mapped_image'], sites[role], auth['image_sha256'], read,
                                      aliases=(auth['image'],))
            if fact['instruction_bytes'] != auth['site_bytes'][role]:
                raise ValueError('site-byte prerequisite differs')
            result['validations'].append(dict(role=role, **fact))
        for name in ('entry', 'result'):
            breaks.append(Site(name))
        gdb.events.stop.connect(stopped)
        connected = True
        result['outcome'] = 'observing'
        publish(config['armed_path'], dict(server=identity(), authentication=auth,
                                          deadline=config['deadline']))
        threading.Thread(target=timer, daemon=True).start()
        resume = 'continue'
        while result['outcome'] == 'observing' and gdb.selected_inferior().pid:
            if time.monotonic() >= config['deadline'] or Path(config['stop_path']).exists():
                result['outcome'] = 'deadline' if not Path(config['stop_path']).exists() else 'cancelled'
                break
            if selection is None and Path(config['selection_path']).exists():
                selection, selection_digest = read_handshake(config['selection_path'])
                validate_selection(selection, fixture=auth['kind'] == 'authored-host-fixture')
                if selection['selected_monotonic_ns'] < int(started*1e9):
                    raise ValueError('stale selection predates arming')
                if not same_identity(thread_identity(selection['sender']['pid'], selection['sender']['tid']), selection['sender']):
                    raise ValueError('selected sender lifetime changed')
                scope = config.get('scope')
                if scope is not None and (selection['sender'] != scope['sender']
                        or selection['sequence'] != scope['sequence']):
                    raise ValueError('selection differs from client scope')
                ack = dict(selection_sha256=selection_digest, server=identity(),
                           sender=selection['sender'], sequence=selection['sequence'], deadline=config['deadline'])
                publish(config['acknowledged_path'], ack)
                result.update(selection=selection, acknowledgement=ack)
            pending = last_signal = None
            command, resume = resume, 'continue'
            gdb.execute(command, to_string=True)
            if pending is not None:
                if selection is None or pending == 'result' and entry is None:
                    # The client is held at its final send. Startup copyins do
                    # not spend the selected request's finite event budget.
                    continue
                result['events'] += 1
                if result['events'] > config['max_events']:
                    result['outcome'] = 'event-bound'
                    continue
                if not same_identity(identity(), config['server']):
                    raise ValueError('server lifetime changed')
                if selection is None:
                    result['rejections'] += 1
                    continue
                rr, regs = reader(), registers()
                if pending == 'entry':
                    candidate = entry_snapshot(rr, regs, sites, selection, current(rr),
                                               fixture=auth['kind'] == 'authored-host-fixture')
                    if candidate is not None:
                        if entry is not None:
                            raise ValueError('ambiguous overlapping selected request')
                        entry = candidate
                    else:
                        result['rejections'] += 1
                elif entry is not None and regs['server_tid'] == entry['server_tid'] and regs['rbp'] == entry['copyin_frame']:
                    result['snapshot'] = result_snapshot(rr, regs, entry, lambda: current(rr))
                    result['outcome'] = 'snapshot'
                    if 'kernel_bridge' in config:
                        from tools.bootstrap_launchd_kernel_bridge import hold
                        hold(config, result, reader, registers, current)
                budget = result.setdefault('reads', dict(max_calls_per_event=0, max_bytes_per_event=0,
                                                        total_calls=0, total_bytes=0))
                budget.update(max_calls_per_event=max(budget['max_calls_per_event'], rr.reads),
                              max_bytes_per_event=max(budget['max_bytes_per_event'], rr.bytes),
                              total_calls=budget['total_calls']+rr.reads,
                              total_bytes=budget['total_bytes']+rr.bytes)
            elif last_signal == 'SIGTRAP':
                result['traps'].append(int(gdb.parse_and_eval('$pc')))
                if len(result['traps']) > config['max_events']:
                    result['outcome'] = 'event-bound'
                resume = 'signal SIGTRAP'
            elif last_signal in ('SIGSEGV', 'SIGBUS', 'SIGILL', 'SIGABRT'):
                result.update(outcome='fault', fault=last_signal)
        if result['outcome'] == 'observing':
            result['outcome'] = 'exited'
    except KeyboardInterrupt:
        result['outcome'] = 'interrupted'
    except Exception as error:
        result.update(outcome='observer-error', error=repr(error))
    finally:
        # We have stopped observing. The supervisor can race this cooperative
        # shutdown with SIGINT; a second interrupt must not abort GDB after it
        # has detached. This affects only our debugger, never the inferior's
        # signal disposition. The supervisor's forced-kill bound still applies.
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        done.set()
        for bp in breaks:
            if bp.is_valid():
                bp.delete()
        if connected:
            gdb.events.stop.disconnect(stopped)
        try:
            if gdb.selected_inferior().pid:
                if last_signal in ('SIGTRAP', 'SIGSEGV', 'SIGBUS', 'SIGILL', 'SIGABRT'):
                    gdb.execute('handle '+last_signal+' stop print pass', to_string=True)
                result['detach'] = gdb.execute('detach', to_string=True)
            else:
                result['detach'] = 'inferior-exited'
        except gdb.error as error:
            result['detach'] = 'failed: '+str(error)
        result.update(elapsed_seconds=time.monotonic()-started, authentication=auth,
                      deadline=config['deadline'])
        print('XSIM_DESTINATION_RESULT '+json.dumps(result), flush=True)


def run_observer(config, output, debugger='gdb'):
    """Explicit attach only; existing qualified debugger supervisor and receipts."""
    if time.monotonic() >= config['deadline']:
        raise ValueError('deadline expired before attach')
    debugger = shutil.which(debugger)
    if debugger is None:
        raise ValueError('debugger unavailable')
    output = Path(output)
    output.mkdir(exist_ok=False)
    (output/'configuration.json').write_text(json.dumps(config, indent=2)+'\n')
    script = render(config)
    with tempfile.TemporaryDirectory(prefix='startup-destination-observer-') as temporary:
        script_path = Path(temporary)/'observer.gdb'
        script_path.write_text(script)
        argv = [debugger, '-nx', '-q', '-batch', '-iex', 'set non-stop off',
                '-iex', 'add-auto-load-safe-path /usr/lib/x86_64-linux-gnu/libthread_db.so.1',
                config['authentication']['image'],
                '-p', str(config['server']['pid']), '-x', str(script_path)]
        record = controlled_debugger(argv, config['stop_path'], max(.1, config['deadline']-time.monotonic()),
                                     output/'stdout', output/'stderr')
    record.update(source_pins=config['source_pins'], script_sha256=hashlib.sha256(script.encode()).hexdigest(),
                  stdout_sha256=sha(output/'stdout'), stderr_sha256=sha(output/'stderr'),
                  debugger_sha256=sha(debugger))
    thread_db = Path('/usr/lib/x86_64-linux-gnu/libthread_db.so.1')
    if thread_db.exists():
        record['thread_db_sha256'] = sha(thread_db)
    rows = [json.loads(s.split(' ', 1)[1]) for s in (output/'stdout').read_text().splitlines()
            if s.startswith('XSIM_DESTINATION_RESULT ')]
    try:
        record['lifetime_after'] = thread_identity(config['server']['pid'], config['server']['tid'])
        if not same_identity(record['lifetime_after'], config['server']):
            raise ValueError('server lifetime changed during detach verification')
        record['tracers'] = [int(next(s.split()[1] for s in p.read_text().splitlines()
                                     if s.startswith('TracerPid:')))
                             for p in (Path('/proc')/str(config['server']['pid'])/'task').glob('*/status')]
        record['detach_verified'] = bool(record['tracers']) and not any(record['tracers'])
    except FileNotFoundError:
        record['detach_verified'] = False
        record['detach_unproved'] = 'process/thread exited before independent check'
    except ValueError as error:
        record.update(detach_verified=False, detach_unproved=str(error))
    (output/'command.json').write_text(json.dumps(record, indent=2)+'\n')
    if len(rows) != 1:
        raise RuntimeError('missing/ambiguous observer result; see '+str(output))
    (output/'result.json').write_text(json.dumps(rows[0], indent=2)+'\n')
    if record['exit_code'] or not record['detach_verified'] or 'forced-kill' in record['end_reason']:
        raise RuntimeError('debugger completion/detach unproved; see '+str(output))
    return rows[0], record
