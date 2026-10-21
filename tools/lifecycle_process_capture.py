"""Read-only, selected lifecycle and task-name decisions in original RunningBoard.

The synchronous caller owns the observation interval. A copied block may run
on another thread; its capture tuple and forwarded byref bind it to that caller.
"""
import struct

from tools.bootstrap_port_capture import BootstrapPortCapture, signed32


class LifecycleProcessCapture:
    def __init__(self, metadata, memory, maps, bootstrap):
        self.metadata, self.memory, self.maps, self.bootstrap = metadata, memory, maps, bootstrap
        self.reader = BootstrapPortCapture({}, memory, maps)
        self.calls, self.blocks, self.adds, self.tasks, self.inits, self.cold = {}, {}, {}, {}, {}, {}
        self.sequence, self.emitted, self.counts = 0, 0, {}

    def count(self, name):
        self.counts[name] = self.counts.get(name, 0) + 1

    def word(self, address):
        return struct.unpack('<Q', self.memory(address, 8))[0]

    def pointed(self, address, size):
        return dict(address=address, size=size, bytes=self.memory(address, size).hex())

    def location_matches(self, pc, name):
        expected = self.metadata[name]
        for line in self.maps().splitlines():
            f = line.split(maxsplit=5)
            if len(f) != 6 or 'x' not in f[1]:
                continue
            lo, hi = [int(n, 16) for n in f[0].split('-')]
            if lo <= pc < hi:
                return f[5].endswith(expected['image_suffix']) and int(f[2], 16)+pc-lo == expected['file_offset']
        return False

    def canonical_byref(self, address):
        seen, nodes = set(), []
        for _ in range(4):
            if not address or address in seen:
                raise ValueError('null or cyclic byref forwarding')
            seen.add(address)
            raw = self.memory(address, 48)
            forwarding = struct.unpack_from('<Q', raw, 8)[0]
            if struct.unpack_from('<I', raw, 20)[0] != 48:
                raise ValueError('unexpected byref extent')
            nodes.append(dict(address=address, forwarding=forwarding, bytes=raw.hex()))
            if forwarding == address:
                return dict(address=address, result_slot=address+40,
                            result=struct.unpack_from('<Q', raw, 40)[0], nodes=nodes)
            address = forwarding
        raise ValueError('byref forwarding exceeds bound')

    def block(self, address):
        raw = self.memory(address, 72)
        fields = struct.unpack('<9Q', raw)
        if not self.location_matches(fields[2], 'block_invoke'):
            raise ValueError('block invoke does not match checked original site')
        return dict(address=address, bytes=raw.hex(), invoke=fields[2],
                    captures=list(fields[4:8]), byref=self.canonical_byref(fields[8]))

    def live(self, call):
        scope = self.bootstrap.checkins.get(call['origin_thread'], {}).get(call['scope_frame'])
        return bool(self.calls.get((call['origin_thread'], call['lower_frame'])) is call and
                    scope and scope.get('selected') and scope.get('callback_active') and
                    scope['id'] == call['checkin_id'] and
                    scope.get('lower_frames', {}).get(call['lower_frame']) is call['entry'])

    def origin(self, regs, thread):
        for scope in self.bootstrap.checkins.get(thread, {}).values():
            entry = scope.get('lower_frames', {}).get(regs['rbp'])
            audit = scope.get('fresh_audit_token', [])
            if (entry and scope.get('selected') and scope.get('callback_active') and len(audit) == 8 and
                    audit[5] == self.metadata['target_namespace_pid'] and entry['arguments']['flag'] == 1):
                return scope, entry
        return None, None

    def matching(self, table, regs, thread):
        item = table.get((thread, regs['rbp']))
        return item if item and self.live(item['call']) else None

    def result(self, call, **values):
        return dict(lifecycle_id=call['id'], checkin_id=call['checkin_id'],
                    origin_thread=list(call['origin_thread']), lower_frame=call['lower_frame'],
                    target_audit=call['target_audit'], **values)

    def cache_state(self):
        expected = self.metadata.get('cache_globals')
        if not expected:
            return None
        try:
            for line in self.maps().splitlines():
                f = line.split(maxsplit=5)
                if len(f) == 6 and 'x' in f[1] and f[5].endswith(expected['image_suffix']):
                    base = int(f[0].split('-')[0], 16)-int(f[2], 16)+expected['fat_offset']
                    return dict(allowed=self.pointed(base+expected['allowed_vm'], 1),
                                once_token=self.pointed(base+expected['once_vm'], 8))
            return dict(unavailable='checked cache image is not mapped')
        except Exception as error:
            return dict(unavailable=str(error))

    def capture(self, action, regs, thread):
        try:
            value = self._capture(action, regs, thread)
        except Exception as error:
            self.count('refused-'+action)
            value = dict(refused=str(error))
        if value is None:
            self.count('unselected-'+action)
            return None
        if self.emitted >= self.metadata.get('maximum_records', 256):
            self.count('record-limit')
            return None
        self.emitted += 1
        return dict(action=action, **value)

    def _capture(self, action, regs, thread):
        if action == 'lifecycle-call':
            scope, entry = self.origin(regs, thread)
            if not entry or self.sequence >= self.metadata.get('maximum_scopes', 4):
                return None
            selector = self.reader.bounded_text(regs['rsi'])
            if not (selector.get('terminated') and selector['text'] == '_executeLifecycleEventForIdentity:sync:withBlock:' and
                    regs['rdi'] == entry['arguments']['receiver'] and regs['rcx'] == 1 and
                    regs['rdx'] == entry.get('identity_result') and regs['rdx']):
                return None
            block = self.block(regs['r8'])
            expected = [entry['arguments']['receiver'], entry['arguments']['identifier'],
                        entry['identity_receiver'], self.word(entry['properties_slot'])]
            if block['captures'] != expected or regs['r8'] != regs['rbp']-0x128:
                return None
            self.sequence += 1
            call = dict(id=self.sequence, checkin_id=scope['id'], scope_frame=scope['frame'],
                        target_audit=list(scope['fresh_audit_token']), origin_thread=thread,
                        lower_frame=regs['rbp'], entry=entry, block=block, identity=regs['rdx'])
            self.calls[(thread, regs['rbp'])] = call
            return self.result(call, sync=1, identity=regs['rdx'], selector=selector, block=block)
        if action == 'lifecycle-result':
            call = self.calls.get((thread, regs['rbp']))
            if not call or not self.live(call):
                return None
            byref = self.canonical_byref(call['block']['byref']['nodes'][0]['address'])
            del self.calls[(thread, regs['rbp'])]
            return self.result(call, forwarded_result=byref, interval_closed=True)
        if action == 'block-entry':
            if not any(self.live(c) for c in self.calls.values()):
                return None
            block = self.block(regs['rdi'])
            matches = [c for c in self.calls.values() if self.live(c) and
                       block['captures'] == c['block']['captures'] and
                       block['byref']['address'] == self.canonical_byref(
                           c['block']['byref']['nodes'][0]['address'])['address']]
            if len(matches) != 1:
                return None
            call = matches[0]
            self.blocks[(thread, regs['rsp']-8)] = dict(call=call, block=block)
            return self.result(call, block=block, execution_thread=list(thread),
                               copied_block=block['address'] != call['block']['address'])
        if action in ('block-cache-call', 'block-cache-result', 'add-call', 'add-result'):
            item = self.matching(self.blocks, regs, thread)
            if not item:
                return None
            call, block = item['call'], item['block']
            if action.endswith('-call'):
                selector = self.reader.bounded_text(regs['rsi'])
                expected = block['captures']
                if regs['rdi'] != expected[0] or not selector.get('terminated'):
                    return None
                if action == 'block-cache-call':
                    if regs['rdx'] != expected[1] or selector['text'] != '_processForIdentifier:':
                        return None
                else:
                    if (regs['rdx'] != expected[2] or regs['rcx'] != expected[3] or
                            selector['text'] != '_lifecycleQueue_addProcessWithInstance:properties:'):
                        return None
                    item['add_pending'] = dict(receiver=regs['rdi'], selector=regs['rsi'],
                                               instance=regs['rdx'], properties=regs['rcx'])
                return self.result(call, selector=selector, receiver=regs['rdi'],
                                   instance_or_identifier=regs['rdx'], properties=regs['rcx'])
            item[action] = regs['rax']
            return self.result(call, raw_result=regs['rax'], is_null=regs['rax'] == 0)
        if action == 'add-entry':
            parent = self.blocks.get((thread, regs['rbp']))
            pending = parent.get('add_pending') if parent and self.live(parent['call']) else None
            if not pending or any(pending[k] != regs[r] for k, r in (
                    ('receiver', 'rdi'), ('selector', 'rsi'), ('instance', 'rdx'), ('properties', 'rcx'))):
                return None
            if not self.location_matches(self.word(regs['rsp']), 'add_return'):
                return None
            item = dict(call=parent['call'], parent=parent)
            self.adds[(thread, regs['rsp']-8)] = item
            return self.result(item['call'], arguments=dict(pending), add_frame=regs['rsp']-8)
        if action in ('task-call', 'task-result', 'audit-call', 'audit-result', 'nil-branch'):
            item = self.matching(self.adds, regs, thread)
            if not item:
                return None
            call = item['call']
            if action == 'task-call':
                selector = self.reader.bounded_text(regs['rsi'])
                if selector.get('text') != 'taskNameForPID:' or not selector.get('terminated'):
                    return None
                item['task_pending'] = dict(receiver=regs['rdi'], selector=regs['rsi'], pid=regs['rdx'])
                return self.result(call, pid=signed32(regs['rdx']), selector=selector,
                                   matches_selected_target=signed32(regs['rdx']) == self.metadata['target_namespace_pid'])
            if action == 'task-result':
                if 'task_pending' not in item:
                    return None
                item['task_object'] = regs['rax']
                for table in (self.tasks, self.inits):
                    for key in list(table):
                        if key[0] == thread and table[key]['call'] is call:
                            del table[key]
                return self.result(call, task_name_object=regs['rax'], task_name_is_null=regs['rax'] == 0)
            if action == 'audit-call':
                selector = self.reader.bounded_text(regs['rsi'])
                if regs['rdi'] != item.get('task_object') or selector.get('text') != 'auditToken' or not selector.get('terminated'):
                    return None
                item['audit_pending'] = True
                return self.result(call, receiver=regs['rdi'], selector=selector)
            if action == 'audit-result':
                if not item.get('audit_pending'):
                    return None
                item['audit_object'] = regs['rax']
                return self.result(call, audit_object=regs['rax'], audit_is_null=regs['rax'] == 0)
            return self.result(call, boundary='actual shared task-name or audit nil branch',
                               task_name_object=item.get('task_object'), audit_object=item.get('audit_object'))
        if action == 'task-entry':
            parent = self.adds.get((thread, regs['rbp']))
            pending = parent.get('task_pending') if parent and self.live(parent['call']) else None
            if not pending or any(pending[k] != regs[r] for k, r in (
                    ('receiver', 'rdi'), ('selector', 'rsi'), ('pid', 'rdx'))):
                return None
            if not self.location_matches(self.word(regs['rsp']), 'task_return'):
                return None
            if signed32(regs['rdx']) > 0:
                self.tasks[(thread, regs['rsp']-8)] = dict(call=parent['call'], parent=parent,
                                                         requested_pid=signed32(regs['rdx']))
            return self.result(parent['call'], task_frame=regs['rsp']-8, pid=signed32(regs['rdx']))
        if action in ('precheck-call', 'precheck-result', 'precheck-denied'):
            item = self.matching(self.tasks, regs, thread)
            if not item:
                return None
            if action == 'precheck-call':
                if signed32(regs['rdi']) != item['requested_pid']:
                    return None
                item['precheck_pending'] = True
                return self.result(item['call'], target_pid=signed32(regs['rdi']), cache=self.cache_state())
            if not item.get('precheck_pending'):
                return None
            item['precheck_low_al'] = regs['rax'] & 255
            return self.result(item['call'], precheck_low_al=regs['rax'] & 255,
                               cache=self.cache_state(),
                               boundary='actual precheck denial branch' if action.endswith('denied') else 'actual precheck return')
        if action == 'task-init-entry':
            parent = self.tasks.get((thread, regs['rbp']))
            if (not parent or not self.live(parent['call']) or not parent.get('precheck_low_al') or
                    not regs['rdi'] or signed32(regs['rsi']) != parent['requested_pid']):
                return None
            self.inits[(thread, regs['rsp']-8)] = dict(call=parent['call'], requested_pid=parent['requested_pid'])
            return self.result(parent['call'], init_frame=regs['rsp']-8, pid=signed32(regs['rsi']))
        if action in ('task-mach-call', 'task-mach-result', 'task-audit-call', 'task-audit-result'):
            item = self.matching(self.inits, regs, thread)
            if not item:
                return None
            call, frame = item['call'], regs['rbp']
            if action == 'task-mach-call':
                if signed32(regs['rsi']) != item['requested_pid'] or regs['rdx'] != frame-0x24:
                    return None
                item['mach_output'] = regs['rdx']
                return self.result(call, task_self_port=regs['rdi'] & 0xffffffff,
                                   target_pid=signed32(regs['rsi']), output_before=self.pointed(regs['rdx'], 4))
            if action == 'task-mach-result':
                if 'mach_output' not in item:
                    return None
                output = self.pointed(item['mach_output'], 4)
                item['name_port'] = int.from_bytes(bytes.fromhex(output['bytes']), 'little')
                return self.result(call, raw_result=regs['rax'], result_signed32=signed32(regs['rax']),
                                   output_after=output, actual_name_port=item['name_port'])
            if action == 'task-audit-call':
                if not (regs['rdi'] & 0xffffffff == item.get('name_port') and regs['rsi'] == 15 and
                        regs['rdx'] == frame-0x50 and regs['rcx'] == frame-0x28):
                    return None
                count = self.pointed(regs['rcx'], 4)
                if int.from_bytes(bytes.fromhex(count['bytes']), 'little') != 8:
                    return None
                item['audit_output'], item['audit_count'] = regs['rdx'], regs['rcx']
                return self.result(call, task_name_port=regs['rdi'] & 0xffffffff, flavor=15,
                                   output_before=self.pointed(regs['rdx'], 32), count_before=count)
            if 'audit_output' not in item:
                return None
            return self.result(call, raw_result=regs['rax'], result_signed32=signed32(regs['rax']),
                               output_after=self.pointed(item['audit_output'], 32),
                               count_after=self.pointed(item['audit_count'], 4))
        if action == 'sandbox-call':
            operation = self.reader.bounded_text(regs['rsi'])
            if operation.get('text') != 'mach-task-name' or not operation.get('terminated'):
                return None
            active = [i for (t, _), i in self.tasks.items() if t == thread and self.live(i['call'])]
            self.cold[(thread, regs['rbp'])] = dict(call=active[-1]['call'] if active else None)
            return dict(actual_checking_pid=signed32(regs['rdi']), operation=operation,
                        checking_pid_matches_requestor=signed32(regs['rdi']) == self.metadata['requestor_namespace_pid'],
                        filter_flags=regs['rdx'] & 0xffffffff,
                        selected_lifecycle_id=active[-1]['call']['id'] if active else None)
        if action == 'sandbox-result':
            item = self.cold.pop((thread, regs['rbp']), None)
            if item is None:
                return None
            return dict(raw_result=regs['rax'], signed_result=signed32(regs['rax']),
                        selected_lifecycle_id=item['call']['id'] if item['call'] else None)
        raise ValueError('unknown lifecycle action '+action)

    def summary(self):
        return dict(scopes_begun=self.sequence, records_emitted=self.emitted,
                    remaining_intervals=len(self.calls), counts=self.counts)
