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

    def _capture(self, action, regs, thread):
        thread = tuple(thread)
        calls = self.calls.setdefault(thread, [])
        if action == 'connection-created':
            channel = regs['rax']
            if channel not in self.channels and len(self.channels) >= self.metadata.get('maximum_channels', 64):
                self.suppressed[action] = self.suppressed.get(action, 0) + 1
                return None
            item = dict(channel=channel, object=regs['r12'], name=self.string(regs['r15']))
            self.channels[channel] = item
            return item
        if action == 'channel-connect':
            channel, receive = regs['rdi'], regs['rsi'] & 0xffffffff
            if channel not in self.channels:
                self.suppressed[action] = self.suppressed.get(action, 0) + 1
                return None
            if receive not in (0, 0xffffffff):
                self.receive_ports.add(receive)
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
        active = calls[-1] if calls else None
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
                    port_scope='task-local returned names; current right lifetime and remote object identity unproved',
                    suppressed=self.suppressed,
                    remaining_calls={str(k): len(v) for k, v in self.calls.items() if v})
