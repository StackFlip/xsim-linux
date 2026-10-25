#!/usr/bin/env python3
"""Read-only signal-count and service-stop branch observer for bootstrap.

Reuse the qualified registration/count observer and hardware lifecycle engine.
Capture the original service gates and both termination call sites. Production
phases and image identities are pinned independently of authored qualification.
"""
import argparse
import ctypes
import json
import os
from pathlib import Path
import signal
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bootstrap_parent_signal_note as note
import bootstrap_parent_shutdown as shutdown
import observe_parent_startup as startup
from observe_parent_unload import number, save, sha256

PINS = dict(unmanaged=0x100019adb, state=0x100019b20, pid=0x100019b3c,
            stop_self=0x100019c59, task_name_call=0x100037fa7,
            task_name_result=0x100037fac, task_info_call=0x100037fc2,
            task_info_result=0x100037fc7, audit_result=0x100019c6c,
            access_result=0x100019ce8, permission_call=0x100019cf8,
            permission_result=0x100019cfd, flags=0x100019d05,
            terminate_call=0x100019fdf, forced_call=0x100019d65,
            terminate_result=0x100019fe4, forced_result=0x100019d6a,
            public_terminate=0x100043138, stop_result=0x100019fb4,
            removal_result=0x100022790, wait_call=0x100037f48,
            wait_result=0x100037f4d, kill_call=0x100019dda)


BACKEND_PINS = dict(provider_proc=('provider',0xef70), raw_proc=('kernel',0x5a070),
                    unsupported=('kernel',0x5a19d), raw_result=('kernel',0x5a1a9),
                    repaired_raw_result=('kernel',0xb2012),
                    api_result=('kernel',0x36be1), errno_value=('kernel',0x36bf3),
                    public_result=('kernel',0x36c0d))


def site(name, **kw):
    image,vm = BACKEND_PINS.get(name,('parent',PINS.get(name)))
    return dict(name=name,image=image,vm_address=hex(vm),**kw)


REPAIRED_KERNEL_SHA = 'c0639e7f383a6f04caa1111d7aa5ce0b0fc66769e77c6ae1f44fe16cf73cdd61'


def phases(backend=False, repaired=False, graph=False):
    result = note.phases(reply=True)
    result[-1]['sites'][-1]['advance'] = True
    result.append(shutdown.phases()[5])
    selection = shutdown.phases()[6]
    selection['sites'] = selection['sites'][:3]
    selection['sites'][-1]['advance'] = True
    result.append(selection)
    result.extend([
        dict(name='stop-branches', sites=[site(n) for n in ('unmanaged','state','pid','stop_self')]),
        dict(name='audit-lookup', sites=[site(n) for n in ('task_name_call','task_name_result','task_info_call','task_info_result')]),
        dict(name='audit-return', sites=[site('audit_result')]),
        dict(name='permissions', sites=[site(n) for n in ('access_result','permission_call','permission_result','flags')]),
        dict(name='termination', sites=[site('flags'),site('terminate_call',role='send',advance=True,next_phase='operation'),site('forced_call',role='send',advance=True,next_phase='operation'),site('kill_call')]),
        dict(name='operation', sites=[site('public_terminate'),site('terminate_result',role='return',advance=True,next_phase='wait'),site('forced_result',role='return',advance=True,next_phase='wait'),site('kill_call')]),
        dict(name='wait', sites=[site(n) for n in ('stop_result','removal_result','wait_call','wait_result')]),
        dict(name='failure', sites=[site(n) for n in ('audit_result','stop_result','removal_result','wait_result')])])
    if backend:
        result[10] = dict(name='api-return',sites=[site('api_result'),site('errno_value'),
                            site('public_result'),site('terminate_result',role='return',advance=True,next_phase='wait')])
        result[13] = dict(name='operation',sites=[site(n) for n in ('provider_proc','raw_proc','unsupported','raw_result')])
        if repaired:
            result[13]['sites'][-1] = site('repaired_raw_result')
    if graph:
        if not (backend and repaired):
            raise ValueError('graph observation requires paired backend coverage')
        result[10]['sites'] = [site('api_result'), site('public_result'),
                              site('terminate_result', role='return', advance=True, next_phase='wait'),
                              site('forced_result', role='return', advance=True, next_phase='wait')]
        result[14]['sites'] = [site('terminate_call', role='send', advance=True, next_phase='operation'),
                              site('forced_call', role='send', advance=True, next_phase='operation'),
                              site('wait_call'), site('wait_result')]
    return result


def validate(config):
    startup.validate(dict(config, qualification_only=True))
    if config.get('qualification_only'):
        return
    repaired = config.get('termination_repaired', False)
    if repaired and (not config.get('backend_detail') or config['images']['kernel']['sha256'] != REPAIRED_KERNEL_SHA):
        raise ValueError('paired termination image and backend coverage required')
    if config['phases'] != phases(config.get('backend_detail',False), repaired, config.get('termination_graph', False)) or not config.get('channel_reply'):
        raise ValueError('pinned service-stop phases required')
    note_config = dict(config, phases=note.phases(reply=True))
    if repaired:
        # The inherited signal sites are byte-identical in the paired client.
        # Authenticate the actual new image above; retain the old observer's
        # independent checks for all other image and phase pins.
        note_config['images'] = dict(config['images'], kernel=dict(config['images']['kernel'], sha256=note.KERNEL_SHA))
    note.validate(note_config)
    for phase in config['phases'][6:8]:
        for spec in phase['sites']:
            if number(spec['vm_address']) not in shutdown.EXTRA_SITES | shutdown.PARENT_SITES:
                raise ValueError('shutdown original site mismatch')


def transition(name, regs):
    """Choose coverage from actual branch operands, without changing them."""
    if name in ('raw_result', 'repaired_raw_result'):
        return 'api-return'
    if name == 'stop_self':
        return 'permissions' if regs['rax'] & 0xff else 'audit-lookup'
    if name == 'task_name_result' and ctypes.c_int32(regs['rax']).value:
        return 'failure'
    if name == 'task_info_result':
        return 'audit-return'
    if name == 'audit_result':
        return 'failure' if ctypes.c_int32(regs['rax']).value else 'permissions'
    if name == 'access_result' and not regs['rax'] & 0xff:
        return 'termination'
    if name == 'permission_result':
        return 'termination' if regs['rax'] & 0xff else 'failure'
    if name == 'flags':
        return 'termination'
    return None


class Capture:
    def __init__(self, memory):
        self.memory = memory
        self.pending = {}

    def capture(self, name, regs, tid, parent_slide=0):
        row = dict(name=name, reads={})
        def read(label, address, size):
            item = row['reads'][label] = dict(address=address,size=size)
            raw = self.memory(address,size)
            item['raw_hex'] = raw.hex()
            if len(raw) != size:
                raise ValueError('short service-stop read: '+label)
            return raw
        try:
            if name in BACKEND_PINS:
                if name in ('provider_proc','raw_proc'):
                    row['arguments'] = {k:regs[k] for k in ('rdi','rsi','rdx','rcx','r8','r9')}
                    row['rsp'] = regs['rsp']
                    if name == 'raw_proc':
                        self.pending[(tid,'raw_proc')] = dict(row)
                elif name == 'unsupported':
                    row['call_number'] = int.from_bytes(read('call-number',regs['rbp']-0xc,4),'little')
                elif name in ('raw_result', 'repaired_raw_result'):
                    entry = self.pending.pop((tid,'raw_proc'),None)
                    row.update(entry=entry,result_signed64=ctypes.c_int64(regs['rax']).value,
                               paired=bool(entry and (regs['rsp'] if name == 'repaired_raw_result' else regs['rbp']+8)==entry['rsp']))
                elif name == 'api_result':
                    row['result_signed32'] = ctypes.c_int32(regs['rax']).value
                elif name == 'errno_value':
                    row['errno'] = int.from_bytes(read('errno',regs['rax'],4),'little')
                elif name == 'public_result':
                    row['return_value'] = int.from_bytes(read('return-value',regs['rbp']-4,4),'little',signed=True)
                return row
            if name in ('task_name_call','task_info_call','public_terminate','wait_call'):
                row['arguments'] = {k:regs[k] for k in ('rdi','rsi','rdx','rcx')}
                row['rsp'] = regs['rsp']
                self.pending[(tid,name)] = dict(row)
                if name == 'task_info_call':
                    row['input_count'] = int.from_bytes(read('input-count',regs['rcx'],4),'little')
                self.pending[(tid,name)] = dict(row)
            elif name in ('task_name_result','task_info_result','wait_result'):
                call = {'task_name_result':'task_name_call','task_info_result':'task_info_call','wait_result':'wait_call'}[name]
                entry = self.pending.pop((tid,call),None)
                row.update(entry=entry,result_signed32=ctypes.c_int32(regs['rax']).value,
                           paired=bool(entry and entry['rsp']==regs['rsp']))
                if row['paired']:
                    a=entry['arguments']
                    if name=='task_name_result':
                        row['output_name'] = int.from_bytes(read('output-name',a['rdx'],4),'little')
                    elif name=='task_info_result':
                        row['output_count'] = int.from_bytes(read('output-count',a['rcx'],4),'little')
                        row['audit_token_raw'] = read('audit-token',a['rdx'],32).hex()
                    elif a['rsi']:
                        row['wait_status'] = int.from_bytes(read('wait-status',a['rsi'],4),'little')
            if name in ('stop_self','access_result','permission_result'):
                row['boolean_result'] = regs['rax'] & 0xff
            if name in ('audit_result','terminate_result','forced_result'):
                row['result_signed32'] = ctypes.c_int32(regs['rax']).value
            if name == 'stop_result':
                row['result_signed32'] = ctypes.c_int32(regs['r14']).value
            if name == 'removal_result':
                row['result_signed32'] = ctypes.c_int32(regs['rax']).value
            if name not in ('task_name_call','task_name_result','task_info_call','task_info_result','public_terminate','wait_call','wait_result'):
                service = regs['rdi'] if name in ('terminate_call','forced_call','kill_call') else regs['rbx']
                row['service_snapshot'] = shutdown.snapshot(self.memory,'service-stop',dict(rdi=service))
                row['service_flags_raw'] = read('service-flags',service+0x3cc,4).hex()
                if name in ('stop_self','audit_result','access_result','permission_call','permission_result','flags','terminate_call','forced_call'):
                    context = regs['rsi'] if name in ('terminate_call','forced_call') else regs['r15']
                    row['caller_context'] = context
                    if context:
                        row['caller_context_raw'] = read('caller-context',context,32).hex()
                if name == 'audit_result':
                    row['audit_token_raw'] = read('audit-token',regs['rbp']-0x50,32).hex()
                if name == 'flags':
                    row['mode'] = regs['r14'] & 0xffffffff
                    row['sudden_shutdown'] = int.from_bytes(read('sudden-shutdown',0x10005fdb5+parent_slide,1),'little')
        except Exception as error:
            row['error'] = repr(error)
        return row


class Observer(note.Observer):
    def __init__(self,*args):
        super().__init__(*args)
        self.stop_capture = Capture(self.memory)

    def emit(self, kind, **fields):
        if kind in ('hardware','signal-note') and fields.get('registers'):
            fields['shutdown_snapshot'] = shutdown.snapshot(self.memory,fields['name'],fields['registers'])
            if fields['name'] in PINS or fields['name'] in BACKEND_PINS:
                fields['service_stop'] = self.stop_capture.capture(fields['name'],fields['registers'],fields['tid'],self.record['authenticated_images'].get('parent',{}).get('slide',0))
        super().emit(kind,**fields)

    def event(self,tid,status,held=False):
        if (os.WIFSTOPPED(status) and status >> 16 == 0 and os.WSTOPSIG(status)==signal.SIGTRAP
                and startup.siginfo(tid)['code']==4):
            regs = startup.registers(tid)
            spec = next((s for s in self.sites if self.authentic(s)['address']==regs['rip']),None)
            if spec and spec['name'] in (PINS.keys() | BACKEND_PINS.keys()) and not spec.get('role'):
                self.emit('hardware',tid=tid,phase=self.phase,name=spec['name'],registers=regs,
                          reads={},site=self.authentic(spec),held_during_transition=held)
                target = transition(spec['name'],regs)
                if target and not held:
                    self.advance(target)
                elif not held:
                    self.resume(tid,self.pending_signals.get(tid,0))
                return
        return super().event(tid,status,held)


def main(source_path=__file__):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',required=True)
    parser.add_argument('--output',required=True)
    parser.add_argument('--seconds',type=float,default=180)
    args=parser.parse_args()
    if not 0 < args.seconds <= 600:
        parser.error('positive bound <=600 required')
    config=json.loads(Path(args.config).read_text());validate(config)
    output=Path(args.output);output.mkdir(parents=True,exist_ok=False)
    save(output/'config.json',config);started=time.monotonic()
    observer=Observer(config,output,args.seconds);code=observer.run()
    save(output/'driver.json',dict(command=sys.argv,exit_code=code,elapsed_seconds=time.monotonic()-started,
         source_sha256=sha256(source_path),runtime_image_sha256=config.get('runtime_image_sha256'),
         provider_snapshot_sha256=config.get('provider_snapshot_sha256')))
    return code


if __name__=='__main__':
    sys.exit(main())
