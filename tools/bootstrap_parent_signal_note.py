#!/usr/bin/env python3
"""Read-only registration-to-delivery adapter for bootstrap's retained provider.

Reuse the qualified FIFO/exec and hardware machinery. All addresses below are
VM addresses in hashed images; source identities are read anew in each process.
"""
import argparse
import ctypes
import json
import os
from pathlib import Path
import signal
import struct
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import observe_parent_startup as startup
from observe_parent_unload import PARENT_SHA, number, save, sha256
from parent_signal_route import DISPATCH_SHA

PROVIDER_SHA = '9812f758d214853deadc3b0c3d6fb4178ac7381d603daa7b49c61e029e0a2d9b'
KERNEL_SHA = '8a2a96f9533d19acc1c1d907ee463585d0a916fc8280d8ee4bbf948268bb69a0'
PINS = {'activation-tail': ('parent', 0x100028b72),
        'qos-entry': ('provider', 0x8030), 'id-entry': ('provider', 0x9b00),
        'qos-result': ('provider', 0x8166), 'id-result': ('provider', 0x9dac),
        'subscription-result': ('provider', 0x17466),
        'copyout-entry': ('provider', 0x17260), 'copyout-result': ('provider', 0x17339),
        'copyout-reply': ('provider', 0x172ec),
        'sigprocess-result': ('kernel', 0x4d09b),
        'kevent-merge': ('dispatch', 0x26934), 'source-merge': ('dispatch', 0x1915c),
        'source-invoke': ('dispatch', 0x18018), 'callback': ('parent', 0x100028b8d)}


def site(name, **fields):
    image, vm = PINS[name]
    return dict(name=name, image=image, vm_address=hex(vm), **fields)


def phases(reply=False):
    return [dict(name='activation', sites=[site('activation-tail', advance=True)]),
            dict(name='registration', sites=[site('qos-entry'), site('id-entry'), site('callback')]),
            dict(name='qos-return', sites=[site('qos-result'), site('subscription-result'), site('callback')]),
            dict(name='id-return', sites=[site('id-result'), site('subscription-result'), site('callback')]),
            dict(name='delivery', unload=True, sites=[site(n) for n in
                 (('copyout-reply', 'copyout-result', 'sigprocess-result', 'callback') if reply else
                  ('copyout-entry', 'copyout-result', 'kevent-merge', 'callback'))]),
            dict(name='dispatch', sites=[site(n) for n in ('source-merge', 'source-invoke', 'callback')])]


def validate(config):
    startup.validate(dict(config, qualification_only=True))
    if config.get('signal_route'):
        raise ValueError('independent signal-note adapter required')
    if config.get('qualification_only'):
        return
    if not config.get('wrapper_ready') or config['phases'] != phases(config.get('channel_reply', False)):
        raise ValueError('pinned signal-note phases and wrapper required')
    for name, pin in [('parent', PARENT_SHA), ('dispatch', DISPATCH_SHA), ('provider', PROVIDER_SHA)]:
        if config['images'][name]['sha256'] != pin:
            raise ValueError('signal-note image pin mismatch')
    if config.get('channel_reply') and config['images']['kernel']['sha256'] != KERNEL_SHA:
        raise ValueError('signal-handler image pin mismatch')


def decode_qos(raw):
    if len(raw) != 72:
        raise ValueError('short kevent_qos_s')
    ident, filt, flags, qos, udata, fflags, xflags, data, *ext = struct.unpack('<QhHiQIIq4Q', raw)
    return dict(ident=ident, filter=filt, flags=flags, qos=qos, udata=udata,
                fflags=fflags, xflags=xflags, data=data, ext=ext)


class NoteCapture:
    def __init__(self, memory):
        self.memory = memory
        self.pending = None
        self.copyouts = {}
        self.topology = None

    def capture(self, name, regs, tid, parent_slide=0):
        row = dict(name=name, tid=tid, registers=regs, reads={})

        def read(label, address, size):
            item = row['reads'][label] = dict(address=address, size=size)
            raw = self.memory(address, size)
            item['raw_hex'] = raw.hex()
            if len(raw) != size:
                raise ValueError('short signal-note read: '+label)
            return raw

        def scalar(label, address, size=8):
            return int.from_bytes(read(label, address, size), 'little')

        try:
            if name in ('qos-entry', 'id-entry'):
                row['command'] = dict(queue_or_workloop=regs['rdi'], changes=regs['rsi'],
                    nchanges=ctypes.c_int32(regs['rdx']).value, events=regs['rcx'],
                    nevents=ctypes.c_int32(regs['r8']).value, data=regs['r9'])
                row['caller'] = scalar('caller', regs['rsp'])
                row['command']['available'] = scalar('available-argument', regs['rsp']+8)
                row['command']['flags'] = scalar('flags-argument', regs['rsp']+16, 4)
                count = row['command']['nchanges']
                if not 0 <= count <= 32:
                    raise ValueError('kevent changes exceed bounded capture')
                row['changes'] = []
                for index in range(count):
                    row['changes'].append(decode_qos(read('change-%d'%index, regs['rsi']+72*index, 72)))
                row['selected'] = any(e['ident'] == 15 and e['filter'] == -6 for e in row['changes'])
                if row['selected']:
                    # Save raw command before topology reads. A topology failure cannot erase it.
                    self.pending = dict(tid=tid, rsp=regs['rsp'], caller=row['caller'], **row['command'])
                    source = scalar('source-global', 0x10005f860+parent_slide)
                    unote = scalar('source-unote', source+0x58)
                    target = scalar('source-target', source+0x18)
                    context = scalar('source-context', source+0x20)
                    owner = (~scalar('unote-complemented-owner', unote+8)) & ((1<<64)-1)
                    self.topology = row['topology'] = dict(source=source, unote=unote, target=target,
                                                          context=context, owner=owner)
                    row['selected_udata'] = [e['udata'] for e in row['changes'] if e['ident']==15 and e['filter']==-6]
            elif name in ('qos-result', 'id-result'):
                row['raw_result'] = regs['rax']
                row['result_signed64'] = ctypes.c_int64(regs['rax']).value
                row['provider_errno'] = -row['result_signed64'] if row['result_signed64'] < 0 else 0
                row['errno_contract'] = 'provider returns negative errno; public errno has not yet been set'
                p = self.pending
                row['paired'] = bool(p and p['tid']==tid and regs['rbp']+8==p['rsp'])
                if row['paired']:
                    row['caller_matches'] = scalar('return-pc', regs['rbp']+8)==p['caller']
                    row['entry'] = p
                    row['events'] = []
                    n = row['result_signed64']
                    if 0 < n <= min(32, p['nevents']):
                        for index in range(n):
                            row['events'].append(decode_qos(read('event-%d'%index,p['events']+72*index,72)))
            elif name == 'subscription-result':
                row['raw_result'] = regs['rax']
                row['result_signed32'] = ctypes.c_int32(regs['rax']).value
                row['knote'] = regs['rbx']
                row['kqueue'] = regs['r14']
                row['knote_raw'] = read('knote', regs['rbx'], 0xb8).hex()
                row['subscription_fd'] = int.from_bytes(bytes.fromhex(row['knote_raw'])[0xb0:0xb4], 'little', signed=True)
            elif name == 'copyout-entry':
                row['output'] = regs['rdi']
                row['knote'] = regs['rsi']
                raw = read('knote', regs['rsi'], 0xb8)
                row['ident'] = int.from_bytes(raw[:8], 'little')
                row['subscription_fd'] = int.from_bytes(raw[0xb0:0xb4], 'little', signed=True)
                self.copyouts[tid] = dict(output=regs['rdi'], knote=regs['rsi'], ident=row['ident'])
            elif name == 'copyout-result':
                row['result_signed32'] = ctypes.c_int32(regs['rax']).value
                row['entry'] = self.copyouts.pop(tid, None)
                output = row['entry']['output'] if row['entry'] else regs['rbx']
                raw = read('event64', output, 48)
                row['event64_raw'] = raw.hex()
                ident, filt, flags, fflags, data, udata, *ext = struct.unpack('<QhHIqQ2Q', raw)
                row['event64'] = dict(ident=ident,filter=filt,flags=flags,fflags=fflags,data=data,udata=udata,ext=ext)
                row['selected'] = bool(self.topology and ident==15 and udata==self.topology['unote'])
            elif name == 'copyout-reply':
                row['receive_result'] = ctypes.c_int64(regs['rax']).value
                row['subscription_fd'] = regs['r14'] & 0xffffffff
                raw = read('channel-reply', regs['rbp']-0x38, 24)
                command, code, flags, data = struct.unpack('<iiI4xq', raw)
                row['reply'] = dict(command=command,code=code,fflags=flags,data=data)
                row['output_before_copy'] = read('event64', regs['rbx'], 48).hex()
            elif name == 'sigprocess-result':
                row['rpc_result_signed32'] = ctypes.c_int32(regs['rax']).value
                row['selected_bsd_signal'] = scalar('selected-bsd-signal', regs['rbp']-0x230,4)
                row['linux_signal'] = scalar('linux-signal', regs['rbp']-0x218,4)
                info = scalar('siginfo-pointer', regs['rbp']-0x220)
                row['siginfo_raw'] = read('siginfo',info,128).hex()
            elif name == 'kevent-merge':
                row['unote_argument'] = regs['rdi']
                row['event'] = decode_qos(read('event', regs['rsi'], 72))
                row['selected'] = bool(self.topology and regs['rdi']==self.topology['unote'] and
                                       row['event']['ident']==15 and row['event']['filter']==-6)
            elif name in ('source-merge', 'source-invoke', 'callback'):
                key = {'source-merge':'unote', 'source-invoke':'source', 'callback':'context'}[name]
                row['selected'] = bool(self.topology and regs['rdi']==self.topology[key])
        except Exception as error:
            row['error'] = repr(error)
        return row


class Observer(startup.Observer):
    def __init__(self, *args):
        super().__init__(*args)
        self.note = NoteCapture(self.memory)

    def event(self, tid, status, held=False):
        if (os.WIFSTOPPED(status) and status >> 16 == 0 and os.WSTOPSIG(status)==signal.SIGTRAP
                and startup.siginfo(tid)['code']==4):
            regs = startup.registers(tid)
            spec = next((s for s in self.sites if self.authentic(s)['address']==regs['rip']), None)
            if spec is None:
                raise ValueError('signal-note hardware site mismatch')
            if spec['name'] not in PINS:  # Authored lifecycle fixture uses the retained event implementation.
                return super().event(tid, status, held)
            auth = self.authentic(spec)
            slide = self.record['authenticated_images'].get('parent', {}).get('slide', 0)
            row = self.note.capture(spec['name'], regs, tid, slide)
            self.emit('signal-note', site=auth, held_during_transition=held, **row)
            if row.get('error'):
                raise ValueError(row['error'])
            target = None
            if spec['name'] in ('qos-entry','id-entry') and row.get('selected'):
                target = 'qos-return' if spec['name']=='qos-entry' else 'id-return'
            elif spec['name'] in ('qos-result','id-result') and row.get('paired'):
                if not row['caller_matches']:
                    raise ValueError('registration return caller mismatch')
                target = 'delivery'
            elif spec['name']=='kevent-merge' and row.get('selected'):
                target = 'dispatch'
            elif (spec['name']=='copyout-result' and row.get('selected') and
                  row['event64']['filter']==-6 and row['event64']['data']>0 and
                  not row['event64']['flags'] & 0x4000):
                target = 'dispatch'
            elif spec.get('advance'):
                target = self.config['phases'][self.phase+1]['name']
            if target and not held:
                self.advance(target)
                return
            if not held:
                self.resume(tid, self.pending_signals.get(tid,0))
            return
        return super().event(tid, status, held)

    def run(self):
        code = super().run()
        (self.output/'unload-armed').unlink(missing_ok=True)
        return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--seconds', type=float, default=180)
    args = parser.parse_args()
    if not 0 < args.seconds <= 600:
        parser.error('positive bound <=600 required')
    config = json.loads(Path(args.config).read_text())
    validate(config)
    output = Path(args.output)
    output.mkdir(exist_ok=False, parents=True)
    save(output/'config.json', config)
    started = time.monotonic()
    observer = Observer(config, output, args.seconds)
    code = observer.run()
    save(output/'driver.json', dict(command=sys.argv, exit_code=code,
         elapsed_seconds=time.monotonic()-started, source_sha256=sha256(__file__),
         runtime_image_sha256=config.get('runtime_image_sha256','UNKNOWN'),
         provider_snapshot_sha256=config.get('provider_snapshot_sha256','UNKNOWN')))
    return code


if __name__ == '__main__':
    sys.exit(main())
