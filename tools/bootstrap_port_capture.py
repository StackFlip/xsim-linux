"""Read-only captures for the original modern bootstrap and Mach-message ABI.

Port names remain local to one observed task. Only actual matching delivery
and an authenticated receive trailer can establish a remote endpoint.
"""
import json
import struct


def signed32(value):
    return struct.unpack('<i', struct.pack('<I', value & 0xffffffff))[0]


class BootstrapPortCapture:
    def __init__(self, metadata, read_memory, read_maps):
        self.metadata, self.memory, self.maps = metadata, read_memory, read_maps
        self.calls, self.messages, self.known_ports = {}, {}, set()
        self.sequence = 0
        self.suppressed = {}
        self.channels, self.receive_ports = {}, set()
        self.activation_receives, self.listeners = {}, {}
        self.pending_events, self.checkins, self.handler_counts = {}, {}, {}
        self.checkin_sequence = 0
        self.service_sequence, self.service_intervals = 0, {}
        self.nonclient_receives = {}
        self.budget = dict(candidates=0, emitted=0, emitted_bytes=0,
                           event_limit_drops=0, byte_limit_drops=0)

    def word(self, address):
        return struct.unpack('<Q', self.memory(address, 8))[0]

    def string(self, address):
        if not address:
            return None
        raw = bytearray()
        for offset in range(512):
            value = self.memory(address + offset, 1)
            if value == b'\0':
                return raw.decode(errors='replace')
            raw.extend(value)
        return raw.decode(errors='replace')

    def bounded_text(self, address):
        result, raw = dict(pointer=address, terminated=False), bytearray()
        if address:
            try:
                for offset in range(256):
                    value = self.memory(address + offset, 1)
                    if value == b'\0':
                        result['terminated'] = True
                        break
                    raw.extend(value)
                else:
                    result['truncated'] = True
            except Exception as error:
                result['unavailable'] = str(error)
        else:
            result['unavailable'] = 'null selector pointer'
        result.update(bytes=raw.hex(), text=raw.decode(errors='replace'))
        return result

    def caller(self, regs):
        pc = self.word(regs['rsp'])
        row = next((line for line in self.maps().splitlines()
                    if int(line.split()[0].split('-')[0], 16) <= pc - 1 <
                    int(line.split()[0].split('-')[1], 16)), None)
        return dict(return_pc=pc, mapping=row,
                    bytes_before_return=self.memory(pc - 32, 48).hex())

    def packet(self, address, capacity, receive=False):
        result = dict(address=address, capacity=capacity)
        if not address or capacity < 24:
            result['unavailable'] = 'null buffer or capacity below header size'
            return result
        raw = self.memory(address, 24)
        bits, size, remote, local, voucher, ident = struct.unpack('<5Ii', raw)
        result['header'] = dict(bits=bits, size=size, remote=remote, local=local,
                                voucher=voucher, id=ident)
        if size < 24 or size > capacity:
            result['unavailable'] = 'header size outside supplied capacity'
            return result
        count = min(size, self.metadata.get('maximum_packet_bytes', 2048))
        result['bytes'] = self.memory(address, count).hex()
        result['truncated'] = count != size
        if receive:
            offset = (size + 3) & ~3
            if offset + 8 <= capacity:
                kind, length = struct.unpack('<II', self.memory(address + offset, 8))
                result['trailer'] = dict(type=kind, size=length, offset=offset)
                if length < 8 or length > capacity - offset:
                    result['trailer']['unavailable'] = 'declared trailer outside receive capacity'
                    return result
                # XNU mach_msg_audit_trailer_t: header8, seqno4, sender8,
                # audit_token_t32. Never read beyond the actual receive limit.
                if kind == 0 and length >= 52 and offset + 52 <= capacity:
                    trailer = self.memory(address + offset, 52)
                    result['trailer'].update(bytes=trailer.hex(),
                        sequence=struct.unpack_from('<I', trailer, 8)[0],
                        security_token=list(struct.unpack_from('<2I', trailer, 12)),
                        audit_token=list(struct.unpack_from('<8I', trailer, 20)))
        return result

    def capture(self, action, regs, thread):
        value = self._capture(action, regs, thread)
        if value is None:
            return None
        self.budget['candidates'] += 1
        size = len(json.dumps(value).encode())
        if self.budget['emitted'] >= self.metadata.get('maximum_records', 4096):
            self.budget['event_limit_drops'] += 1
            return None
        if self.budget['emitted_bytes'] + size > self.metadata.get('maximum_record_bytes', 8*1024*1024):
            self.budget['byte_limit_drops'] += 1
            return None
        self.budget['emitted'] += 1
        self.budget['emitted_bytes'] += size
        return value

    def retire_service_intervals(self, thread, predicate, reason):
        intervals = self.service_intervals.setdefault(thread, [])
        removed = [item for item in intervals if predicate(item)]
        self.service_intervals[thread] = [item for item in intervals if not predicate(item)]
        ids = {item['id'] for item in removed}
        for index, message in enumerate(self.messages.get(thread, [])):
            if message and message['call_id'] in ids:
                self.messages[thread][index] = None
                key = 'service-mach-retired-'+reason
                self.handler_counts[key] = self.handler_counts.get(key, 0) + 1
        return len(removed)

    def handler_capture(self, action, regs, thread):
        pending = self.pending_events.setdefault(thread, {})
        scopes = self.checkins.setdefault(thread, {})
        def count(name):
            self.handler_counts[name] = self.handler_counts.get(name, 0) + 1
        def retire_properties(scope, reason, predicate=lambda entry: True):
            frames = scope.get('properties_frames', {})
            removed = [frame for frame, entry in frames.items() if predicate(entry)]
            for frame in removed:
                del frames[frame]
                count('properties-frame-retired-'+reason)
            self.retire_service_intervals(thread, lambda item: item['properties_frame'] in removed, reason)
            return len(removed)
        def retire_resolvers(scope, reason, predicate=lambda entry: True):
            frames = scope.get('resolver_frames', {})
            removed = [frame for frame, entry in frames.items() if predicate(entry)]
            retire_properties(scope, reason, lambda entry: entry['parent_resolver_frame'] in removed)
            for frame in removed:
                del frames[frame]
                count('resolver-frame-retired-'+reason)
            return len(removed)
        def valid_lower(scope, frame):
            entry = scope.get('lower_frames', {}).get(frame)
            return bool(entry and scope.get('method_frames', {}).get(
                entry['parent_method_frame'], {}).get('lower_pending') == entry['arguments'])
        def valid_resolver(scope, frame):
            entry = scope.get('resolver_frames', {}).get(frame)
            if not entry or not valid_lower(scope, entry['parent_lower_frame']):
                return False
            return scope['lower_frames'][entry['parent_lower_frame']].get('resolver_pending') == entry['arguments']
        active = [s for s in scopes.values() if s['selected'] and
                  s.get('callback_active') and s.get('lookup_pending')]
        if action.startswith('resolver-lookup-'):
            if action == 'resolver-lookup-entry':
                frame = regs['rsp'] - 8
                for old in scopes.values():
                    retire_resolvers(old, 'frame-reuse', lambda entry: entry['frame'] == frame)
                matching = [(s, lower_frame, lower['resolver_pending']) for s in active
                    for lower_frame, lower in s.get('lower_frames', {}).items()
                    if valid_lower(s, lower_frame) and lower.get('resolver_pending') and
                    all(lower['resolver_pending'][key] == value for key, value in (
                        ('receiver', regs['rdi']), ('selector_pointer', regs['rsi']),
                        ('identifier', regs['rdx']), ('opaque_audit_object', regs['rcx']),
                        ('properties_pointer', regs['r8'])))]
                if not matching:
                    count('unselected-resolver-entry')
                    return None
                scope, lower_frame, arguments = matching[-1]
                frames = scope.setdefault('resolver_frames', {})
                if len(frames) >= 16:
                    count('resolver-frame-limit')
                    return None
                frames[frame] = dict(frame=frame, parent_lower_frame=lower_frame,
                    parent_method_frame=scope['lower_frames'][lower_frame]['parent_method_frame'],
                    arguments=dict(arguments))
                count('resolver-begun')
            else:
                matching = [s for s in active if valid_resolver(s, regs['rbp'])]
                if not matching:
                    count('unselected-'+action)
                    return None
                scope, frame = matching[-1], regs['rbp']
            entry = scope['resolver_frames'][frame]
            result = dict(checkin_id=scope['id'], peer=scope['callback_peer'],
                          resolver_frame=frame, resolver_entry=entry)
            if action == 'resolver-lookup-entry':
                result['boundary'] = 'actual guarded resolver implementation entry'
            elif action == 'resolver-lookup-pid-call':
                result.update(receiver=regs['rdi'], receiver_is_null=regs['rdi'] == 0,
                              receiver_matches_identifier=regs['rdi'] == entry['arguments']['identifier'],
                              selector=self.bounded_text(regs['rsi']))
                entry['pid_receiver'] = regs['rdi']
            elif action == 'resolver-lookup-pid-result':
                result.update(raw_pid_result=regs['rax'], pid_signed32=signed32(regs['rax']),
                              pid_receiver=entry.get('pid_receiver'))
            elif action == 'resolver-lookup-nonpositive':
                result['boundary'] = 'taken nonpositive PID branch before original R12 zeroing'
            elif action == 'resolver-lookup-properties-call':
                result.update(receiver=regs['rdi'], receiver_is_null=regs['rdi'] == 0,
                              selector_pointer=regs['rsi'], selector=self.bounded_text(regs['rsi']),
                              pid_signed32=signed32(regs['rdx']))
                retire_properties(scope, 'properties-call-overwrite',
                                  lambda item: item['parent_resolver_frame'] == frame)
                entry['properties_pending'] = {key:result[key] for key in
                    ('receiver', 'selector_pointer', 'pid_signed32')}
            elif action == 'resolver-lookup-properties-result':
                result.update(raw_properties_result=regs['rax'], properties_result_is_null=regs['rax'] == 0)
                entry.pop('properties_pending', None)
                result['properties_frames_retired'] = retire_properties(scope, 'properties-return',
                    lambda item: item['parent_resolver_frame'] == frame)
            count(action)
            return result
        if action.startswith('properties-service-'):
            if action == 'properties-service-entry':
                frame = regs['rsp'] - 8
                for old in scopes.values():
                    if frame in old.get('properties_frames', {}):
                        del old['properties_frames'][frame]
                        self.retire_service_intervals(thread, lambda item: item['properties_frame'] == frame,
                                                      'properties-frame-reuse')
                        count('properties-frame-reused')
                matching = [(s, key, entry['properties_pending']) for s in active
                    for key, entry in s.get('resolver_frames', {}).items()
                    if valid_resolver(s, key) and entry.get('properties_pending') and
                    entry['properties_pending']['receiver'] and
                    entry['properties_pending']['pid_signed32'] > 0 and
                    entry['properties_pending']['pid_signed32'] == signed32(regs['rdx'])]
                if not matching:
                    count('unselected-properties-entry')
                    return None
                scope, parent, arguments = matching[-1]
                frames = scope.setdefault('properties_frames', {})
                if len(frames) >= 16:
                    count('properties-frame-limit')
                    return None
                try:
                    caller = self.caller(regs)
                    parts = caller['mapping'].split(maxsplit=5)
                    expected = self.metadata['properties_backend_caller']
                    offset = int(parts[2], 16) + caller['return_pc'] - int(parts[0].split('-')[0], 16)
                    valid = (parts[5].endswith(expected['image_suffix']) and
                             offset == expected['file_offset'] and
                             caller['bytes_before_return'] == expected['bytes_before_return'])
                except Exception:
                    valid = False
                if not valid:
                    count('properties-caller-unmatched')
                    return None
                selector = self.bounded_text(regs['rsi'])
                if not selector['terminated'] or selector['text'] != 'propertiesForPid:error:':
                    count('properties-selector-unmatched')
                    return None
                frames[frame] = dict(parent_resolver_frame=parent, arguments=dict(arguments),
                    class_receiver=regs['rdi'], selector=selector,
                    pid_signed32=signed32(regs['rdx']), error_output_address=regs['rcx'], caller=caller)
                count('properties-begun')
            else:
                matching = [s for s in active if regs['rbp'] in s.get('properties_frames', {}) and
                    valid_resolver(s, s['properties_frames'][regs['rbp']]['parent_resolver_frame']) and
                    s['resolver_frames'][s['properties_frames'][regs['rbp']]['parent_resolver_frame']].get(
                        'properties_pending') == s['properties_frames'][regs['rbp']]['arguments']]
                if not matching:
                    count('unselected-'+action)
                    return None
                scope, frame = matching[-1], regs['rbp']
            entry = scope['properties_frames'][frame]
            result = dict(checkin_id=scope['id'], peer=scope['callback_peer'],
                          properties_frame=frame, properties_entry=entry)
            if action == 'properties-service-entry':
                result['boundary'] = 'actual guarded AppServerSupport properties entry'
            elif action == 'properties-service-pid-set':
                key = self.bounded_text(regs['rsi'])
                value = struct.unpack('<q', struct.pack('<Q', regs['rdx']))[0]
                result.update(request=regs['rdi'], key=key, pid_int64=value)
                entry['request'] = regs['rdi'] if (key['terminated'] and key['text'] == 'pid' and
                    value == entry['pid_signed32']) else None
            elif action == 'properties-service-call':
                self.retire_service_intervals(thread, lambda item: item['properties_frame'] == frame,
                                              'service-overwrite')
                selected = (regs['rdi'] & 0xffffffff == 712 and entry.get('request') is not None and
                            regs['rsi'] == entry['request'] and regs['rdx'] == frame - 0x30)
                result.update(routine=regs['rdi'] & 0xffffffff, request=regs['rsi'],
                              response_slot=regs['rdx'], response_slot_matches_frame=regs['rdx'] == frame - 0x30,
                              selected_service_interval=selected)
                entry['response_slot'] = regs['rdx'] if selected else None
                entry['selected_service_call'] = selected
                entry.pop('service_status', None)
                if selected:
                    self.service_sequence += 1
                    interval = dict(id='properties-'+str(self.service_sequence), kind='properties-service',
                                    name='routine712', properties_frame=frame, checkin_id=scope['id'])
                    self.service_intervals.setdefault(thread, []).append(interval)
                    result['service_call_id'] = interval['id']
            elif action == 'properties-service-result':
                selected = entry.get('selected_service_call', False)
                result.update(raw_service_result=regs['rax'], service_result_signed32=signed32(regs['rax']),
                              matched_validated_712_call=selected)
                if selected:
                    entry['service_status'] = result['service_result_signed32']
                else:
                    entry.pop('service_status', None)
                    count('service-result-unassociated')
                slot = entry.get('response_slot')
                if slot == frame - 0x30:
                    try:
                        result.update(response_slot=slot, reply_object=self.word(slot))
                    except Exception as error:
                        result['reply_unavailable'] = str(error)
                else:
                    result['reply_unavailable'] = 'no matching recorded service response slot'
                result['service_intervals_retired'] = self.retire_service_intervals(
                    thread, lambda item: item['properties_frame'] == frame, 'service-return')
            elif action == 'properties-service-attrs-result':
                if not entry.get('selected_service_call') or entry.get('service_status') != 0:
                    count('attrs-without-successful-service')
                    return None
                result.update(raw_attrs_result=regs['rax'], attrs_is_null=regs['rax'] == 0)
            count(action)
            return result
        if action.startswith('lower-lookup-'):
            active = [s for s in scopes.values() if s['selected'] and
                      s.get('callback_active') and s.get('lookup_pending')]
            if action == 'lower-lookup-entry':
                frame = regs['rsp'] - 8
                for previous in scopes.values():
                    if frame in previous.get('lower_frames', {}):
                        retire_resolvers(previous, 'lower-frame-reuse',
                                         lambda entry: entry['parent_lower_frame'] == frame)
                        del previous['lower_frames'][frame]
                        count('lower-frame-reused')
                matching = [(s, frame, method['lower_pending']) for s in active
                    for frame, method in s.get('method_frames', {}).items()
                    if method.get('lower_pending') and all(
                        method['lower_pending'][key] == value for key, value in (
                            ('receiver', regs['rdi']), ('selector_pointer', regs['rsi']),
                            ('identifier', regs['rdx']), ('opaque_audit_object', regs['rcx']),
                            ('flag', regs['r8'] & 0xffffffff)))]
                if not matching:
                    count('unselected-lower-entry')
                    return None
                scope, parent_frame, arguments = matching[-1]
                frames = scope.setdefault('lower_frames', {})
                frame = regs['rsp'] - 8
                if len(frames) >= 16:
                    count('lower-frame-limit')
                    return None
                frames[frame] = dict(parent_method_frame=parent_frame,
                                     arguments=dict(arguments))
                count('lower-begun')
            else:
                matching = []
                for s in active:
                    entry = s.get('lower_frames', {}).get(regs['rbp'])
                    if entry and s.get('method_frames', {}).get(
                            entry['parent_method_frame'], {}).get('lower_pending') == entry['arguments']:
                        matching.append(s)
                if not matching:
                    count('unselected-'+action)
                    return None
                scope, frame = matching[-1], regs['rbp']
            entry = scope['lower_frames'][frame]
            result = dict(checkin_id=scope['id'], listener=scope['listener'],
                          frame=scope['frame'], peer=scope['callback_peer'],
                          lower_frame=frame, lower_entry=entry)
            if action == 'lower-lookup-entry':
                result['boundary'] = 'actual guarded lower process lookup entry'
            elif action == 'lower-lookup-cache-result':
                result.update(cached_process=regs['rdi'], cache_result_is_null=regs['rdi'] == 0)
            elif action == 'lower-lookup-resolve-call':
                arguments_match = all(entry['arguments'][key] == value for key, value in (
                    ('receiver', regs['rdi']), ('identifier', regs['rdx']),
                    ('opaque_audit_object', regs['rcx'])))
                result.update(receiver=regs['rdi'], receiver_is_null=regs['rdi'] == 0,
                              selector=self.bounded_text(regs['rsi']), identifier=regs['rdx'],
                              opaque_audit_object=regs['rcx'], properties_pointer=regs['r8'],
                              arguments_match_lower_entry=arguments_match,
                              properties_pointer_matches_frame=regs['r8'] == frame - 0xe0)
                entry['properties_slot'] = regs['r8'] if (
                    arguments_match and result['properties_pointer_matches_frame']) else None
                retire_resolvers(scope, 'resolver-call-overwrite',
                                 lambda resolver: resolver['parent_lower_frame'] == frame)
                entry['resolver_pending'] = dict(receiver=regs['rdi'], selector_pointer=regs['rsi'],
                    identifier=regs['rdx'], opaque_audit_object=regs['rcx'], properties_pointer=regs['r8']) if (
                    arguments_match and result['properties_pointer_matches_frame']) else None
            elif action == 'lower-lookup-resolver-raw-result':
                result.update(raw_resolver_result=regs['rax'], raw_resolver_result_is_null=regs['rax'] == 0)
                entry.pop('resolver_pending', None)
                result['resolver_frames_retired'] = retire_resolvers(scope, 'raw-return',
                    lambda resolver: resolver['parent_lower_frame'] == frame)
            elif action == 'lower-lookup-identity-call':
                result.update(receiver=regs['rdi'], receiver_is_null=regs['rdi'] == 0,
                              selector=self.bounded_text(regs['rsi']),
                              retained_resolver_handle=regs['r14'],
                              receiver_matches_resolver_handle=regs['rdi'] == regs['r14'])
                entry['identity_receiver'] = regs['rdi']
                slot = entry.get('properties_slot')
                if slot == frame - 0xe0:
                    try:
                        result.update(properties_slot=slot, properties_object=self.word(slot))
                    except Exception as error:
                        result['properties_unavailable'] = str(error)
                else:
                    result['properties_unavailable'] = 'no matching recorded resolver out-pointer'
            elif action == 'lower-lookup-identity-result':
                entry['identity_result'] = regs['rax']
                result.update(retained_identity=regs['rax'], identity_is_null=regs['rax'] == 0,
                              identity_receiver=entry.get('identity_receiver'))
            elif action == 'lower-lookup-identity-null':
                result['boundary'] = 'taken nil-identity branch before original R15 zeroing'
            elif action == 'lower-lookup-result':
                result.update(lower_return_candidate=regs['r15'], result_is_null=regs['r15'] == 0)
                result['resolver_frames_retired_at_lower_return'] = retire_resolvers(scope, 'lower-return',
                    lambda resolver: resolver['parent_lower_frame'] == frame)
                del scope['lower_frames'][frame]
                count('lower-closed')
            count(action)
            return result
        if action.startswith('method-lookup-'):
            active = [s for s in scopes.values() if s['selected'] and
                      s.get('callback_active') and s.get('lookup_pending')]
            if action == 'method-lookup-entry':
                matching = [s for s in active if
                    s['lookup_pending']['receiver'] == regs['rdi'] and
                    s['lookup_pending']['audit_argument_object'] == regs['rdx'] and
                    s['lookup_pending']['selector_pointer'] == regs['rsi']]
                if not matching:
                    count('unselected-method-entry')
                    return None
                scope = matching[-1]
                frames = scope.setdefault('method_frames', {})
                frame = regs['rsp'] - 8
                if frame in frames:
                    del frames[frame]
                    count('method-frame-overwrite')
                if len(frames) >= 16:
                    count('method-frame-limit')
                    return None
                frames[frame] = dict(receiver=regs['rdi'], audit_argument_object=regs['rdx'],
                                     selector_pointer=regs['rsi'])
                count('method-begun')
            else:
                matching = [s for s in active if regs['rbp'] in s.get('method_frames', {})]
                if not matching:
                    count('unselected-'+action)
                    return None
                scope, frame = matching[-1], regs['rbp']
            result = dict(checkin_id=scope['id'], listener=scope['listener'], frame=scope['frame'],
                          peer=scope['callback_peer'], method_frame=frame,
                          method_entry=scope['method_frames'][frame])
            if action == 'method-lookup-entry':
                result['boundary'] = 'actual guarded processForAuditToken implementation entry'
            elif action == 'method-lookup-identifier-call':
                result.update(receiver=regs['rdi'], selector=self.bounded_text(regs['rsi']),
                              pid_argument=regs['rdx'] & 0xffffffff)
            elif action == 'method-lookup-identifier-result':
                result.update(retained_identifier=regs['rax'], identifier_is_null=regs['rax'] == 0,
                              saved_identifier_r15=regs['r15'])
            elif action == 'method-lookup-identifier-null':
                result['boundary'] = 'taken nil-identifier branch before original R14 zeroing'
            elif action == 'method-lookup-lower-call':
                result.update(receiver=regs['rdi'], selector_pointer=regs['rsi'],
                              selector=self.bounded_text(regs['rsi']),
                              identifier=regs['rdx'], opaque_audit_object=regs['rcx'],
                              flag=regs['r8'] & 0xffffffff)
                scope['method_frames'][frame]['lower_pending'] = {key:result[key] for key in
                    ('receiver', 'selector_pointer', 'identifier', 'opaque_audit_object', 'flag')}
            elif action == 'method-lookup-result':
                result.update(retained_method_result=regs['r14'], result_is_null=regs['r14'] == 0)
                abandoned = [key for key, value in scope.get('lower_frames', {}).items()
                             if value['parent_method_frame'] == frame]
                result['lower_frames_open_at_method_return'] = len(abandoned)
                for key in abandoned:
                    del scope['lower_frames'][key]
                    count('lower-frame-abandoned-at-method-return')
                result['resolver_frames_retired_at_method_return'] = retire_resolvers(scope, 'method-return',
                    lambda entry: entry['parent_method_frame'] == frame)
                del scope['method_frames'][frame]
                count('method-closed')
            count(action)
            return result
        if action == 'listener-block-entry' or action.startswith('process-lookup-'):
            active = [s for s in scopes.values() if s['selected'] and s.get('callback_active')]
            if action == 'listener-block-entry':
                if not active:
                    count('unselected-listener-block')
                    return None
                frame = regs['rsp'] - 8
                for previous in active:
                    if previous.get('listener_block_frame') == frame:
                        previous.pop('listener_block_frame')
                        previous.pop('listener_block', None)
                        if previous.pop('lookup_pending', None):
                            count('outer-dispatch-abandoned-at-block-reuse')
                        for unused in previous.pop('method_frames', {}).values():
                            count('method-frame-abandoned-at-block-reuse')
                        for unused in previous.pop('lower_frames', {}).values():
                            count('lower-frame-abandoned-at-block-reuse')
                        retire_resolvers(previous, 'block-reuse')
                        count('listener-block-frame-reused')
                try:
                    peer = self.word(regs['rdi'] + 0x20)
                except Exception:
                    count('listener-block-peer-unavailable')
                    return None
                matching = [s for s in active if s.get('callback_peer') == peer]
                if not matching:
                    count('unselected-listener-block-peer')
                    return None
                scope = matching[-1]
                scope['listener_block_frame'] = frame
                scope['listener_block'] = regs['rdi']
            else:
                matching = [s for s in active if s.get('listener_block_frame') == regs['rbp']]
                if not matching:
                    count('unselected-'+action)
                    return None
                scope = matching[-1]
            result = dict(checkin_id=scope['id'], listener=scope['listener'],
                          frame=scope['frame'], peer=scope['callback_peer'],
                          block=scope['listener_block'], block_frame=scope['listener_block_frame'])
            if action == 'listener-block-entry':
                result['boundary'] = 'original listener activity block entry'
            elif action == 'process-lookup-call':
                result.update(receiver=regs['rdi'], receiver_is_null=regs['rdi'] == 0,
                              selector_pointer=regs['rsi'], audit_argument_object=regs['rdx'],
                              audit_argument_object_is_null=regs['rdx'] == 0,
                              dispatch_target=regs['r12'])
                result['selector'] = self.bounded_text(regs['rsi'])
                if scope.get('lookup_pending'):
                    count('pending-outer-dispatch-overwrite')
                if scope.get('method_frames'):
                    count('method-frames-abandoned-at-dispatch-overwrite')
                if scope.get('lower_frames'):
                    count('lower-frames-abandoned-at-dispatch-overwrite')
                retire_resolvers(scope, 'outer-dispatch-overwrite')
                scope['lookup_pending'] = {key:result[key] for key in
                    ('receiver', 'audit_argument_object', 'selector_pointer')}
                scope['method_frames'] = {}
                scope['lower_frames'] = {}
                # Original xpc_connection_get_audit_token fills this exact
                # frame slot. RDX is an Objective-C object, never raw32 bytes.
                try:
                    token = list(struct.unpack('<8I', self.memory(regs['rbp'] - 0xa0, 32)))
                    result.update(original_getter_audit_token=token,
                        matches_fresh_checkin_audit_token=token == scope.get('fresh_audit_token'),
                        matches_observed_client_audit_pid=token[5] == self.metadata.get('client_audit_pid'))
                except Exception as error:
                    result['original_getter_audit_unavailable'] = str(error)
            elif action == 'process-lookup-raw-result':
                result.update(raw_result=regs['rax'], raw_result_is_null=regs['rax'] == 0)
                scope.pop('lookup_pending', None)
                result['method_frames_open_at_outer_return'] = len(scope.pop('method_frames', {}))
                if result['method_frames_open_at_outer_return']:
                    count('method-frames-abandoned-at-outer-return')
                result['lower_frames_open_at_outer_return'] = len(scope.pop('lower_frames', {}))
                if result['lower_frames_open_at_outer_return']:
                    count('lower-frames-abandoned-at-outer-return')
                result['resolver_frames_retired_at_outer_return'] = retire_resolvers(scope, 'outer-return')
            elif action == 'process-lookup-retained-result':
                result.update(retained_result=regs['r12'], retained_result_is_null=regs['r12'] == 0)
            elif action == 'process-lookup-zero-branch':
                result['boundary'] = 'original zero retained-result branch'
            count(action)
            return result
        if action == 'listener-cancel-entry':
            matching = [s for s in scopes.values() if s['selected'] and
                        s.get('callback_active') and s.get('callback_peer') == regs['rdi']]
            if not matching:
                count('unselected-cancel')
                return None
            scope = matching[-1]
            if scope.get('cancel_count', 0) >= 4:
                count('cancel-per-scope-limit')
                return None
            scope['cancel_count'] = scope.get('cancel_count', 0) + 1
            result = dict(checkin_id=scope['id'], listener=scope['listener'],
                          frame=scope['frame'], original_message=scope['message'],
                          peer=regs['rdi'], cancel_entry_rsp=regs['rsp'],
                          cancel_entry_rbp=regs['rbp'], enclosing_frame_observed=False)
            maps = self.maps().splitlines()
            def pc_record(pc):
                row = next((line for line in maps if
                    int(line.split()[0].split('-')[0], 16) <= pc - 1 <
                    int(line.split()[0].split('-')[1], 16)), None)
                item = dict(return_pc=pc, mapping=row)
                if row is None:
                    item['unavailable'] = 'return PC outside saved mappings'
                else:
                    try:
                        item['bytes_before_return'] = self.memory(pc - 32, 48).hex()
                    except Exception as error:
                        item['unavailable'] = str(error)
                return item
            try:
                result['direct_caller'] = pc_record(self.word(regs['rsp']))
            except Exception as error:
                result['direct_caller'] = dict(unavailable=str(error))
            frames, frame, seen = [], regs['rbp'], set()
            # Direct return plus at most15 real RBP-chain return PCs. A failed
            # unwind produces an explicit error rather than an invented frame.
            for index in range(15):
                item = dict(index=index, frame=frame)
                if not frame or frame % 8 or frame in seen:
                    item['unwind_error'] = 'null, unaligned or repeated frame'
                    frames.append(item)
                    break
                seen.add(frame)
                try:
                    following, pc = struct.unpack('<QQ', self.memory(frame, 16))
                except Exception as error:
                    item['unwind_error'] = str(error)
                    frames.append(item)
                    break
                item.update(next=following, caller=pc_record(pc))
                frames.append(item)
                if frame == scope['frame']:
                    result['enclosing_frame_observed'] = True
                    break
                if following <= frame or following - frame > 1024*1024:
                    item['unwind_error'] = 'next frame is not a bounded ascending RBP link'
                    break
                frame = following
            else:
                result['frame_limit_reached'] = True
            result['frames'] = frames
            count('selected-cancel')
            return result
        if action == 'mach-event-entry':
            listener = self.listeners.get(regs['rdi'])
            if listener is None:
                count('unselected-event')
                return None
            frame = regs['rsp'] - 8  # Original push RBP; mov RSP,RBP.
            if frame not in pending and len(pending) >= 64:
                count('pending-event-limit')
                return None
            if frame in pending:
                count('pending-event-overwrite')
            event = dict(listener=regs['rdi'], connection=listener,
                         reason_raw=regs['rsi'], dispatch_message=regs['rdx'],
                         fourth_argument_raw=regs['rcx'] & 0xffffffff, frame=frame)
            pending[frame] = event
            count('selected-event')
            return dict(event=event)
        frame, listener = regs['rbp'], regs['rbx']
        if action == 'checkin-message':
            event = pending.pop(frame, None)
            if not event or event['listener'] != listener or event['dispatch_message'] != regs['r14']:
                count('unmatched-message')
                return None
            if frame in scopes:
                count('scope-collision')
                return None
            self.checkin_sequence += 1
            scope = dict(id=self.checkin_sequence, listener=listener, frame=frame,
                         message=regs['rax'], event=event, selected=True)
            scopes[frame] = scope
            count('begun')
            if self.checkin_sequence > self.metadata.get('maximum_checkins', 64):
                scope['selected'] = False
                count('checkin-limit')
                return None
            capacity = self.word(frame - 0xd0)
            scope['capacity'] = capacity
            if capacity > self.metadata.get('maximum_received_extent', 1024*1024):
                packet = dict(address=regs['rax'], capacity=capacity,
                              unavailable='actual returned extent exceeds capture limit')
                count('extent-limit')
            else:
                packet = self.packet(regs['rax'], capacity, True)
            scope['packet'] = packet
            header = packet.get('header')
            if header and header['id'] != 0x77303074:
                scope['selected'] = False
                count('unexpected-message-id')
                return None
            return dict(checkin_id=scope['id'], listener=listener, frame=frame,
                        message=scope['message'], event=event, packet=packet)
        scope = scopes.get(frame)
        if action == 'checkin-close':
            if scope is None:
                pending.pop(frame, None)
                count('noncheckin-close')
                return None
            if scope['listener'] != listener:
                count('unmatched-close')
                return None
            open_methods = len(scope.get('method_frames', {}))
            open_lower = len(scope.get('lower_frames', {}))
            pending_dispatch = bool(scope.get('lookup_pending'))
            if pending_dispatch:
                count('outer-dispatch-abandoned-at-checkin-close')
            for unused in range(open_methods):
                count('method-frame-abandoned-at-checkin-close')
            for unused in range(open_lower):
                count('lower-frame-abandoned-at-checkin-close')
            open_resolvers = retire_resolvers(scope, 'checkin-close')
            del scopes[frame]
            count('closed')
            return dict(checkin_id=scope['id'], listener=listener, frame=frame,
                        original_message=scope['message'], boundary='common continuation',
                        pending_outer_dispatch_at_close=pending_dispatch,
                        open_method_frames_at_close=open_methods,
                        open_lower_frames_at_close=open_lower,
                        open_resolver_frames_at_close=open_resolvers) if scope['selected'] else None
        if action.startswith('listener-'):
            if not scope or scope['listener'] != listener or not scope['selected']:
                count('unmatched-'+action)
                return None
            result = dict(checkin_id=scope['id'], listener=listener, frame=frame,
                          original_message=scope['message'], peer=regs['r15'])
            if action == 'listener-callback-call':
                if (regs['rdi'] != listener or regs['rsi'] != regs['r15'] or
                        not regs['r15'] or 'callback_peer' in scope):
                    count('unmatched-callback-arguments')
                    return None
                scope['callback_peer'] = regs['r15']
                scope['callback_active'] = True
                result['boundary'] = 'application listener callback call'
                return result
            if scope.get('callback_peer') != regs['r15']:
                count('unmatched-callback-peer')
                return None
            if action == 'listener-callback-return':
                scope['callback_active'] = False
                # The original callback has no boolean return. Its caller
                # compares this actual byte after the callback completes.
                result['post_callback_peer_byte'] = self.memory(regs['r15'] + 0x60, 1)[0]
            elif action == 'listener-invalidation-reason':
                pointer, raw = regs['rax'], bytearray()
                reason = dict(pointer=pointer, terminated=False)
                if pointer:
                    try:
                        for offset in range(self.metadata.get('maximum_reason_bytes', 256)):
                            value = self.memory(pointer + offset, 1)
                            if value == b'\0':
                                reason['terminated'] = True
                                break
                            raw.extend(value)
                        else:
                            reason['truncated'] = True
                    except Exception as error:
                        reason['unavailable'] = str(error)
                        count('reason-read-unavailable')
                else:
                    reason['unavailable'] = 'null copied reason pointer'
                reason.update(bytes=raw.hex(), text=raw.decode(errors='replace'))
                result['copied_invalidation_reason'] = reason
            elif action == 'listener-resumed':
                result['boundary'] = 'post-callback zero-byte branch after original resume'
            elif action == 'listener-rejected':
                result['boundary'] = 'post-callback nonzero-byte listener rejection branch'
            else:
                raise ValueError('unknown listener action: ' + action)
            count(action)
            return result
        if not scope or scope['listener'] != listener or scope['message'] != regs['r14']:
            count('unmatched-'+action)
            return None
        if not scope['selected']:
            return None
        result = dict(checkin_id=scope['id'], listener=listener, frame=frame,
                      message=scope['message'])
        if action == 'peer-requirement-result':
            result['al'] = regs['rax'] & 0xff
            return result
        packet = scope['packet']
        trailer = packet.get('trailer', {})
        pointer = regs['rax']
        result['audit_pointer'] = pointer
        expected = scope['message'] + trailer.get('offset', 0) + 20
        if ('audit_token' in trailer and pointer == expected and
                pointer + 32 <= scope['message'] + scope['capacity']):
            result['audit_token'] = list(struct.unpack('<8I', self.memory(pointer, 32)))
            scope['fresh_audit_token'] = result['audit_token']
            result['matches_earlier_packet_audit_token'] = result['audit_token'] == trailer['audit_token']
            result['matches_observed_client_audit_pid'] = (
                self.metadata.get('client_audit_pid') == result['audit_token'][5])
        else:
            result['audit_unavailable'] = 'actual pointer or complete trailer outside validated returned extent'
            count('audit-unavailable')
        return result

    def _capture(self, action, regs, thread):
        thread = tuple(thread)
        calls = self.calls.setdefault(thread, [])
        if action in ('mach-event-entry', 'checkin-message', 'peer-requirement-result',
                      'checkin-audit-pointer', 'checkin-close') or action.startswith((
                          'listener-', 'process-lookup-', 'method-lookup-', 'lower-lookup-',
                          'resolver-lookup-', 'properties-service-')):
            return self.handler_capture(action, regs, thread)
        if action == 'connection-created':
            channel = regs['rax']
            if channel not in self.channels and len(self.channels) >= self.metadata.get('maximum_channels', 64):
                self.suppressed[action] = self.suppressed.get(action, 0) + 1
                return None
            item = dict(channel=channel, object=regs['r12'], name=self.string(regs['r15']))
            self.listeners.pop(regs['r12'], None)
            self.channels[channel] = item
            return item
        if action == 'channel-connect':
            channel, receive = regs['rdi'], regs['rsi'] & 0xffffffff
            if channel not in self.channels:
                self.suppressed[action] = self.suppressed.get(action, 0) + 1
                return None
            if receive not in (0, 0xffffffff):
                self.receive_ports.add(receive)
            connection = self.channels[channel]
            if (self.metadata.get('checkin_listener_name') is not None and
                    connection['name'] == self.metadata['checkin_listener_name'] and
                    receive not in (0, 0xffffffff) and
                    self.activation_receives.get(connection['name']) == receive):
                self.listeners[connection['object']] = dict(**connection, receive_port=receive)
            return dict(channel=channel, connection=self.channels[channel], receive_port=receive,
                        send_port=regs['rdx'] & 0xffffffff, checkin_message=regs['rcx'],
                        caller=self.caller(regs))
        if action == 'activate-entry':
            if self.sequence >= self.metadata.get('maximum_activations', 64):
                calls.append(None)
                self.suppressed[action] = self.suppressed.get(action, 0) + 1
                return None
            self.sequence += 1
            call = dict(id=self.sequence, kind='activate', name=self.string(regs['rdi']),
                        type=regs['rsi'] & 0xffffffff, handle=regs['rdx'], flags=regs['rcx'],
                        output_port_address=regs['r8'], non_launching_address=regs['r9'],
                        caller=self.caller(regs))
            calls.append(call)
            return dict(call=call)
        if action in ('checkin-entry', 'lookup-entry'):
            kind = action.split('-')[0]
            name = self.string(regs['rsi'] if kind == 'checkin' else regs['rdi'])
            if name not in self.metadata['service_names']:
                calls.append(None)
                self.suppressed[action] = self.suppressed.get(action, 0) + 1
                return None
            self.sequence += 1
            call = dict(id=self.sequence, kind=kind, name=name,
                        caller=self.caller(regs))
            if kind == 'checkin':
                call.update(bootstrap_port=regs['rdi'] & 0xffffffff,
                            output_port_address=regs['rdx'], flags=regs['r8'])
            else:
                call.update(type=regs['rsi'] & 0xffffffff, handle=regs['rdx'],
                    lookup_handle=regs['rcx'], flags=regs['r9'],
                    instance_address=regs['r8'],
                    output_port_address=self.word(regs['rsp'] + 16),
                    non_launching_address=self.word(regs['rsp'] + 24))
            calls.append(call)
            return dict(call=call)
        intervals = self.service_intervals.get(thread, [])
        active = calls[-1] if calls else intervals[-1] if intervals else None
        if action in ('checkin-result', 'lookup-result', 'activate-result'):
            call = calls.pop() if calls else None
            if call is None:
                return None
            expected = action.split('-')[0]
            if call['kind'] != expected:
                raise ValueError('bootstrap return does not match active call')
            status = signed32(regs['r15'] if expected == 'lookup' else regs['r12'])
            result = dict(call_id=call['id'], kind=expected, name=call['name'],
                          result=status, port_read=False)
            pointer = call['output_port_address']
            if status == 0 and pointer:
                port = struct.unpack('<I', self.memory(pointer, 4))[0]
                result.update(port_read=True, port=port,
                              output_port_address=pointer)
                if port:
                    self.known_ports.add(port)
                    if expected in ('checkin', 'activate'):
                        self.receive_ports.add(port)
                    if expected == 'activate':
                        self.activation_receives[call['name']] = port
            return result
        if action == 'mach-entry':
            options = regs['rsi'] & 0xffffffff
            if not active and not self.known_ports and not self.metadata.get('observe_listener_receives'):
                self.messages.setdefault(thread, []).append(None)
                return None
            packet = self.packet(regs['rdi'], regs['rdx'] & 0xffffffff) if options & 1 else None
            known_send = bool(packet and packet.get('header', {}).get('remote') in self.known_ports)
            observe_receive = bool(options & 2 and self.metadata.get('observe_listener_receives'))
            selected = bool(active or known_send)
            if not selected and not observe_receive:
                self.messages.setdefault(thread, []).append(None)
                return None
            record = dict(options=options, send_size=regs['rdx'] & 0xffffffff,
                receive_size=regs['rcx'] & 0xffffffff, receive_port=regs['r8'] & 0xffffffff,
                send_address=regs['rdi'], receive_address=self.word(regs['rsp'] + 16) or regs['rdi'],
                call_id=active['id'] if active else None, selected=selected,
                matches_returned_local_send_name=known_send)
            self.messages.setdefault(thread, []).append(record)
            return dict(**record, packet=packet, caller=self.caller(regs)) if selected else None
        if action == 'mach-result':
            messages = self.messages.setdefault(thread, [])
            record = messages.pop() if messages else None
            if record is None:
                return None
            status = signed32(regs['rax'])
            packet = None
            if status == 0 and record['options'] & 2:
                packet = self.packet(record['receive_address'], record['receive_size'], True)
            local = packet.get('header', {}).get('local') if packet else None
            receive_names = self.receive_ports if self.metadata.get('receive_seeded_only') else self.known_ports
            known_receive = bool(packet and local in receive_names)
            if not record['selected'] and not known_receive:
                self.suppressed[action] = self.suppressed.get(action, 0) + 1
                return None
            audit = (packet or {}).get('trailer', {}).get('audit_token')
            expected_pid = self.metadata.get('client_audit_pid')
            matches_client = bool(audit and expected_pid is not None and audit[5] == expected_pid)
            if not record['selected'] and known_receive and not matches_client:
                count = self.nonclient_receives.get(local, 0)
                self.nonclient_receives[local] = count + 1
                if count >= self.metadata.get('maximum_nonclient_receives_per_port', 8):
                    self.suppressed['nonclient-receive-limit'] = self.suppressed.get('nonclient-receive-limit', 0) + 1
                    return None
            return dict(**record, result=status, packet=packet,
                        matches_returned_local_receive_name=known_receive,
                        matches_observed_client_audit_pid=matches_client)
        if not active:
            self.suppressed[action] = self.suppressed.get(action, 0) + 1
            return None
        result = dict(call_id=active['id'], name=active['name'])
        if action == 'port-extracted':
            result['port'] = regs['rax'] & 0xffffffff
        elif action == 'interface-entry':
            result.update(routine=regs['rdi'] & 0xffffffff,
                          request=regs['rsi'], response_slot=regs['rdx'], flags=regs['rcx'])
        elif action == 'interface-pipe-call':
            result.update(pipe=regs['rdi'], routine=regs['rsi'] & 0xffffffff,
                          request=regs['rdx'], response_slot=regs['rcx'], flags=regs['r8'])
        elif action == 'interface-pipe-result':
            result['result'] = signed32(regs['rax'])
        elif action == 'interface-error-result':
            result['error'] = struct.unpack('<q', struct.pack('<Q', regs['rax']))[0]
        elif action == 'interface-result':
            result['result'] = signed32(regs['r14'])
        else:
            raise ValueError('unknown bootstrap action: ' + action)
        return result

    def summary(self):
        return dict(calls_begun=self.sequence, observed_returned_local_ports=sorted(self.known_ports),
                    observed_receive_names=sorted(self.receive_ports), channels=list(self.channels.values()),
                    budget=self.budget,
                    service_calls_begun=self.service_sequence,
                    remaining_service_intervals={str(k):v for k,v in self.service_intervals.items() if v},
                    checkin_handler=dict(counts=self.handler_counts,
                        pending_outer_dispatches={str(k):sum(bool(s.get('lookup_pending')) for s in v.values())
                            for k,v in self.checkins.items() if any(s.get('lookup_pending') for s in v.values())},
                        remaining_method_frames={str(k):sum(len(s.get('method_frames', {})) for s in v.values())
                            for k,v in self.checkins.items() if any(s.get('method_frames') for s in v.values())},
                        pending_lower_dispatches={str(k):sum(bool(m.get('lower_pending'))
                            for s in v.values() for m in s.get('method_frames', {}).values())
                            for k,v in self.checkins.items() if any(m.get('lower_pending')
                                for s in v.values() for m in s.get('method_frames', {}).values())},
                        remaining_lower_frames={str(k):sum(len(s.get('lower_frames', {})) for s in v.values())
                            for k,v in self.checkins.items() if any(s.get('lower_frames') for s in v.values())},
                        pending_resolver_dispatches={str(k):sum(bool(lower.get('resolver_pending'))
                            for s in v.values() for lower in s.get('lower_frames', {}).values())
                            for k,v in self.checkins.items() if any(lower.get('resolver_pending')
                                for s in v.values() for lower in s.get('lower_frames', {}).values())},
                        remaining_resolver_frames={str(k):sum(len(s.get('resolver_frames', {})) for s in v.values())
                            for k,v in self.checkins.items() if any(s.get('resolver_frames') for s in v.values())},
                        pending_properties_dispatches={str(k):sum(bool(entry.get('properties_pending'))
                            for s in v.values() for entry in s.get('resolver_frames', {}).values())
                            for k,v in self.checkins.items() if any(entry.get('properties_pending')
                                for s in v.values() for entry in s.get('resolver_frames', {}).values())},
                        remaining_properties_frames={str(k):sum(len(s.get('properties_frames', {})) for s in v.values())
                            for k,v in self.checkins.items() if any(s.get('properties_frames') for s in v.values())},
                        remaining_scopes={str(k):len(v) for k,v in self.checkins.items() if v},
                        pending_event_contexts_without_checkin={str(k):list(v.values())
                            for k,v in self.pending_events.items() if v},
                        observed_listeners=list(self.listeners.values())),
                    port_scope='task-local returned names; current right lifetime and remote object identity unproved',
                    suppressed=self.suppressed,
                    remaining_calls={str(k): len(v) for k, v in self.calls.items() if v})
