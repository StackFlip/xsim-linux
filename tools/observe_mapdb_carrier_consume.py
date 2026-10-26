#!/usr/bin/env python3
"""Read-only, post-mapping hardware observer for one fresh carrier event.

Four per-thread hardware slots follow public upper entry/actual return, lower
collect output, and original libdispatch callback. A selected callback switches
that thread to its actual return, kevent drain and paired client RPC sites.
No Apple code/data/general-register writes or inferior calls are used.
"""
import argparse
import ctypes
import errno
import json
import os
import re
from pathlib import Path
import signal
import struct
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.bootstrap_mapdb_carrier_consume import SITES, DISPATCH_SHA, COMPOSITION_SHA, events_qos, selected, disassembly_table, control
from tools import observe_mapdb_carrier_receive as lower
startup = lower.startup
save, sha256 = lower.save, lower.sha256


def follow_call(target, kind, tables):
    """Trace table-backed handlers; pair imported and service-launch calls."""
    if target['image'] == 'parent' and target['vm_address'] == 0x1000199d6:
        return False
    return (target['vm_address'] in tables.get(target['image'], {}) and
            (target['image'] == 'parent' or kind == 'indirect-call' or
             target['vm_address'] in (0x1595, 0x5488, 0x1b3a3, 0x1b3ab, 0x1b3b3, 0x1b3bb)))


def validate(config):
    startup.validate(dict(config, qualification_only=True, wrapper_images={}))
    if config.get('qualification_only'):
        return
    pins = dict(lower.PINS, dispatch=DISPATCH_SHA)
    if (config['phases'] != [dict(name='mapped', sites=[dict(name=n, image=i, vm_address=v) for n, i, v in SITES])]
            or set(config['images']) != set(pins)
            or any(config['images'][n]['sha256'] != h for n, h in pins.items())
            or config['provider_snapshot_sha256'] != COMPOSITION_SHA
            or not config.get('fresh_join_evidence') or not 0 < config['receive_name'] <= 0xffffffff
            or config.get('record_limit', 8192) != 8192):
        raise ValueError('production mapped observer pins/join/record bound mismatch')


class Observer(lower.Observer):
    def __init__(self, config, output, seconds):
        super().__init__(config, output, seconds)
        self.thread_sites, self.upper, self.collects, self.focus = {}, {}, {}, {}
        self.rows = 0
        self.focus_deadline = None
        self.switching = False
        self.limit = config.get('record_limit', 8192)
        self.capture.maximum = self.limit
        self.counts = {}
        self.suppressed_rpcs = {}
        self.sites = config['phases'][0]['sites']
        self.entry_sites = list(self.sites)
        self.routes, self.source = {}, None
        self.route_tables = {}
        self.selected_calls = set()
        for name, item in config.get('route_tables', {}).items():
            path = Path(item['path'])
            if sha256(path) != item['sha256']:
                raise ValueError('exact disassembly table hash mismatch')
            self.route_tables[name] = disassembly_table(path.read_text())
        self.phase = -1

    def row(self, kind, **fields):
        if self.rows >= self.limit:
            raise ValueError('consume observation record cap; subsequent rows censored')
        self.rows += 1
        with (self.output / 'consume.jsonl').open('a') as stream:
            stream.write(json.dumps(dict(kind=kind, monotonic_ns=time.monotonic_ns(), unix_ns=time.time_ns(), **fields)) + '\n')

    def append_capture(self, kind, **fields):
        self.row(kind, **fields)
        if kind == 'rpc-send':
            args = fields['request'].get('arguments', {})
            if self.route_tables and fields['request']['number'] == 38 and args['option'] & 2 and args['rcv_name'] == self.config['receive_name']:
                self.selected_calls.add(fields['call_id'])
        elif kind == 'rpc-recv' and fields.get('call_id') in self.selected_calls:
            self.row('selected-consuming-result', **fields)
            self.record['outcome'] = 'selected-consuming-result-detach'
            raise InterruptedError('decisive selected consuming request/result recorded')

    def program(self, tid, auths):
        super().program(tid, auths)
        self.thread_sites[tid] = auths
        if auths:
            self.current[tid]['actual_sites'] = [dict(name=a['name'] if 'name' in a else a.get('site_name'),
                                                      address=a['address'], vm_address=a['vm_address'], image=a['image']) for a in auths]

    def authentic(self, spec):
        key = (spec['name'], spec['image'], str(spec['vm_address']))
        if key not in self.cached_authentication:
            self.cached_authentication[key] = startup.Observer.authentic(self, spec)
        result = self.cached_authentication[key]
        if self.memory(result['address'], 16).hex() != result['instruction_bytes']:
            raise ValueError('authenticated continuation bytes changed')
        result['name'] = spec['name']
        return result

    def pc_spec(self, pc, name):
        for image, auth in self.record['authenticated_images'].items():
            spec = dict(name=name, image=image, vm_address=pc - auth['slide'], address=pc)
            try:
                return self.authentic(spec)
            except (ValueError, OSError):
                pass
        raise ValueError('dynamic continuation outside authenticated images')

    def replace(self, tid, old, auth):
        sites = self.thread_sites[tid]
        self.close_interval(tid, 'measured per-thread continuation')
        self.program(tid, [auth if s['name'] == old else s for s in sites])

    def word(self, address, size=8):
        return int.from_bytes(self.capture.read(address, size), 'little')

    def array(self, pointer, count):
        if not 0 <= count <= 32:
            raise ValueError('bounded upper event count required')
        return events_qos(self.capture.read(pointer, count * 72)) if count else []

    def focus_on(self, tid, regs, return_pc, origin):
        if tid in self.focus:
            return
        self.focus[tid] = dict(origin=origin, return_pc=return_pc)
        specs = [dict(name='drain', image='dispatch', vm_address=0x2459b),
                 dict(name='rpc-send', image='kernel', vm_address=0x6a830),
                 dict(name='rpc-recv', image='kernel', vm_address=0x6a8dc)]
        if self.config.get('qualification_only'):
            specs = self.config['focus_sites']
        auths = [self.authentic(s) for s in specs] + [self.pc_spec(return_pc, 'continuation-return')]
        self.close_interval(tid, 'selected original continuation')
        self.program(tid, auths)
        self.row('focus', tid=tid, origin=origin, return_pc=return_pc, sites=auths)
        self.focus_deadline = time.monotonic() + (300 if self.route_tables else 8)
        if not self.config.get('qualification_only') or self.config.get('qualification_followup'):
            self.switching = True
            self.stop_all()
            self.sites = [dict(name='rpc-send', image='kernel', vm_address=0x6a830),
                          dict(name='rpc-recv', image='kernel', vm_address=0x6a8dc),
                          dict(name='callback', image='dispatch', vm_address=0x14f41),
                          dict(name='callback-kevent', image='dispatch', vm_address=0x14b57)]
            if self.config.get('qualification_only'):
                self.sites = self.config['global_sites']
            global_auths = [self.authentic(s) for s in self.sites]
            for other in self.threads - {tid}:
                self.close_interval(other, 'selected event all-thread receive observation')
                self.program(other, global_auths)
            self.census('selected-all-thread-receive', require_stopped=True)
            self.row('global-receive-arm', selected_tid=tid, sites=global_auths,
                     pending_upper_calls_censored=list(self.upper), duration_seconds=300 if self.route_tables else 8)
            self.switching = False
            for other in list(self.stopped - {tid}):
                self.resume(other, self.pending_signals.get(other, 0))

    def route_arm(self, tid, pcs):
        # Two route alternatives and two RPC sites fit the four hardware slots.
        auths = [a for a in self.thread_sites[tid] if a['name'] in ('rpc-send', 'rpc-recv')]
        auths += [self.pc_spec(pc, 'route-' + str(i)) for i, pc in enumerate(dict.fromkeys(pcs))]
        if len(auths) > 4:
            raise ValueError('route hardware slot budget')
        self.close_interval(tid, 'selected authentic instruction route')
        self.program(tid, auths)

    def route_instruction(self, pc):
        auth = self.pc_spec(pc, 'route-text')
        instruction = self.route_tables.get(auth['image'], {}).get(auth['vm_address'])
        if not instruction:
            raise ValueError('instruction boundary absent from exact disassembly')
        raw = bytes.fromhex(instruction['raw_hex'])
        if not raw or self.memory(pc, len(raw)) != raw:
            raise ValueError('route instruction differs from authenticated original')
        return auth, instruction, raw

    def begin_route(self, tid, regs, origin):
        self.routes[tid] = dict(origin=origin, steps=0, calls=[], entry_rsp=regs['rsp'],
                                outer_return=self.word(regs['rsp']))
        self.row('route-entry', tid=tid, origin=origin, registers=regs,
                 actual_return=self.word(regs['rsp']))
        self.route_hit(tid, regs)

    def source_snapshot(self, tid, regs, source, unote, provenance):
        # These fields are operands of the pinned merge/wakeup/invoke code.
        # A reciprocal live argument join is required on every separate invoke.
        if self.word(unote + 8) ^ 0xffffffffffffffff != source or self.word(source + 0x58) != unote:
            raise ValueError('current source/unote reciprocal argument join failed')
        self.row('selected-source-state', tid=tid, provenance=provenance, source=source, unote=unote,
                 source_vtable=self.word(source), target_queue=self.word(source + 0x18),
                 queue_state=self.word(source + 0x38), state_flags=self.word(source + 0x50, 4),
                 installed_flags=self.word(source + 0x74, 2), unote_state=self.word(unote + 0x10),
                 unote_flags=self.word(unote + 0x1d, 1), registration_handler=self.word(unote + 0x38),
                 pending_data=self.word(unote + 0x48), event_handler=self.word(unote + 0x28),
                 registers=regs, lifetime_scope='current original argument and reciprocal operands only')

    def selected_global(self, tid):
        self.switching = True
        self.stop_all()
        specs = [dict(name='rpc-send', image='kernel', vm_address=0x6a830),
                 dict(name='rpc-recv', image='kernel', vm_address=0x6a8dc),
                 dict(name='source-invoke', image='dispatch', vm_address=0x18018),
                 dict(name='source-dispose', image='dispatch', vm_address=0x17827)]
        if self.config.get('qualification_only'):
            specs = self.config['source_global_sites']
        self.sites = specs
        auths = [self.authentic(s) for s in specs]
        for other in self.threads - {tid}:
            self.close_interval(other, 'selected source invoke and disposal coverage')
            self.program(other, auths)
        self.census('selected-source-global', require_stopped=True)
        self.row('selected-source-global-arm', selected_tid=tid, sites=auths)
        self.switching = False
        for other in list(self.stopped - {tid}):
            self.resume(other, self.pending_signals.get(other, 0))

    def route_operand(self, assembly, regs):
        operand = assembly.split(None, 1)[1].split(' ##')[0].strip().lstrip('*')
        if re.fullmatch(r'%[a-z0-9]+', operand):
            return regs[operand[1:]], dict(register=operand[1:])
        match = re.fullmatch(r'(-?0x[0-9a-f]+)?\(%([a-z0-9]+)\)', operand)
        if match:
            displacement, base = match.groups()
            address = regs[base] + (int(displacement, 16) if displacement else 0)
            return self.word(address), dict(base_register=base, operand_address=address)
        raise ValueError('unqualified indirect route operand: ' + operand)

    def service_state(self, service):
        label = bytearray()
        for offset in range(256):
            value = self.capture.read(service + 0x480 + offset, 1)
            if value == b'\0':
                break
            label.extend(value)
        else:
            raise ValueError('service label exceeds bounded original layout')
        return dict(service=service, label_hex=label.hex(), label=label.decode(errors='replace'),
                    pid_128=self.word(service + 0x128, 4), pid_3a0=self.word(service + 0x3a0, 4))

    def route_return(self, tid, regs):
        state = self.routes[tid]
        actual = self.word(regs['rsp'])
        if state['calls']:
            pair = state['calls'].pop()
            if actual != pair['pc'] or regs['rsp'] + 8 != pair['rsp']:
                raise ValueError('selected nested return operand mismatch')
            state['paired_return'] = pair
        else:
            self.row('route-outer-return-operand', tid=tid, actual_return=actual, registers=regs)
            state['finish_pc'] = actual
        self.route_arm(tid, [actual])

    def route_hit(self, tid, regs):
        state = self.routes[tid]
        state['steps'] += 1
        if state['steps'] > 512:
            raise ValueError('finite selected route step bound')
        pc = regs['rip']
        expected = state.pop('expected_successors', None)
        if expected is not None:
            if pc not in expected:
                raise ValueError('original branch hit outside armed alternatives')
            self.row('route-branch-outcome', tid=tid, actual_pc=pc, alternatives=expected, registers=regs)
        auth, ins, raw = self.route_instruction(pc)
        vm, image = auth['vm_address'], auth['image']
        self.row('route-site', tid=tid, origin=state['origin'], site=auth,
                 assembly=ins['assembly'], registers=regs)
        if state.get('paired_return'):
            pair = state.pop('paired_return')
            if pc != pair['pc'] or regs['rsp'] != pair['rsp']:
                raise ValueError('selected route actual caller return stack mismatch')
            self.row('route-call-return', tid=tid, entry=pair, registers=regs)
            if pair.get('service'):
                self.row('selected-service-launch-return', tid=tid, entry=pair,
                         result=lower.signed32(regs['rax']), service_state=self.service_state(pair['service']),
                         registers=regs)
        if image == 'dispatch' and vm == 0x19195:
            source, unote = regs['rbx'], regs['r15']
            self.source_snapshot(tid, regs, source, unote, 'original merge produced complemented owner')
            self.source = dict(source=source, unote=unote)
            self.selected_global(tid)
        if image == 'dispatch' and vm in (0x191cd, 0x18d56, 0xc6cf, 0x183da, 0x183ef, 0x18404, 0x18825, 0x18854):
            if self.source:
                self.source_snapshot(tid, regs, self.source['source'], self.source['unote'], 'same selected executing call chain')
        if image == 'dispatch' and vm == 0x18854:
            continuation = regs['rdi']
            self.row('selected-event-continuation', tid=tid, continuation=continuation,
                     raw_hex=self.capture.read(continuation, 0x30).hex(), registers=regs)
        if image == 'parent' and vm == 0x10003c8b8:
            block = regs['rdi']
            captured_source = self.word(block + 0x20)
            if not self.source or captured_source != self.source['source']:
                raise ValueError('selected handler block does not capture current source')
            self.row('selected-parent-handler', tid=tid, block=block, captured_source=captured_source,
                     raw_hex=self.capture.read(block, 0x28).hex(), registers=regs)
        if image == 'parent' and vm == 0x10003c8c5:
            endpoint = regs['rax']
            if not self.source or self.word(endpoint + 0x80) != self.source['source']:
                raise ValueError('selected handler context does not reference current source')
            self.row('selected-parent-endpoint', tid=tid, endpoint=endpoint,
                     callback=self.word(endpoint + 0x90), context=self.word(endpoint + 0x98),
                     raw_hex=self.capture.read(endpoint + 0x68, 0x38).hex(), registers=regs)
        if state.pop('finish_pc', None) == pc:
            self.row('route-completed', tid=tid, origin=state['origin'], registers=regs)
            self.close_interval(tid, 'selected route returned; global invoke/RPC coverage continues')
            self.program(tid, [self.authentic(s) for s in self.sites])
            return
        kind, targets = control(raw, pc)
        next_pc = pc + len(raw)
        if kind == 'branch':
            state['expected_successors'] = targets
            self.row('route-branch-arm', tid=tid, branch_pc=pc, alternatives=targets, registers=regs)
            self.route_arm(tid, targets)
            return
        if kind and kind.startswith('indirect'):
            target, operand = self.route_operand(ins['assembly'], regs)
            targets = [target]
            self.row('route-indirect-operand', tid=tid, site=auth, target=self.pc_spec(target, 'actual-operand-target'),
                     operand=operand, registers=regs)
        if kind in ('call', 'indirect-call'):
            target_auth = self.pc_spec(targets[0], 'route-call-target')
            # Follow the actual event continuation and callout. Other calls
            # retain their actual caller stack/return and the all-thread RPCs.
            # Imported parent calls have authenticated stubs but no instruction
            # table. Pair their actual return while retaining both RPC sites.
            follow = follow_call(target_auth, kind, self.route_tables)
            pair = dict(pc=next_pc, rsp=regs['rsp'], call_pc=pc, target=target_auth, registers=regs)
            if target_auth['image'] == 'parent' and target_auth['vm_address'] == 0x1000199d6:
                pair['service'] = regs['rdi']
                self.row('selected-service-launch-call', tid=tid, service_state=self.service_state(regs['rdi']),
                         reason=regs['rsi'] & 0xffffffff, actual_return=next_pc, registers=regs)
            if follow:
                state['calls'].append(pair)
                self.route_arm(tid, targets)
            else:
                state['paired_return'] = pair
                self.route_arm(tid, [next_pc])
            return
        if kind == 'return':
            self.route_return(tid, regs)
            return
        if kind in ('jump', 'indirect-jump'):
            target_auth = self.pc_spec(targets[0], 'route-jump-target')
            if target_auth['vm_address'] not in self.route_tables.get(target_auth['image'], {}):
                self.row('route-imported-tail-call', tid=tid, target=target_auth, registers=regs)
                self.route_return(tid, regs)
                return
            self.route_arm(tid, targets)
            return
        # Stop at every branch/call/return and the narrow source operand sites.
        milestones = {0x19195, 0x191cd, 0x18d56, 0xc6cf, 0x183da, 0x183ef, 0x18404, 0x18825, 0x18854}
        for _ in range(256):
            a, i, b = self.route_instruction(next_pc)
            k, _ = control(b, next_pc)
            if k or a['image'] == 'dispatch' and a['vm_address'] in milestones:
                self.route_arm(tid, [next_pc])
                return
            if i['assembly'].split()[0] in ('ud2', 'int3', 'syscall'):
                raise ValueError('selected route reached unqualified terminal instruction')
            next_pc += len(b)
        raise ValueError('finite linear route bound')

    def hit(self, name, tid, regs):
        target = self.config['receive_name']
        self.counts[name] = self.counts.get(name, 0) + 1
        if name in ('upper-id', 'upper-qos'):
            if tid in self.upper:
                raise ValueError('nested upper call exceeds observation contract')
            nc, ne = lower.signed32(regs['rdx']), lower.signed32(regs['r8'])
            pc = self.word(regs['rsp'])
            available = self.word(regs['rsp'] + 8)
            call = dict(api=name, tid=tid, registers=regs, caller_pc=pc, rsp=regs['rsp'],
                        queue=regs['rdi'], changes=self.array(regs['rsi'], nc), nchanges=nc,
                        output_pointer=regs['rcx'], capacity=ne, data_pointer=regs['r9'],
                        available_pointer=available, available_before=self.word(available) if available else None,
                        flags=self.word(regs['rsp'] + 16, 4))
            self.upper[tid] = call
            self.row('upper-entry', **call)
            self.replace(tid, name, self.pc_spec(pc, 'upper-return'))
        elif name == 'upper-return':
            call = self.upper.pop(tid)
            if regs['rsp'] != call['rsp'] + 8:
                raise ValueError('upper actual caller stack mismatch')
            result = lower.signed32(regs['rax'])
            events = self.array(call['output_pointer'], result) if result > 0 else []
            if result > call['capacity']:
                raise ValueError('upper output exceeds supplied capacity')
            self.row('upper-return', tid=tid, entry=call, registers=regs, result=result, events=events,
                     darwin_errno=self.read_errno(regs), host_errno='UNKNOWN; no host libc errno read',
                     available_after=self.word(call['available_pointer']) if call['available_pointer'] else None)
            original = next(s for s in self.entry_sites if s['name'] == call['api'])
            self.replace(tid, name, self.authentic(original))
            if selected(events, target):
                # The immediate caller PC itself was hit. Its enclosing callback
                # return is read from the actual frame, without an unote read.
                self.focus_on(tid, regs, self.word(regs['rbp'] + 8), 'synchronous-upper-event')
        elif name == 'lower-after':
            result = lower.signed32(regs['rax'])
            if result == 1:
                event = lower.events64(self.capture.read(regs['rbp'] - 0x90, 48))[0]
                if selected([event], target):
                    self.row('lower-selected', tid=tid, result=result, event=event, registers=regs)
                    self.collects[tid] = dict(output_pointer=regs['r13'], capacity=regs['r15'],
                                              return_pc=self.word(regs['rbp'] + 8))
                    self.replace(tid, name, self.pc_spec(self.collects[tid]['return_pc'], 'collect-return'))
        elif name == 'collect-return':
            call = self.collects.pop(tid)
            result = lower.signed32(regs['rax'])
            self.row('collect-return', tid=tid, call=call, result=result, registers=regs,
                     events=self.array(call['output_pointer'], result) if result > 0 else [])
            self.replace(tid, name, self.authentic(next(s for s in self.entry_sites if s['name'] == 'lower-after')))
        elif name in ('callback', 'callback-kevent'):
            if name == 'callback':
                pointer, count = self.word(regs['rsi']), self.word(regs['rdx'], 4)
                queue = self.word(regs['rdi'])
            else:
                pointer, count = self.word(regs['rdi']), self.word(regs['rsi'], 4)
                queue = None
            events = self.array(pointer, count)
            if selected(events, target):
                self.row('callback-selected', tid=tid, callback=name, queue=queue, pointer=pointer,
                         count=count, events=events, registers=regs)
                self.focus_on(tid, regs, self.word(regs['rsp']), 'original-workloop-callback')
        elif name == 'drain':
            events = self.array(regs['rdi'], 1)
            self.row('dispatch-drain', tid=tid, events=events, registers=regs)
            self.focus[tid]['drain_return'] = self.word(regs['rsp'])
            if self.config.get('qualification_only'):
                auth = self.pc_spec(self.word(regs['rsp']), 'drain-return')
            else:
                auth = self.authentic(dict(name='mach-branch', image='dispatch', vm_address=0x2460f))
            self.replace(tid, name, auth)
        elif name == 'mach-branch':
            self.row('dispatch-mach-branch', tid=tid, registers=regs)
            self.replace(tid, name, self.authentic(dict(name='merge-branch', image='dispatch', vm_address=0x24666)))
        elif name == 'merge-branch':
            self.row('dispatch-merge-branch', tid=tid, registers=regs)
            self.replace(tid, name, self.authentic(dict(name='merge-call', image='dispatch', vm_address=0x26ad3)))
        elif name == 'merge-call':
            # The authenticated original instruction is call *0x30(%r8).
            # Read its actual vtable operand, never an unote owner/context.
            target = self.word(regs['r8'] + 0x30)
            auth = self.pc_spec(target, 'merge-target')
            self.row('dispatch-merge-call', tid=tid, target=auth, registers=regs)
            self.replace(tid, name, auth)
        elif name == 'merge-target':
            self.row('dispatch-merge-target', tid=tid, registers=regs)
            if self.route_tables:
                self.begin_route(tid, regs, 'selected-merge')
            else:
                self.replace(tid, name, self.pc_spec(self.focus[tid]['drain_return'], 'drain-return'))
        elif name == 'qualification-route':
            if not self.config.get('qualification_only'):
                raise ValueError('synthetic route cannot select production')
            self.begin_route(tid, regs, 'synthetic-selected-route')
        elif name.startswith('route-'):
            self.route_hit(tid, regs)
        elif name == 'source-invoke':
            if self.source and regs['rdi'] == self.source['source']:
                self.source_snapshot(tid, regs, regs['rdi'], self.source['unote'], 'current-invoke-argument')
                self.begin_route(tid, regs, 'selected-source-invoke')
        elif name == 'source-dispose':
            if self.source and regs['rdi'] == self.source['source']:
                self.row('selected-source-dispose', tid=tid, registers=regs)
                self.source = None
        elif name == 'drain-return':
            self.row('dispatch-drain-return', tid=tid, registers=regs)
            spec = (self.config['focus_sites'][0] if self.config.get('qualification_only') else
                    dict(name='drain', image='dispatch', vm_address=0x2459b))
            self.replace(tid, name, self.authentic(spec))
        elif name == 'continuation-return':
            self.row('continuation-return', tid=tid, focus=self.focus[tid], registers=regs)
            if self.config.get('qualification_only') and not self.config.get('qualification_followup'):
                self.record['outcome'] = 'selected-continuation-return-detach'
                raise InterruptedError('bounded selected continuation completed')
            depth = self.focus[tid].get('return_depth', 0) + 1
            self.focus[tid]['return_depth'] = depth
            if depth <= 8:
                pc = self.word(regs['rbp'] + 8)
                try:
                    next_auth = self.pc_spec(pc, 'continuation-return')
                except ValueError:
                    self.row('continuation-image-boundary', tid=tid, next_pc=pc,
                             meaning='enclosing return outside configured images; RPC coverage continues')
                    self.close_interval(tid, 'configured image boundary')
                    self.program(tid, [a for a in self.thread_sites[tid] if a['name'] != name])
                else:
                    self.replace(tid, name, next_auth)
            else:
                self.close_interval(tid, 'eight actual continuation returns reached')
                self.program(tid, [a for a in self.thread_sites[tid] if a['name'] != name])
        elif name in ('rpc-send', 'rpc-recv'):
            number = None
            if name == 'rpc-send':
                raw = self.capture.message(regs['rsi'])
                if len(raw) < 16:
                    raise ValueError('short observed RPC request')
                number = struct.unpack_from('<I', raw)[0]
            elif ctypes.c_int64(regs['rax']).value > 0:
                pointer = self.word(regs['rbp'] - 24)
                raw = self.capture.message(pointer, ctypes.c_int64(regs['rax']).value)
                if len(raw) < 8:
                    raise ValueError('short observed RPC reply')
                number = struct.unpack_from('<I', raw)[0]
            if number not in (None, 38):
                key = name + ':' + str(number)
                self.suppressed_rpcs[key] = self.suppressed_rpcs.get(key, 0) + 1
            else:
                self.capture.hit(name, tid, regs)
        else:
            raise ValueError('unknown consume site')

    def event(self, tid, status, held=False):
        if os.WIFSTOPPED(status) and status >> 16 == 0 and os.WSTOPSIG(status) == signal.SIGTRAP:
            if startup.siginfo(tid)['code'] == 4:
                regs = startup.registers(tid)
                site = next((s for s in self.thread_sites.get(tid, []) if s['address'] == regs['rip']), None)
                if site is None:
                    raise ValueError('hardware stop outside per-thread continuation')
                if self.switching and held:
                    self.emit('transition-skipped-hardware', tid=tid, site=site['name'], registers=regs, censorship=True)
                elif not self.cleaning:
                    if self.memory(site['address'], 16).hex() != site['instruction_bytes']:
                        raise ValueError('continuation bytes changed')
                    self.hit(site['name'], tid, regs)
                if not held:
                    self.resume(tid, self.pending_signals.get(tid, 0))
                return
        # Skip lower adapter's fixed-site trap handler, retaining the qualified
        # clone, signal, trap, fault and terminal behavior from startup.
        startup.Observer.event(self, tid, status, held)

    def flush(self):
        self.record.update(consume_records=getattr(self, 'rows', 0), hit_counts=getattr(self, 'counts', {}),
                           upper_pending=getattr(self, 'upper', {}), collect_pending=getattr(self, 'collects', {}),
                           focus=getattr(self, 'focus', {}), suppressed_rpc_counts=getattr(self, 'suppressed_rpcs', {}),
                           absence_claim_valid=False)
        startup.Observer.flush(self)

    def run(self):
        try:
            self.record['entry_identity'] = self.check()
            if self.record['entry_identity']['state'] == 'Z':
                raise ValueError('live mapped parent required')
            # Repeat enumeration while the seized set stops, to include threads
            # born before TRACECLONE coverage starts. No startup syscall stepping.
            for _ in range(8):
                tids = {int(p.name) for p in Path('/proc', str(self.pid), 'task').iterdir()}
                for tid in tids - self.threads:
                    startup.ptrace(startup.SEIZE, tid, data=startup.OPTIONS)
                    self.threads.add(tid)
                self.stop_all()
                if {int(p.name) for p in Path('/proc', str(self.pid), 'task').iterdir()} == self.threads:
                    break
            else:
                raise ValueError('mapped thread census did not stabilize')
            for tid in self.threads:
                if any(startup.ptrace(startup.PEEKUSER, tid, startup.DR_BASE + i * 8) for i in (0,1,2,3,7)):
                    raise ValueError('preexisting hardware observer')
            self.phase = 0
            auths = [self.authentic(s) for s in self.sites]
            # Parent identity is authenticated independently of provider sites.
            if not self.config.get('qualification_only'):
                self.authentic(dict(name='parent-main', image='parent', vm_address=0x100000100))
            for tid in self.threads:
                self.program(tid, auths)
            self.census('mapped-attach-arm', require_stopped=True)
            self.record['outcome'] = 'observing'
            self.cleaning = False
            self.emit('mapped-armed', sites=auths, startup_coverage=False)
            (self.output / 'mapped-armed').touch()
            for tid in list(self.stopped):
                self.resume(tid, self.pending_signals.get(tid, 0))
            while self.threads:
                if self.focus_deadline is not None and time.monotonic() >= self.focus_deadline:
                    self.record['outcome'] = 'selected-followup-bound-detach'
                    break
                if len(self.record['events']) >= self.config.get('max_events', 4096):
                    self.record['outcome'] = 'event-bound-detach'
                    break
                try:
                    tid, status = self.wait(min(self.deadline, time.monotonic() + .05))
                except TimeoutError:
                    if time.monotonic() >= self.deadline:
                        self.record['outcome'] = 'bounded-detach'
                        break
                    continue
                self.consume_event(tid, status)
        except InterruptedError:
            pass
        except Exception as error:
            self.record.update(outcome='observer-error', error=repr(error))
        finally:
            self.cleaning = True
            try:
                self.stop_all()
            except Exception as error:
                self.record['stop_all_error'] = repr(error)
            for tid in sorted(self.stopped, key=lambda t: t == self.pid):
                try:
                    self.close_interval(tid, 'detach')
                    self.program(tid, [])
                    startup.ptrace(startup.DETACH, tid, data=self.pending_signals.get(tid, 0))
                    self.threads.discard(tid)
                    self.stopped.discard(tid)
                    self.emit('detached', tid=tid, preserved_signal=self.pending_signals.get(tid, 0))
                except OSError as error:
                    if error.errno == errno.ESRCH and not Path('/proc', str(tid)).exists():
                        self.threads.discard(tid)
                        self.stopped.discard(tid)
                    else:
                        self.record.setdefault('detach_errors', []).append(dict(tid=tid, error=repr(error)))
            self.record.update(finished_monotonic_ns=time.monotonic_ns(), remaining_traced_tids=sorted(self.threads),
                               pre_mapping_syscall_stops=0, censored=self.rows >= self.limit)
            self.flush()
        return int(self.record['outcome'] == 'observer-error' or bool(self.threads) or
                   bool(self.record.get('stop_all_error')) or bool(self.record.get('detach_errors')))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--seconds', type=float, default=240)
    args = parser.parse_args()
    if not 0 < args.seconds <= 360:
        parser.error('positive bound <=360 required')
    config = json.loads(args.config.read_text())
    validate(config)
    args.output.mkdir(exist_ok=False, parents=True)
    save(args.output / 'config.json', config)
    started = time.monotonic()
    observer = Observer(config, args.output, args.seconds)
    code = observer.run()
    save(args.output / 'driver.json', dict(command=sys.argv, exit_code=code,
         elapsed_seconds=time.monotonic() - started, source_sha256=sha256(__file__),
         runtime_image_sha256=config.get('runtime_image_sha256'),
         provider_snapshot_sha256=config.get('provider_snapshot_sha256')))
    return code


if __name__ == '__main__':
    sys.exit(main())
