"""Render the r30 read-only LaunchServices transport observer.

The selected invocation is bracketed by its active original stack frames.
Only hardware sites rotate; the observer never calls into the inferior.
"""
import inspect
import json
from pathlib import Path
import struct
import time

from tools.observe_launchservices_store import StoreCapture, default_config as store_config
from tools.observe_launchservices_store import render_gdb as render_store


def default_config():
    config = store_config()
    config.pop('cached_peer')
    fn = '/RuntimeRoot/System/Library/Frameworks/Foundation.framework/Foundation'
    xpc = '/RuntimeRoot/usr/lib/system/libxpc.dylib'
    dispatch = '/RuntimeRoot/usr/lib/system/libdispatch.dylib'
    kernel = '/usr/lib/system/libsystem_kernel.dylib'
    adapter = '/usr/lib/system/libxsim_kernel.dylib'
    config['images'][dispatch] = dict(path=str(Path(config['images'][xpc]['path']).with_name('libdispatch.dylib')),
        sha256='c8916ca8cc53d106df692b89a087324a6ce0b7b74e0772d95b6f1fbf3351c459', text_vm=0, fat_offset=16384)
    config['images'][kernel] = dict(path='/usr/libexec/darling/usr/lib/system/libsystem_kernel.dylib',
        sha256='98906c79be0171ba5c5f10ed5462ec9083edc0c75898cd311e0d5fb364cc1d69', text_vm=0, fat_offset=0)
    config['images'][adapter] = dict(path='/mnt/DATA/xsim-linux-cache/bootstrap-v83-overlay/usr/lib/system/libxsim_kernel.dylib',
        sha256='9812f758d214853deadc3b0c3d6fb4178ac7381d603daa7b49c61e029e0a2d9b', text_vm=0, fat_offset=0)
    config['transport_sites'] = {
        'foundation_send': [fn, 0xb6f5a2], 'serialized': [xpc, 0xdda2],
        'dispatch_before': [xpc, 0xde18], 'xpc_return': [xpc, 0xde1d],
        'send_enter': [dispatch, 0x209ca], 'send_call': [dispatch, 0x20d84],
        'send_return': [dispatch, 0x20d89], 'receive_call': [dispatch, 0x1cb46],
        'receive_return': [dispatch, 0x1cb4b]}
    config['typed_call_return'] = [fn, 0xb6e6a6]
    config['typed_entry_return'] = [fn, 0xb83f10]
    config['proxy_forward_return'] = [config['original_image'], 0xfa5b6]
    config['xpc_call_return'] = [fn, 0xb701c0]
    config['foundation_call_return'] = [fn, 0xb6f5a7]
    config['receive_frame_return'] = [dispatch, 0x1cf39]
    config['receive_wrapper_return'] = [xpc, 0xde1d]
    config['bindings'] = {
        'send': dict(slot=[dispatch, 0x451f0], target=[adapter, 0xfd0]),
        'receive': dict(slot=[dispatch, 0x451e8], target=[kernel, 0x3e1a0])}
    config['layout_guards'] = [[fn, 0xb835cb], [fn, 0xb836ec],
        [xpc, 0x1b0ed], [xpc, 0x145f], [dispatch, 0x1f865],
        [config['original_image'], 0xfa592], [config['original_image'], 0xfa824],
        [fn, 0xb6ea0f], [fn, 0xb6f917], [xpc, 0xcc8a], [xpc, 0xdf0b],
        [xpc, 0x1adf4], [xpc, 0x1aa6b], [dispatch, 0x3bbd6],
        [dispatch, 0x3bbd0], [adapter, 0xfd0], [kernel, 0x3e1a0],
        [fn, 0xb83f10], [config['original_image'], 0xfa5b6], [fn, 0xb6f596]]
    return config


class TransportCapture:
    def __init__(self, config, memory, resolve, validate, active_registers):
        self.config, self.memory, self.resolve = config, memory, resolve
        self.active_registers = active_registers
        self.binding_validations = []
        self.layout_validations = [validate(*site) for site in config.get('layout_guards', [])]
        self.store = StoreCapture(config, memory, resolve, validate)
        self.selected = None
        self.phase = 'selection'
        self.next_sites = list(config['sites'])
        self.emitted = self.rejected = self.processing_ns = 0
        self.sends, self.receives = [], []
        self.send_active = self.receive_active = None

    def word(self, address):
        return struct.unpack('<Q', self.memory(address, 8))[0]

    def u32(self, address):
        return struct.unpack('<I', self.memory(address, 4))[0]

    def chain(self, r):
        result, frame = [], r['rbp']
        for _ in range(64):
            previous, returned = struct.unpack('<QQ', self.memory(frame, 16))
            result.append(dict(frame=frame, previous=previous, returned=returned))
            if previous <= frame or previous - frame > 1048576:
                break
            frame = previous
        return result

    def live(self, require_xpc=False):
        selected = self.selected
        regs = self.active_registers(selected['thread'])
        chain = self.chain(regs)
        typed = next((f for f in chain if f['frame'] == selected['typed_frame']), None)
        if not typed or typed['returned'] != selected['typed_return'] or typed['previous'] != selected['typed_previous']:
            raise ValueError('Selected typed invocation is not on the current LWP frame chain')
        forward = next((f for f in chain if f['frame'] == selected['typed_previous']), None)
        if not forward or forward['returned'] != self.resolve(*self.config['proxy_forward_return']):
            raise ValueError('Original proxy forwarding caller is not on the current frame chain')
        if 'foundation_frame' in selected:
            frame = next((f for f in chain if f['frame'] == selected['foundation_frame']), None)
            if not frame or frame['returned'] != self.resolve(*self.config['typed_call_return']):
                raise ValueError('Selected Foundation invocation is no longer active')
            if self.word(selected['foundation_frame']-0x960) != selected['dictionary']:
                raise ValueError('Foundation no longer owns the selected dictionary')
            if self.word(selected['proxy']+8) != selected['connection'] or self.word(selected['connection']+8) != selected['xpc']:
                raise ValueError('Proxy/NSXPC/XPC ownership chain changed')
        if require_xpc:
            frame = next((f for f in chain if f['frame'] == selected['xpc_frame']), None)
            if not frame or frame['returned'] != selected['xpc_return_pc']:
                raise ValueError('Selected synchronous XPC frame is no longer active')
            if self.word(selected['serializer']+0x18) != selected['message']:
                raise ValueError('Serializer no longer owns the selected message')
        return chain

    def binding(self, name):
        if name not in self.config.get('bindings', {}):
            return None
        spec = self.config['bindings'][name]
        slot, expected = self.resolve(*spec['slot']), self.resolve(*spec['target'])
        actual = self.word(slot)
        record = dict(name=name, slot=slot, actual=actual, expected=expected, equal=actual==expected)
        self.binding_validations.append(record)
        if actual != expected:
            raise ValueError('Current imported transport binding differs: ' + repr(record))
        return record

    def header(self, address, bound):
        if bound < 24:
            raise ValueError('Header allocation/capacity is smaller than 24 bytes')
        raw = self.memory(address, 24)
        bits, size, remote, local, voucher, msgid = struct.unpack('<6I', raw)
        result = dict(address=address, bytes=raw.hex(), bits=bits, size=size,
                      remote_port=remote, local_port=local, voucher_port=voucher,
                      id=msgid, signed_id=struct.unpack('<i',raw[20:24])[0],
                      remote_disposition=bits & 31,
                      local_disposition=(bits >> 8) & 31,
                      voucher_disposition=(bits >> 16) & 31,
                      complex=bool(bits & 0x80000000), valid=24 <= size <= bound)
        if 24 <= size <= bound:
            result['message_bytes'] = self.memory(address, min(size,65536)).hex()
            result['truncated'] = size > 65536
        else:
            result['body_unavailable'] = 'Size exceeds the supplied allocation/capacity or is smaller than the header'
        return result

    def dispatch_header(self, message):
        mode = self.u32(message + 0x48)
        return (self.word(message + 0x58) if mode else message + 0x58), self.word(message + 0x50)

    def capture(self, name, r, thread):
        if self.emitted >= self.config.get('max_events', 96):
            self.phase = 'event-cap'
            return dict(event_cap=True, limit=self.config.get('max_events', 96),
                        unix_time=time.time())
        start = time.monotonic_ns()
        try:
            result = self._capture(name, r, tuple(thread))
        finally:
            self.processing_ns += time.monotonic_ns() - start
        if result is not None:
            self.emitted += 1
            result.update(site=name, phase=self.phase, unix_time=time.time(),
                          monotonic_ns=time.monotonic_ns(), thread=list(thread),
                          registers=r, reader_ns=time.monotonic_ns()-start)
        return result

    def _capture(self, name, r, thread):
        if name in self.config['sites']:
            if name == 'request' and self.selected:
                return None
            value = self.store._capture(name, r, thread)
            if value is None:
                return None
            if name == 'request':
                if not value.get('lifetime') or value['lifetime'].get('service') != 'com.apple.lsd.mapdb':
                    return dict(unselected_request=value)
                flags = self.u32(r['rdi']+0x24)
                if flags & 0x40:
                    raise ValueError('Selected NSXPC connection uses the unsupported external variant: flags=%#x' % flags)
                self.selected = dict(request=value, thread=thread, connection=r['rdi'],
                    nsxpc_flags=flags, connection_variant='normal',
                    proxy=r['rcx'], xpc=self.word(r['rdi']+8), typed_frame=r['rsp']-8,
                    typed_return=self.word(r['rsp']), typed_previous=r['rbp'])
                expected = self.resolve(*self.config['typed_entry_return'])
                if self.selected['typed_return'] != expected:
                    raise ValueError('Typed immediate return differs: observed=%#x expected=%#x' % (self.selected['typed_return'], expected))
                if self.word(r['rbp']+8) != self.resolve(*self.config['proxy_forward_return']):
                    raise ValueError('Original forwarding frame does not return to the selected CoreServices caller')
                self.phase = 'typed-request'
                self.next_sites = ['foundation_send', 'completion', 'connection_dealloc']
                return dict(selected=self.selected)
            if name == 'connection_dealloc' and self.selected and r['rdi'] == self.selected['connection']:
                self.phase = 'selected-connection-deallocated'
                self.next_sites = ['completion']
            return dict(store=value)
        s = self.selected
        if not s:
            return None
        if name == 'foundation_send':
            if thread != s['thread'] or r['r12'] != s['connection'] or r['r13'] != s['proxy']:
                return None
            chain = self.live()
            assert self.word(r['rbp']) == s['typed_frame']
            assert self.word(r['rbp']+8) == self.resolve(*self.config['typed_call_return'])
            assert not self.u32(s['connection']+0x24) & 0x40
            assert r['rdi'] == s['xpc'] == self.word(s['connection']+8)
            assert r['rsi'] == r['r14'] and r['rsi']
            assert self.word(s['proxy']+8) == s['connection']
            assert self.word(r['rbp']-0x960) == r['rsi']
            s.update(dictionary=r['rsi'], foundation_frame=r['rbp'])
            self.phase = 'foundation-synchronous-call'
            self.next_sites = ['serialized', 'completion', 'connection_dealloc']
            return dict(chain=chain, dictionary=s['dictionary'], xpc=s['xpc'])
        if name == 'serialized':
            if thread != s['thread'] or r['r15'] != s['xpc'] or r['rbx'] != s['dictionary']:
                return None
            chain = self.live()
            assert any(f['frame'] == s['foundation_frame'] for f in chain)
            assert self.word(r['rbp']+8) == self.resolve(*self.config['xpc_call_return'])
            wrapper = self.word(r['rbp'])
            assert self.word(wrapper) == s['foundation_frame']
            assert self.word(wrapper+8) == self.resolve(*self.config['foundation_call_return'])
            message = self.word(r['r14']+0x18)
            header, length = self.dispatch_header(message)
            assert header == r['rax']
            s.update(serializer=r['r14'], message=message, header=header,
                     xpc_frame=r['rbp'], xpc_return_pc=self.word(r['rbp']+8))
            self.phase = 'serialized-message'
            self.next_sites = ['dispatch_before', 'completion', 'connection_dealloc']
            return dict(chain=chain, serializer=s['serializer'], message=message,
                        allocation_length=length, provisional_header=self.header(header,length))
        if name == 'dispatch_before':
            if thread != s['thread'] or r['rbp'] != s['xpc_frame']:
                return None
            chain = self.live(True)
            assert r['r15'] == s['xpc'] and r['r14'] == s['serializer']
            assert self.word(r['rbp']-0x38) == s['dictionary']
            assert r['r13'] == r['rsi'] == s['message'] == self.word(s['serializer']+0x18)
            assert r['rdi'] == self.word(s['xpc']+0x98)
            assert r['r8'] == r['rbp']-0x40 and r['r9'] == r['rbp']-0x2c
            assert r['rdx'] == r['rcx'] == 0
            s.update(channel=r['rdi'], reason_out=r['r8'], error_out=r['r9'])
            self.phase = 'dispatch-call'
            self.next_sites = ['xpc_return', 'send_enter', 'receive_call', 'completion']
            return dict(chain=chain, message=s['message'], channel=s['channel'],
                        reason_out=s['reason_out'], error_out=s['error_out'])
        if name == 'send_enter':
            if r['rdi'] != s['channel'] or r['rsi'] != s['message']:
                return None
            if thread != s['thread']:
                self.rejected += 1
                return dict(unmatched=True, reason='Cross-thread handoff was not observed', message=r['rsi'])
            chain = self.live(True)
            self.send_active = dict(thread=thread, frame=r['rsp']-8,
                                    return_pc=self.word(r['rsp']), entry_chain=chain)
            self.next_sites = ['xpc_return', 'send_call', 'receive_call', 'completion']
            return dict(send_invocation=self.send_active)
        if name == 'send_call':
            a = self.send_active
            if not a or thread != a['thread'] or r['rbp'] != a['frame']:
                return None
            chain = self.live(True)
            assert self.word(r['rbp']+8) == a['return_pc']
            assert r['r14'] == s['message'] and r['rbx'] == s['header']
            header, length = self.dispatch_header(s['message'])
            assert header == r['rbx'] and self.word(r['rdi']) == header
            a.update(header=self.header(header,length), vectors_address=r['rdi'],
                     vectors=self.memory(r['rdi'], 48).hex(),
                     stack_arguments=self.memory(r['rsp'], 16).hex(),
                     packed_arguments={k:r[k] for k in ('rdi','rsi','rdx','rcx','r8','r9')},
                     call_unix_time=time.time(), allocation_length=length,
                     binding=self.binding('send'))
            self.sends.append(dict(a))
            self.phase = 'actual-transport-call'
            self.next_sites = ['xpc_return', 'send_return', 'receive_call', 'completion']
            return dict(chain=chain, send=dict(a), attempt=len(self.sends))
        if name == 'send_return':
            a = self.send_active
            if not a or thread != a['thread'] or r['rbp'] != a['frame']:
                return None
            chain = self.live(True)
            result = r['rax'] & 0xffffffff
            self.sends[-1].update(raw_transport_result=result, return_unix_time=time.time())
            self.next_sites = ['xpc_return', 'send_call', 'receive_call', 'completion']
            return dict(chain=chain, raw_transport_result=result, attempt=len(self.sends),
                        meaning='Actual transport return, separate from reply receipt or completion')
        if name == 'receive_call':
            if thread != s['thread']:
                return None
            wrapper = self.word(r['rbp'])
            if (self.word(r['rbp']+8) != self.resolve(*self.config['receive_frame_return'])
                    or self.word(wrapper+8) != self.resolve(*self.config['receive_wrapper_return'])
                    or self.word(wrapper) != s['xpc_frame']):
                self.rejected += 1
                return None
            chain = self.live(True)
            assert self.word(r['rbp']-0x58) == s['channel']
            self.receive_active = dict(thread=thread, frame=r['rbp'],
                frame_return=self.word(r['rbp']+8), buffer=r['rdi'], options=r['rsi'] & 0xffffffff,
                send_size=r['rdx'] & 0xffffffff, capacity=r['rcx'] & 0xffffffff,
                receive_name=r['r8'] & 0xffffffff, timeout=r['r9'] & 0xffffffff,
                notify=self.u32(r['rsp']), call_unix_time=time.time(), binding=self.binding('receive'))
            assert r['rdi'] == r['r12'] and r['rdx'] == 0
            self.receives.append(dict(self.receive_active))
            send_site = 'send_call' if self.send_active else 'send_enter'
            self.next_sites = ['xpc_return', send_site, 'receive_return', 'completion']
            self.phase = 'receive-pending'
            return dict(chain=chain, receive=dict(self.receive_active), attempt=len(self.receives))
        if name == 'receive_return':
            a = self.receive_active
            if not a or thread != a['thread'] or r['rbp'] != a['frame']:
                return None
            chain = self.live(True)
            assert self.word(r['rbp']+8) == a['frame_return']
            assert r['r12'] == a['buffer'] and r['r14'] == a['capacity']
            result = r['rax'] & 0xffffffff
            value = dict(raw_receive_result=result, attempt=len(self.receives), chain=chain)
            if result == 0:
                value['reply_header'] = self.header(a['buffer'],a['capacity'])
                size = value['reply_header']['size']
                if not value['reply_header']['valid']:
                    value['decoding_error'] = 'Received header size is outside the saved capacity'
                offset = (size+3) & ~3
                if 24 <= size <= a['capacity']-8 and offset+8 <= a['capacity']:
                    trailer = a['buffer']+offset
                    typ, length = struct.unpack('<II', self.memory(trailer, 8))
                    value['trailer'] = dict(type=typ, size=length)
                    if 8 <= length <= 256 and offset+length <= a['capacity']:
                        raw = self.memory(trailer, length)
                        value['trailer']['bytes'] = raw.hex()
                        if typ != 0:
                            value['trailer']['decoding_error'] = 'Unsupported trailer format'
                        else:
                            if length >= 12:
                                value['trailer']['sequence'] = struct.unpack_from('<I', raw, 8)[0]
                            if length >= 20:
                                value['trailer']['security_words'] = list(struct.unpack_from('<2I', raw, 12))
                            if length >= 52:
                                value['trailer']['audit_words'] = list(struct.unpack_from('<8I', raw, 20))
                    else:
                        value['trailer']['decoding_error'] = 'Trailer size is outside the saved capacity'
            self.receives[-1].update(value, return_unix_time=time.time())
            self.receive_active = None
            send_site = 'send_call' if self.send_active else 'send_enter'
            self.next_sites = ['xpc_return', send_site, 'receive_call', 'completion']
            return value
        if name == 'xpc_return':
            if thread != s['thread'] or r['rbp'] != s['xpc_frame']:
                return None
            chain = self.live(True)
            self.phase = 'dispatch-returned'
            self.next_sites = ['completion', 'connection_dealloc']
            return dict(chain=chain, reply_dispatch_message=r['rax'],
                reason=self.word(s['reason_out']), mach_error=self.u32(s['error_out']),
                meaning='Dispatch synchronous API result; typed completion remains separate')
        raise ValueError('Unexpected transport site ' + name)

    def summary(self):
        return dict(phase=self.phase, selected=self.selected, sends=self.sends,
                    receives=self.receives, emitted=self.emitted, rejected=self.rejected,
                    reader_ns_lower_bound=self.processing_ns, store=self.store.summary(),
                    layout_validations=self.layout_validations,
                    binding_validations=self.binding_validations,
                    send_coverage='Selected synchronous send frame and its retries; cross-thread handoffs and different send frames remain unjoined',
                    aggregate_pause='unknown; reader work and rotation intervals exclude other GDB overhead')


SITE_ENGINE = '''
active_sites = {}
def active_registers(ptid):
    original = gdb.selected_thread()
    target = next(t for t in gdb.selected_inferior().threads() if tuple(t.ptid) == tuple(ptid))
    try:
        target.switch()
        return {r:int(gdb.parse_and_eval('$'+r)) & ((1<<64)-1) for r in ('rbp','rsp')}
    finally:
        original.switch()
class Site(gdb.Breakpoint):
    def __init__(self, name, spec, captures=()):
        address = resolve(spec)
        suffix = spec[1]
        from tools.observer_mapped_image import checked_image_site
        checked = TARGET['checked_mapped_images'][suffix]
        validation = checked_image_site(gdb.selected_inferior().pid, maps(), suffix,
            address, checked['sha256'], memory, checked.get('aliases', []))
        state.setdefault('mapped_site_validations', {})[name] = validation
        emit('LOGGER_MAPPED_SITE', dict(name=name, **validation))
        super().__init__('*%#x' % address, type=gdb.BP_HARDWARE_BREAKPOINT, internal=True)
        self.name = name
    def stop(self):
        begun = time.monotonic_ns()
        try:
            regs = {r:int(gdb.parse_and_eval('$'+r)) & ((1<<64)-1) for r in
                ('rdi','rsi','rdx','rcx','r8','r9','rax','rbx','rbp','rsp','r12','r13','r14','r15')}
            value = launchservices_store.capture(self.name, regs, tuple(gdb.selected_thread().ptid))
            if value is None:
                state['suppressed_reader_ns'] = state.get('suppressed_reader_ns', 0) + time.monotonic_ns()-begun
                return False
            state['sites'].append(value)
            emit('LOGGER_SITE', value)
            if value.get('event_cap'):
                state['capture_cap'] = value
                return True
            state['rotation_pending'] = True
            state['manual_stop_started_ns'] = begun
            return True
        except Exception as error:
            state['observer_error'] = repr(error)
            failure = dict(name=self.name, error=repr(error), registers=regs,
                           unix_time=time.time())
            try:
                failure['frame_chain'] = launchservices_store.chain(regs)
            except Exception as frame_error:
                failure['frame_chain_error'] = repr(frame_error)
            state['observer_failure'] = failure
            emit('LOGGER_SITE_ERROR', failure)
            return True
def rotate():
    requested = launchservices_store.next_sites
    assert len(requested) <= 4 and len(set(requested)) == len(requested)
    for name in list(active_sites):
        if name not in requested:
            active_sites.pop(name).delete()
    for name in requested:
        if name not in active_sites:
            suffix, vm = ALL_SITES[name]
            image = CONFIG['images'][suffix]
            active_sites[name] = Site(name, ['image',suffix,vm,image['text_vm'],image['fat_offset']])
    state.setdefault('rotations', []).append(dict(sites=list(active_sites), unix_time=time.time()))
    if 'manual_stop_started_ns' in state:
        interval = time.monotonic_ns()-state.pop('manual_stop_started_ns')
        state['accepted_stop_work_ns_lower_bound'] = state.get('accepted_stop_work_ns_lower_bound',0)+interval
'''


def render_gdb(config=None):
    config = config or default_config()
    text = render_store(config)
    # Reuse the tested signal-delivery, fault and detach loop with a small
    # replacement site engine. No software breakpoints exist in either phase.
    start = text.index('class Site(gdb.Breakpoint):')
    end = text.index('def compute_slide():', start)
    text = text[:start] + SITE_ENGINE + '\n' + text[end:]
    start = text.index('def armed():')
    end = text.index('def stopped(event):', start)
    text = text[:start] + 'def armed():\n    rotate()\n    return len(active_sites)\n' + text[end:]
    setup = inspect.getsource(TransportCapture) + '\nALL_SITES = dict(CONFIG["sites"], **CONFIG["transport_sites"])\n'
    text = text.replace('launchservices_store = StoreCapture(CONFIG, memory, resolve_ls, validate_ls)',
        setup + '    launchservices_store = TransportCapture(CONFIG, memory, resolve_ls, validate_ls, lambda ptid: active_registers(ptid))')
    # The injected class and all-site table belong at Python top level.
    text = text.replace('    class TransportCapture:', 'class TransportCapture:')
    text = text.replace('    launchservices_store = TransportCapture(', 'launchservices_store = TransportCapture(')
    initialization = 'launchservices_store = TransportCapture(CONFIG, memory, resolve_ls, validate_ls, lambda ptid: active_registers(ptid))'
    assert initialization in text
    text = text.replace(initialization, 'launchservices_store = None')
    text = text.replace('    count = armed()', '    ' + initialization + '\n    count = armed()')
    marker = "        if state.get('completed_site'):"
    text = text.replace(marker, "        if state.get('capture_cap'):\n            state.update(outcome='event-cap', reason='configured event cap reached')\n            break\n        if state.get('observer_error'):\n            state.update(outcome='observer-error', reason=state['observer_error'])\n            break\n        if state.pop('rotation_pending', False):\n            rotate()\n            continue\n" + marker)
    text = text.replace("    state['reason'] = 'observer-error: ' + repr(error)",
        "    state.update(outcome='observer-error', reason=repr(error), observer_error=repr(error))")
    return text
