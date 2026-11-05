#!/usr/bin/env python3
"""One stopped launchd table read; no discovery, controller, or delivery claim.

Integration API: configuration(witness, witness_sha256, selection_sha256,
launchd, image_paths, deadline), then observe(config, session, validate_kernel).
render(config, bridge_module) uses GDBSession and bridge_module.validate_kernel.
The bridge MUST synchronously re-read the retained kernel destination AND the
launchd space/name entry before and after this read, while the same server stop
and reference remain held. Returning cached witness data violates the contract.
This module validates/echoes those external attestations; it cannot produce them.
Endpoint identity/state is exported only after that join and verified detach.
scan.read_complete describes structural traversal, not authenticated identity
or the legacy watched-demand complete/matched gate.

Layouts: bootstrap-launchd-terminal-static-20261105-r1 exact original assembly:
3a16e/3a445/3a77f/3b0db (table), 28bcc (domains/jobs/endpoints), 3be0b/3c2b2
(wrapper/demand), 3c8b8 (callback). libxpc 1b8a3 -> 5689 -> object_getClass;
original libobjc 40ab returns [object] for ordinary positive pointers. Tagged
objects are unsupported. XNU osfmk/ipc/ipc_port.h:445-462 makes receiver access
state-dependent; a numeric name alone never joins a kernel object.
"""

import copy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import struct
import time

from tools.observe_bootstrap_startup_container import (
    IDENTITY, Memory, same_identity, select_image_anchor, thread_identity,
)
from tools.observer_mapped_image import checked_image_site


LAUNCHD_SHA = '8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3'
XPC_SHA = 'e039e79b5d2ab833472a0c0b091117b83c8ce30104e83dc2e3d17dbbe4d3a313'
OBJC_SHA = 'c1c0662cdb94b7570aa4cc61d5b71941869cde3945374c28fed62d44f4134a7c'
PROVIDER_SHA = '270792d13b1e06c0563ed63b885240b73708369b33d9d65d50ac08a278bf2b3e'
SERVER_SHA = '99d0e2e48cbc35a1257d6a7c4e557799c208aa4057a8326a27a323471cfa46d7'
GLOBALS = dict(main=0x10005fd38, table=0x10005f9f0, root=0x10005f850,
               xpc_class=0x4b410, class_slot=0x44088, get_class_slot=0x44b08)
SITES = dict(launchd=[0x10003a16e, 0x10003a445, 0x10003a77f, 0x10003b0db,
                      0x100028bcc, 0x10003be0b, 0x10003c2b2, 0x10003c8b8],
             xpc=[0x1b8a3, 0x5689, 0x366da], objc=[0x40ab])
PINS = dict(launchd=LAUNCHD_SHA, xpc=XPC_SHA, objc=OBJC_SHA)
LIMITS = dict(reads=40000, bytes=2*1024*1024, records=2048, domains=256,
              endpoints=4096, jobs=2048, depth=32, string=256)
CAPTURE_SECONDS = 60


def digest(value):
    """Witness hash is canonical JSON UTF-8, sorted keys, compact separators."""
    return hashlib.sha256(json.dumps(value, sort_keys=True,
                                     separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def sha256_string(value):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value) is not None


def positive(value):
    return type(value) is int and 0 < value < 2**63


def identity_valid(value):
    return (isinstance(value, dict) and all(k in value for k in IDENTITY)
            and positive(value['pid']) and positive(value['tid'])
            and all(isinstance(value[k], str) and value[k] for k in IDENTITY[1:]
                    if k != 'tid')
            and value['start'].isdigit() and int(value['start']) > 0
            and value['thread_start'].isdigit() and int(value['thread_start']) > 0)


def validate(config):
    w = config['witness']
    now = time.monotonic()
    if (w['schema'] != 'launchd-terminal-witness-v1'
            or not sha256_string(config['witness_sha256'])
            or digest(w) != config['witness_sha256']
            or not sha256_string(config['selection_sha256'])
            or w['selection_sha256'] != config['selection_sha256']
            or not identity_valid(config['launchd']) or not identity_valid(w['server'])
            or w['launchd'] != config['launchd']
            or type(w['sequence']) is not int or w['sequence'] < 0
            or not isinstance(w['nonce'], str) or not 16 <= len(w['nonce']) <= 128
            or not math.isfinite(config['deadline']) or w['deadline'] != config['deadline']
            or not 0 < config['deadline']-now <= CAPTURE_SECONDS
            or not 0 <= now-w['created_monotonic'] <= CAPTURE_SECONDS
            or w['created_monotonic'] >= config['deadline']):
        raise ValueError('witness/selection/lifetime/freshness mismatch')
    t = w['terminal']
    if (set(t) != {'object', 'space', 'name', 'task', 'process', 'io_bits', 'refs'}
            or not all(positive(t[k]) for k in ('object', 'space', 'task', 'process', 'refs'))
            or type(t['name']) is not int or not 0 < t['name'] < 0xfffffffe
            or t['io_bits'] != 0x80000000):
        raise ValueError('terminal must be an active ordinary in-space port')
    owner, retained = w['owner'], w['retained']
    if (set(owner) != {'space_bits', 'active', 'ipc_active', 'audit', 'task_space',
                       'dtape_task', 'process_dtask', 'namespace_pid', 'saved_pid',
                       'eternal_id', 'process_eternal_id'}
            or type(owner['space_bits']) is not int or not 0 <= owner['space_bits'] < 0x40000000
            or owner['active'] != 1 or owner['ipc_active'] != 1
            or owner['task_space'] != t['space'] or not positive(owner['dtape_task'])
            or owner['dtape_task'] != owner['process_dtask']
            or not positive(owner['namespace_pid']) or owner['saved_pid'] != owner['namespace_pid']
            or not positive(owner['eternal_id']) or owner['eternal_id'] != owner['process_eternal_id']
            or not isinstance(owner['audit'], list) or len(owner['audit']) != 8
            or any(type(v) is not int or not 0 <= v <= 0xffffffff for v in owner['audit'])
            or owner['audit'][5] != owner['namespace_pid']
            or set(retained) != {'root_object', 'terminal_object', 'chain_sha256'}
            or not positive(retained['root_object']) or retained['terminal_object'] != t['object']
            or not sha256_string(retained['chain_sha256'])):
        raise ValueError('reciprocal owner state/retained chain witness mismatch')
    limits = config['limits']
    if set(limits) != set(LIMITS) or any(type(v) is not int or not 0 < v <= LIMITS[k]
                                       for k, v in limits.items()):
        raise ValueError('invalid explicit read/traversal limits')
    if not config.get('fixture', False):
        if (w['provider_sha256'] != PROVIDER_SHA or w['server_sha256'] != SERVER_SHA
                or config['globals'] != GLOBALS
                or set(config['images']) != set(PINS)):
            raise ValueError('original layout/provider mismatch')
        for key, pin in PINS.items():
            if config['images'][key]['sha256'] != pin or config['sites'][key] != SITES[key]:
                raise ValueError('original image/site mismatch')


def image_spec(path, pin):
    """Read only the authenticated universal image's x86_64 load commands."""
    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != pin or data[:4] != b'\xca\xfe\xba\xbe':
        raise ValueError('original universal image hash/magic mismatch')
    count = struct.unpack_from('>I', data, 4)[0]
    if not 0 < count <= 16:
        raise ValueError('fat architecture bound')
    slices = [struct.unpack_from('>IIIII', data, 8+i*20) for i in range(count)]
    matches = [s for s in slices if s[0] == 0x1000007]
    if len(matches) != 1:
        raise ValueError('missing/ambiguous x86_64 slice')
    _, _, origin, length, _ = matches[0]
    if origin+length > len(data) or data[origin:origin+4] != b'\xcf\xfa\xed\xfe':
        raise ValueError('invalid Mach-O slice')
    ncmds, sizeofcmds = struct.unpack_from('<II', data, origin+16)
    at, end, segments = origin+32, origin+32+sizeofcmds, []
    if ncmds > 1024 or end > origin+length:
        raise ValueError('Mach-O command bound')
    for _ in range(ncmds):
        cmd, size = struct.unpack_from('<II', data, at)
        if size < 8 or at+size > end:
            raise ValueError('invalid load command')
        if cmd == 0x19:
            if size < 72:
                raise ValueError('short segment')
            vm, vmsize, offset, filesz, _, protection = struct.unpack_from('<QQQQII', data, at+24)
            if filesz:
                segments.append(dict(vm=vm, size=vmsize, file_offset=origin+offset,
                                     file_size=filesz, executable=bool(protection & 4)))
        at += size
    executable = [dict(vm=s['vm'], file_offset=s['file_offset'], size=s['file_size'])
                  for s in segments if s['executable']]
    text = next(s for s in segments if s['file_offset'] == origin)
    return dict(suffix='/'+Path(path).name, sha256=pin, aliases=[str(path)],
                text_vm=text['vm'], text_file_offset=origin,
                executable_segments=executable, segments=segments)


def configuration(witness, witness_sha256, selection_sha256, launchd, image_paths,
                  deadline, *, limits=None):
    config = dict(witness=copy.deepcopy(witness), witness_sha256=witness_sha256,
                  selection_sha256=selection_sha256, launchd=copy.deepcopy(launchd),
                  deadline=deadline, globals=GLOBALS.copy(), sites=copy.deepcopy(SITES),
                  images={k: image_spec(image_paths[k], pin) for k, pin in PINS.items()},
                  limits=dict(LIMITS, **(limits or {})))
    validate(config)
    return config


class Reader:
    """All read bytes are bounded, retained and re-read at the same stop."""
    def __init__(self, read, maps, limits, deadline):
        self.memory = Memory(read, maps)
        self.limits, self.deadline = limits, deadline
        self.rows, self.calls, self.bytes = [], 0, 0
        self.rereads = []

    def check(self):
        if time.monotonic() >= self.deadline:
            raise ValueError('read deadline')

    def raw(self, address, size, label, *, remember=True):
        self.check()
        if self.calls+1 > self.limits['reads'] or self.bytes+size > self.limits['bytes']:
            raise ValueError('read/byte limit')
        self.calls += 1
        self.bytes += size
        row = dict(address=address, size=size, label=label)
        if remember:
            self.rows.append(row)
        else:
            self.rereads.append(row)
        try:
            raw = self.memory.exact(address, size)
            row['hex'] = raw.hex()
            return raw
        except Exception as error:
            row['error'] = str(error)
            raise

    def integer(self, address, size=8, label='field'):
        return int.from_bytes(self.raw(address, size, label), 'little')

    def string(self, address, label):
        data = bytearray()
        for offset in range(self.limits['string']):
            byte = self.raw(address+offset, 1, label)
            if byte == b'\0':
                return dict(address=address, hex=data.hex(), text=data.decode('utf-8', 'replace'))
            data.extend(byte)
        raise ValueError('string limit: '+label)

    def coherent(self):
        errors = []
        for index, row in enumerate(self.rows):
            if 'hex' not in row:
                continue
            count = len(self.rereads)
            try:
                if self.raw(row['address'], row['size'], row['label'], remember=False).hex() != row['hex']:
                    errors.append('changed read: '+row['label'])
            except Exception as error:
                errors.append('coherence: '+str(error))
                break
            finally:
                if len(self.rereads) > count:
                    self.rereads[-1]['initial_read_index'] = index
        return errors


def port_bucket(name):
    value = 5381
    for byte in name.to_bytes(4, 'little'):
        if not byte:
            break
        value = value*33+byte
    return value % 53


def authenticate(config, pid, maps, reader, result):
    anchors, proofs = {}, result.setdefault('image_proofs', [])
    for key, image in config['images'].items():
        facts = {}
        result.setdefault('image_anchors', {})[key] = facts
        anchors[key] = select_image_anchor(maps, image, facts)
        for vm in config['sites'][key]:
            proof = checked_image_site(pid, maps, image['suffix'], anchors[key]['slide']+vm,
                                       image['sha256'],
                                       lambda a, n: reader.raw(a, n, key+' site'),
                                       image.get('aliases', ()))
            proof['vm'], proof['image'] = vm, key
            proofs.append(proof)
            if not config.get('fixture', False):
                actual = image_spec(proof['path'], PINS[key])
                if any(actual[k] != image[k] for k in
                       ('text_vm', 'text_file_offset', 'executable_segments', 'segments')):
                    raise ValueError('configured image layout differs from original load commands')
    g = config['globals']
    addresses = {k: anchors['launchd' if k in ('main', 'table', 'root') else 'xpc']['slide']+v
                 for k, v in g.items()}
    for key, length in (('main', 4), ('table', 53*8), ('root', 8),
                        ('xpc_class', 8), ('class_slot', 8), ('get_class_slot', 8)):
        image_key = 'launchd' if key in ('main', 'table', 'root') else 'xpc'
        image, anchor = config['images'][image_key], anchors[image_key]
        address = addresses[key]
        rows = [line.split(maxsplit=5) for line in maps.splitlines()]
        matching = [r for r in rows if len(r) == 6 and
                    int(r[0].split('-')[0], 16) <= address and
                    address+length <= int(r[0].split('-')[1], 16) and 'r' in r[1]]
        if len(matching) != 1:
            raise ValueError('global mapping missing/ambiguous: '+key)
        row = matching[0]
        vm = address-anchor['slide']
        segments = [s for s in image['segments'] if s['vm'] <= vm and
                    vm+length <= s['vm']+s['file_size']]
        if (row[3] != anchor['device'] or int(row[4]) != anchor['inode']
                or not row[5].endswith(image['suffix']) or len(segments) != 1
                or segments[0]['executable']
                or int(row[2], 16)+address-int(row[0].split('-')[0], 16) !=
                segments[0]['file_offset']+vm-segments[0]['vm']):
            raise ValueError('global backing/slide mismatch: '+key)
    if reader.integer(addresses['class_slot'], label='libxpc expected type') != addresses['xpc_class']:
        raise ValueError('libxpc type binding mismatch')
    if reader.integer(addresses['get_class_slot'], label='libxpc object_getClass binding') != (
            anchors['objc']['slide']+config['sites']['objc'][0]):
        raise ValueError('libxpc object_getClass binding mismatch')
    return addresses


def scan(reader, addresses, target, limits, out):
    reasons = out['stop_reasons']
    main = reader.integer(addresses['main'], 4, 'main server name')
    out['main_name'] = main
    heads = struct.unpack('<53Q', reader.raw(addresses['table'], 53*8, 'table heads'))
    seen = set()
    for bucket, head in enumerate(heads):
        previous = addresses['table']+bucket*8
        while head:
            if head in seen:
                reasons.append('table cycle/duplicate record'); break
            if len(seen) >= limits['records']:
                reasons.append('table record limit'); break
            seen.add(head)
            row = dict(address=head, bucket=bucket)
            out['table'].append(row)
            try:
                raw = reader.raw(head, 0x30, 'table record')
                nxt, prev, name, dispatch, context = struct.unpack_from('<QQI4xQQ', raw)
                row.update(next=nxt, previous=prev, name=name, dispatch=dispatch,
                           context=context, kind=raw[0x28])
                if prev != previous or port_bucket(name) != bucket:
                    reasons.append('table linkage/hash mismatch')
                if name == target:
                    out['candidates'].append(dict(source='table', **row))
                previous, head = head, nxt
            except Exception as error:
                row['error'] = str(error); reasons.append('table: '+str(error)); break

    domain_seen, job_seen, endpoint_cache, members = set(), set(), {}, set()

    def endpoint(address, domain, source):
        membership = (address, domain, 'bucket' if source.startswith('bucket:') else source)
        if membership in members:
            raise ValueError('duplicate endpoint membership')
        members.add(membership)
        occurrence = dict(address=address, domain=domain, source=source)
        out['endpoints'].append(occurrence)
        current, alias_seen, chain = address, set(), []
        for _ in range(limits['depth']):
            if current in alias_seen:
                raise ValueError('endpoint alias cycle')
            alias_seen.add(current)
            if current not in endpoint_cache:
                if len(endpoint_cache) >= limits['endpoints']:
                    raise ValueError('endpoint limit')
                fields = dict(address=current)
                endpoint_cache[current] = fields
                for name, offset, size in (('alias', 0x48, 8), ('owner', 0x60, 8),
                        ('wrapper', 0x68, 8), ('demand_source', 0x80, 8),
                        ('callback', 0x90, 8), ('callback_context', 0x98, 8), ('flags', 0xa0, 2)):
                    fields[name] = reader.integer(current+offset, size, 'endpoint '+name)
                fields['name'] = reader.string(current+0xa8, 'endpoint name')
            fields = endpoint_cache[current]
            chain.append(copy.deepcopy(fields))
            occurrence['alias_chain'] = chain
            if fields['alias']:
                current = fields['alias']; continue
            occurrence['canonical'] = current
            wrapper = fields['wrapper']
            if wrapper:
                # object_getClass's positive ordinary-pointer branch is [object].
                if not positive(wrapper):
                    raise ValueError('unsupported tagged/invalid wrapper')
                typ = reader.integer(wrapper, label='wrapper class')
                name = reader.integer(wrapper+0x18, 4, 'wrapper name')
                occurrence.update(wrapper=wrapper, wrapper_class=typ, port_name=name)
                if typ != addresses['xpc_class']:
                    raise ValueError('wrong wrapper type')
                if not 0 < name < 0xfffffffe:
                    raise ValueError('invalid wrapper port name')
                if name == target:
                    out['candidates'].append(dict(source='endpoint', **{k: v for k, v in
                        occurrence.items() if k != 'source'}))
            return
        raise ValueError('alias depth limit')

    def linked(head, offset, kind, visit):
        local = set()
        while head:
            if head in local:
                raise ValueError(kind+' cycle')
            local.add(head)
            visit(head)
            head = reader.integer(head+offset, label=kind+' next')

    def domain(address, depth):
        if address in domain_seen:
            raise ValueError('domain cycle/duplicate')
        if depth >= limits['depth'] or len(domain_seen) >= limits['domains']:
            raise ValueError('domain depth/count limit')
        domain_seen.add(address)
        row = dict(address=address, name=reader.string(address+0x3e8, 'domain name'))
        out['domains'].append(row)
        buckets = struct.unpack('<31Q', reader.raw(address+0x2b8, 31*8, 'endpoint buckets'))
        for i, head in enumerate(buckets):
            linked(head, 0x20, 'endpoint', lambda a: endpoint(a, address, 'bucket:'+str(i)))
        jobs = struct.unpack('<23Q', reader.raw(address+0x148, 23*8, 'job buckets'))
        def job(a):
            if a in job_seen:
                raise ValueError('job duplicate')
            if len(job_seen) >= limits['jobs']:
                raise ValueError('job count limit')
            job_seen.add(a)
            out['jobs'].append(dict(address=a, domain=address))
            linked(reader.integer(a+0xb8, label='job endpoints'), 0x10, 'job endpoint',
                   lambda e: endpoint(e, address, 'job:'+str(a)))
        for head in jobs:
            linked(head, 0x78, 'job', job)
        child = reader.integer(address+0x138, label='child domain')
        linked(child, 0x10, 'child domain', lambda a: domain(a, depth+1))
    try:
        root = reader.integer(addresses['root'], label='root domain')
        if not root:
            raise ValueError('root domain absent')
        domain(root, 0)
    except Exception as error:
        reasons.append('domain/endpoint: '+str(error))
    out['canonical_endpoints'] = list(endpoint_cache.values())
    tables = [r for r in out['candidates'] if r['source'] == 'table']
    services = [r for r in out['candidates'] if r['source'] == 'endpoint']
    role = None
    if len(tables) > 1:
        reasons.append('duplicate/conflicting table matches')
    if tables and services:
        reasons.append('conflicting table and endpoint matches')
    if len(tables) == 1 and not services:
        row = tables[0]
        if row['kind'] != 0 or not row['dispatch']:
            reasons.append('unsupported table kind/dispatch')
        elif row['name'] == main and row['context'] == 0:
            role = dict(kind='main-server', record=row['address'])
        elif row['name'] == main:
            reasons.append('main server has conflicting context')
        elif row['context'] in domain_seen:
            role = dict(kind='domain-server', record=row['address'], domain=row['context'])
        elif row['context'] == 0:
            role = dict(kind='server-table', record=row['address'])
        else:
            reasons.append('table context not a traversed domain')
    canonical = {r['canonical'] for r in services}
    if len(canonical) > 1:
        reasons.append('conflicting service matches')
    # Semantic demand eligibility must not make a complete traversal unreadable.
    # Any structural/identity conflict still prevents identity promotion.
    out['read_complete'] = not reasons
    if len(canonical) == 1 and not tables:
        endpoint_row = endpoint_cache[next(iter(canonical))]
        if (not endpoint_row['owner'] or not endpoint_row['callback'] or not endpoint_row['demand_source']
                or endpoint_row['flags'] & 0x402 != 2):
            if not endpoint_row['owner'] or not endpoint_row['callback']:
                reasons.append('endpoint owner/callback missing')
            elif endpoint_row['flags'] & 0x400:
                reasons.append('endpoint is non-launching')
            elif not endpoint_row['flags'] & 2:
                reasons.append('endpoint is not watched')
            else:
                reasons.append('watched endpoint has no receive-demand source')
        else:
            reader.memory.mapping(endpoint_row['callback'], 1, 'x')
            role = dict(kind='service-demand', endpoint=endpoint_row['address'])
    if role is None and not reasons:
        reasons.append('no supported match')
    out['role'] = role
    out['complete'] = not reasons
    return out


def kernel_attestation(config, state, phase, callback, result):
    start = time.monotonic()
    receipt = callback(phase, copy.deepcopy(config['witness']), config['witness_sha256'],
                       config['selection_sha256'], copy.deepcopy(state))
    result['kernel_'+phase+'_candidate'] = copy.deepcopy(receipt)
    w = config['witness']
    expected = dict(schema='launchd-terminal-attestation-v1', phase=phase,
                    witness_sha256=config['witness_sha256'], selection_sha256=config['selection_sha256'],
                    nonce=w['nonce'], sequence=w['sequence'], server=w['server'],
                    launchd=w['launchd'], terminal=w['terminal'], owner=w['owner'],
                    retained=w['retained'], deadline=config['deadline'],
                    server_stopped=True, reference_retained=True,
                    launchd_state_sha256=digest(state),
                    entry=dict(space=w['terminal']['space'], name=w['terminal']['name'],
                               object=w['terminal']['object'], receive_right=True))
    if (not isinstance(receipt, dict) or any(receipt.get(k) != v for k, v in expected.items())
            or type(receipt.get('checked_monotonic')) not in (int, float)
            or not start <= receipt['checked_monotonic'] <= time.monotonic() < config['deadline']):
        raise ValueError(phase+' kernel witness/entry/lifetime/state attestation mismatch')
    return receipt


def observe(config, session, validate_kernel):
    """Always release our stop, including refusal. Callback reads kernel, not us.

    Session API: pause(lifetime, deadline), state(lifetime), maps(), read(a,n),
    close(lifetime). state includes every stopped thread birth and maps digest.
    Implementations must own their attach; GDBSession is the production backend.
    """
    result = dict(schema='launchd-port-observation-v1', outcome='unproved', role=None,
                  endpoint_identity=None, endpoint_state=None,
                  witness=copy.deepcopy(config.get('witness')),
                  witness_sha256=config.get('witness_sha256'),
                  selection_sha256=config.get('selection_sha256'), stop_reasons=[],
                  kernel_proof_source='external synchronous bridge; not user-memory reads')
    reader = state = None
    read_verified = False
    paused = False
    started = time.monotonic()
    try:
        validate(config)
        if not callable(validate_kernel):
            raise ValueError('live pre/post kernel validator required')
        session.pause(config['launchd'], config['deadline'])
        paused = True
        state = session.state(config['launchd'])
        if state.get('all_stopped') is not True or state.get('lifetime') != config['launchd']:
            raise ValueError('session did not attest the selected stopped lifetime')
        result['state_before'] = state
        result['kernel_before'] = kernel_attestation(config, state, 'before', validate_kernel, result)
        maps = session.maps()
        if hashlib.sha256(maps.encode()).hexdigest() != state['maps_sha256']:
            raise ValueError('maps changed after stop')
        reader = Reader(session.read, maps, config['limits'], config['deadline'])
        addresses = authenticate(config, config['launchd']['pid'], maps, reader, result)
        result['addresses'] = addresses
        result['scan'] = dict(table=[], domains=[], endpoints=[], jobs=[], candidates=[],
                              read_complete=False, stop_reasons=[])
        scan(reader, addresses, config['witness']['terminal']['name'], config['limits'], result['scan'])
        result['stop_reasons'].extend(reader.coherent())
        reader.check()
        read_verified = not result['stop_reasons'] and result['scan']['read_complete']
        if not result['stop_reasons'] and result['scan']['complete']:
            result.update(outcome='matched', role=result['scan']['role'])
    except (Exception, KeyboardInterrupt) as error:
        result['stop_reasons'].append(str(error))
    finally:
        if 'scan' in result:
            result['stop_reasons'].extend(result['scan']['stop_reasons'])
        if paused and state is not None and 'kernel_before' in result:
            try:
                after = session.state(config['launchd'])
                result['state_after'] = after
                if state != after:
                    raise ValueError('stopped process/thread/mapping state changed')
                result['kernel_after'] = kernel_attestation(config, after, 'after', validate_kernel, result)
            except (Exception, KeyboardInterrupt) as error:
                result['stop_reasons'].append(str(error))
        if reader:
            result['reads'] = reader.rows
            result['coherence_reads'] = reader.rereads
            result['read_budget'] = dict(calls=reader.calls, bytes=reader.bytes, limits=reader.limits)
        try:
            result['detach'] = session.close(config['launchd'])
            if result['detach'].get('verified') is not True:
                raise ValueError('detach not independently verified')
        except Exception as error:
            result['stop_reasons'].append('detach: '+str(error))
        if result['stop_reasons']:
            result.update(outcome='unproved', role=None)
        if (read_verified and 'kernel_after' in result
                and result.get('detach', {}).get('verified') is True):
            services = [r for r in result['scan']['candidates'] if r['source'] == 'endpoint']
            if services and not any(r['source'] == 'table' for r in result['scan']['candidates']):
                # read_complete already excludes conflicting canonical matches.
                candidate = services[0]
                endpoint = candidate['alias_chain'][-1]
                result['endpoint_identity'] = dict(endpoint=endpoint['address'],
                    wrapper=candidate['wrapper'], wrapper_class=candidate['wrapper_class'],
                    port_name=candidate['port_name'], name=copy.deepcopy(endpoint['name']))
                flags = endpoint['flags']
                result['endpoint_state'] = dict(flags=flags, demand_source=endpoint['demand_source'],
                    active=bool(flags & 1), watching=bool(flags & 2),
                    needs_activation=bool(flags & 0x200), non_launching=bool(flags & 0x400),
                    source_present=bool(endpoint['demand_source']))
        result['elapsed_seconds'] = time.monotonic()-started
    return result


class GDBSession:
    """All-stop reader with automatic ELF symbol loading disabled.

    No requested breakpoints, calls or writes. Native GDB can still clear
    x86 debug registers during detach despite may-write-registers being off;
    this backend is not qualified for a strict no-register-write contract.
    """
    def __init__(self):
        import gdb
        self.gdb, self.owned = gdb, False

    def pause(self, lifetime, deadline):
        if self.gdb.selected_inferior().pid:
            raise ValueError('refuse pre-attached inferior')
        if not same_identity(thread_identity(lifetime['pid'], lifetime['tid']), lifetime):
            raise ValueError('launchd lifetime changed before attach')
        if time.monotonic() >= deadline:
            raise ValueError('attach deadline')
        self.gdb.execute('set non-stop off', to_string=True)
        self.gdb.execute('set may-call-functions off', to_string=True)
        self.gdb.execute('set may-write-memory off', to_string=True)
        self.gdb.execute('set may-write-registers off', to_string=True)
        self.gdb.execute('set may-insert-breakpoints off', to_string=True)
        # This reader authenticates mapped images itself and needs no symbols.
        # Prevent attach's SVR4 loader rendezvous from creating an internal
        # breakpoint (may-insert-breakpoints alone still makes attach fail).
        self.gdb.execute('set auto-load off', to_string=True)
        self.gdb.execute('set auto-solib-add off', to_string=True)
        self.gdb.execute('set sysroot /dev/null', to_string=True)
        self.gdb.execute('file', to_string=True)
        self.owned = True
        self.gdb.execute('attach %d' % lifetime['pid'], to_string=True)

    def maps(self):
        path = Path('/proc')/str(self.gdb.selected_inferior().pid)/'maps'
        with path.open() as stream:
            text = stream.read(4*1024*1024+1)
        if len(text) > 4*1024*1024:
            raise ValueError('maps bound')
        return text

    def read(self, address, size):
        return bytes(self.gdb.selected_inferior().read_memory(address, size))

    def state(self, lifetime):
        if (self.gdb.selected_inferior().pid != lifetime['pid']
                or not same_identity(thread_identity(lifetime['pid'], lifetime['tid']), lifetime)):
            raise ValueError('launchd lifetime changed at stop')
        threads = []
        for path in sorted((Path('/proc')/str(lifetime['pid'])/'task').iterdir()):
            identity = thread_identity(lifetime['pid'], int(path.name))
            fields = dict(line.split(':', 1) for line in (path/'status').read_text().splitlines() if ':' in line)
            if fields['State'].strip()[0] not in ('t', 'T') or int(fields['TracerPid']) != os.getpid():
                raise ValueError('not all launchd threads stopped by this debugger')
            threads.append(identity)
        if not threads or len(threads) > 4096:
            raise ValueError('stopped thread count bound')
        if {r['tid'] for r in threads} != {t.ptid[1] for t in self.gdb.selected_inferior().threads()}:
            raise ValueError('GDB/proc stopped thread set differs')
        return dict(lifetime=lifetime, threads=threads, all_stopped=True,
                    maps_sha256=hashlib.sha256(self.maps().encode()).hexdigest())

    def close(self, lifetime):
        if not self.owned:
            return dict(verified=True, action='no owned attach')
        import signal
        # A supervisor interrupt must not abort cooperative detach.
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        text = ''
        if self.gdb.selected_inferior().pid:
            text = self.gdb.execute('detach', to_string=True)
        if not same_identity(thread_identity(lifetime['pid'], lifetime['tid']), lifetime):
            raise ValueError('lifetime changed during detach')
        tracers = [int(next(s.split()[1] for s in p.read_text().splitlines()
                            if s.startswith('TracerPid:')))
                   for p in (Path('/proc')/str(lifetime['pid'])/'task').glob('*/status')]
        return dict(verified=bool(tracers) and not any(tracers), tracers=tracers, output=text)


def render(config, bridge_module, source_root=None):
    """Bridge implements only the documented synchronous kernel check contract.

    Caller supplies outer debugger timeout/interrupt supervision (existing
    controlled_debugger), qualification and lifecycle; none is launched here.
    """
    if not re.fullmatch(r'[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*', bridge_module):
        raise ValueError('bridge must be an importable module name')
    root = str(source_root or Path(__file__).resolve().parents[1])
    return ('set pagination off\nset confirm off\nset auto-load off\n'
            'set may-call-functions off\nset may-write-memory off\nset may-write-registers off\n'
            'set may-insert-breakpoints off\n'
            'handle SIG35 SIGCHLD nostop noprint pass\n'
            'handle SIGTRAP SIGSEGV SIGBUS SIGILL SIGABRT stop print pass\npython\n'
            'import sys,json,signal\nsys.path.insert(0,'+repr(root)+')\n'
            'from tools.observe_bootstrap_launchd_port import observe,GDBSession\n'
            'from '+bridge_module+' import validate_kernel\n'
            'print("XSIM_LAUNCHD_PORT "+json.dumps(observe('+repr(config)+',GDBSession(),validate_kernel)),flush=True)\n'
            'end\n')
