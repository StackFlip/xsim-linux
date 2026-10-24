"""Observe original CA display-state messages and memory exports without writes.

Each role uses four hardware caller sites. Port names are task-local. A server
handler scope links its own export and reply; it does not invent a cross-task
port identity or an entitlement result.
"""
import struct
from pathlib import Path

from tools.observe_logger_reader import render_script

IMAGE = '/RuntimeRoot/System/Library/Frameworks/QuartzCore.framework/QuartzCore'
SHA256 = '548b9d4ae89c727c43d76d24d3c902fa502545d449984ba66d6534f7eab9561b'
BLSH = '/RuntimeRoot/System/Library/PrivateFrameworks/BacklightServicesHost.framework/BacklightServicesHost'
BLSH_SHA256 = '0241496d45acd56c12bcca66c983d0df4507c3a3f6bf9590ebd010d92611744f'
RUNTIME = Path('/mnt/DATA/xsim-linux-cache/runtime26-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')
CLIENT_SITES = {'server_port_return': 0x202e38, 'state_request': 0x202ee1,
                'state_reply': 0x202ee6, 'stateControl_return': 0x683e}
SERVER_SITES = {'state_handler': 0x311882, 'memory_entry_call': 0x4425e,
                'memory_entry_return': 0x44263, 'state_handler_reply': 0x31196d}


def render(path, role, image=IMAGE, sha256=SHA256, original=None, sites=None,
           text_vm=0, fat_offset=16384):
    if role not in ('client', 'server'):
        raise ValueError('unknown CA observer role')
    original = Path(original) if original else RUNTIME / image.removeprefix('/RuntimeRoot/')
    sites = sites or (CLIENT_SITES if role == 'client' else SERVER_SITES)
    actions, checked = {}, {image: dict(sha256=sha256, aliases=[str(original)])}
    for name, vm in sites.items():
        suffix = BLSH if image == IMAGE and name == 'stateControl_return' else image
        actions[name] = [['image', suffix, vm, text_vm, fat_offset], ['frame-chain']]
        if suffix == BLSH:
            checked[suffix] = dict(sha256=BLSH_SHA256, aliases=[str(RUNTIME / BLSH.removeprefix('/RuntimeRoot/'))])
    target = dict(original_path=str(original), original_sha256=sha256, map_suffix=image,
                  text_vm=text_vm, text_file_offset=0, fat_offset=fat_offset,
                  preserve_sigtrap=True, selected_thread_only=True, hardware_breakpoints=True,
                  checked_mapped_images=checked, cadisplay_service=dict(role=role),
                  detach_after_site='stateControl_return' if role == 'client' else None)
    render_script(path, actions, {}, target)
    return target


class CADisplayServiceCapture:
    def __init__(self, metadata, memory):
        self.metadata, self.memory = metadata, memory
        self.requests, self.handlers, self.exports = {}, {}, {}
        self.sequence, self.emitted, self.suppressed = 0, 0, 0

    def uint(self, address, size=4):
        return int.from_bytes(self.memory(address, size), 'little')

    def packet(self, address, capacity, sending=False):
        raw = self.memory(address, min(capacity, 24))
        result = dict(address=address, capacity=capacity, header_bytes=raw.hex())
        if len(raw) < 24:
            return dict(result, unavailable='short header')
        bits, size, remote, local, voucher, ident = struct.unpack('<5Ii', raw)
        result['header'] = dict(bits=bits, size=size, remote=remote, local=local,
                                voucher=voucher, id=ident)
        if sending:
            # mach_msg receives send_size separately and fills msgh_size.
            # The original caller has not yet filled that header word.
            result['observed_send_size'] = capacity
            size = capacity
        if not 24 <= size <= capacity:
            return dict(result, unavailable='size outside observed capacity')
        raw = self.memory(address, min(size, 64))
        result.update(bytes=raw.hex(), truncated=size > 64)
        if self.metadata.get('operation') == 'get-displays' and len(raw) == 56 and bits & 0x80000000:
            count = struct.unpack_from('<I', raw, 24)[0]
            pointer = struct.unpack_from('<Q', raw, 28)[0]
            length = struct.unpack_from('<I', raw, 40)[0]
            result['ool_descriptor'] = dict(count=count, address=pointer, length=length,
                deallocate=raw[36], copy=raw[37], type=raw[39],
                output_length=struct.unpack_from('<I', raw, 52)[0])
            if count == 1 and raw[39] == 1 and pointer and 0 < length <= 1048576:
                result['ool_bytes'] = self.memory(pointer, length).hex()
            return result
        if ident == 0x9d52 and size == 36:
            result['display_id'] = struct.unpack_from('<I', raw, 32)[0]
        if bits & 0x80000000 and size == 56:
            result.update(descriptor_count=struct.unpack_from('<I', raw, 24)[0],
                          port_descriptor=dict(name=struct.unpack_from('<I', raw, 28)[0],
                                               disposition=raw[38], type=raw[39]),
                          length=struct.unpack_from('<Q', raw, 48)[0])
        elif size == 36:
            result['word_at_32'] = struct.unpack_from('<i', raw, 32)[0]
        return result

    def capture(self, name, regs, thread):
        if self.emitted >= 128:
            self.suppressed += 1
            return None
        result = self._capture(name, regs, thread)
        if result is not None:
            self.emitted += 1
        return result

    def _capture(self, name, r, thread):
        if name == 'server_port_return':
            return dict(server_port=r['rax'] & 0xffffffff, control_object=r['rbx'],
                        display_id=r['r14'] & 0xffffffff)
        if name == 'stateControl_return':
            return dict(stateControl=r['rax'])
        if name == 'state_request':
            entry = dict(request=self.packet(r['rdi'], r['rdx'] & 0xffffffff, sending=True),
                         buffer=r['rdi'], receive_capacity=r['rcx'] & 0xffffffff,
                         options=r['rsi'] & 0xffffffff, receive_name=r['r8'] & 0xffffffff,
                         timeout=r['r9'] & 0xffffffff, frame=r['rbp'])
            self.requests[thread] = entry
            return entry
        if name == 'state_reply':
            entry = self.requests.pop(thread, None)
            if entry is None or entry['frame'] != r['rbp']:
                return dict(unmatched_return=True, mach_result=r['rax'] & 0xffffffff)
            result = dict(request=entry, mach_result=r['rax'] & 0xffffffff)
            if not result['mach_result']:
                result['reply'] = self.packet(entry['buffer'], entry['receive_capacity'])
            return result
        if name == 'state_handler':
            self.sequence += 1
            entry = dict(scope=self.sequence, request=self.packet(r['rdi'], 36),
                         reply_address=r['rsi'], entry_stack=r['rsp'])
            self.handlers[thread] = entry
            return entry
        handler = self.handlers.get(thread)
        if handler is None:
            self.suppressed += 1
            return None
        if name == 'memory_entry_call':
            entry = dict(scope=handler['scope'], task=r['rdi'] & 0xffffffff,
                         size_pointer=r['rsi'], size=self.uint(r['rsi'], 8),
                         offset=r['rdx'], permission=r['rcx'] & 0xffffffff,
                         object_pointer=r['r8'], object=self.uint(r['r8']),
                         parent=r['r9'] & 0xffffffff, frame=r['rbp'])
            self.exports[thread] = entry
            return entry
        if name == 'memory_entry_return':
            entry = self.exports.pop(thread, None)
            if entry is None or entry['frame'] != r['rbp']:
                return dict(scope=handler['scope'], unmatched_return=True)
            return dict(scope=handler['scope'], entry=entry, result=r['rax'] & 0xffffffff,
                        size=self.uint(entry['size_pointer'], 8), object=self.uint(entry['object_pointer']))
        if name == 'state_handler_reply':
            self.handlers.pop(thread)
            return dict(scope=handler['scope'], request=handler['request'],
                        reply=self.packet(handler['reply_address'], 56),
                        reply_address_matches_rbx=handler['reply_address'] == r['rbx'])
        raise ValueError('unknown CA boundary ' + name)

    def summary(self):
        return dict(emitted=self.emitted, suppressed=self.suppressed,
                    pending_requests=len(self.requests), pending_handlers=len(self.handlers),
                    pending_exports=len(self.exports), maximum_records=128)
