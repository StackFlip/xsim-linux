"""Trace replacement preflight in original lsd; only read registers and memory."""
from pathlib import Path
from tools.observe_bootstrap_bundle_node import configuration as mapped_configuration
from tools.measure_bootstrap_log_stream import render

STORE = dict(image='/System/Library/PrivateFrameworks/CoreServicesStore.framework/CoreServicesStore',
    sha256='688fb8d8cbb2fe6cf49d233294d3cfba6dbf238cc345a5a2161298704e9cf400', text_vm=0, fat_offset=16384)
SIGNED = '(rax & 0xffffffffffffffff)-0x10000000000000000 if rax & 0x8000000000000000 else rax & 0xffffffffffffffff'


def configuration(process, role='lsd'):
    if role != 'lsd': raise ValueError('only original lsd is observed')
    maps = Path('/proc', str(process['pid']), 'maps').read_text()
    return configure(mapped_configuration(process, maps))


def configure(cfg):
    cfg['images']['store'] = STORE
    adapter = next(k for k,v in cfg['images'].items() if v['sha256'] ==
        '09ec68890e8a05bbbe2dd23b3eb3b8696ba85279083824a81afabe60466f790b')
    cfg.update(initial=['store_replace'], max_events=2048, profile_seconds=2100,
               observer_seconds=2100, sample_interval=10)
    stages = cfg['stages'] = dict(
        store_replace=dict(image='store', vm=0x18b8c, select_thread=True,
            capture=dict(selector='string(rsi)', original_url='rdx', temporary_url='rcx',
                         options='r9', chain='return_chain(rbp)'),
            static_add=['store_return', 'bsd_entry', 'attr_entry', 'attrat_entry']),
        store_return=dict(image='store', vm=0x18b92, selected_only=True,
            capture=dict(success='rax & 255', error='opaque(word(rbp-0xa8),128)'),
            remove=['bsd_entry','bsd_return','attr_entry','attr_return','attrat_entry','attrat_return'],
            finish=True),
        bsd_entry=dict(image='kernel', vm=0x5002c, selected_only=True, remember=True,
            capture=dict(number='rax', arguments='[rdi,rsi,rdx,rcx,r8,r9]',
                path='string(rdi) if rax in (5,10,12,33,128,188,190,220,234,236,240) else None',
                second_path='string(rsi) if rax==128 else None',
                chain='return_chain(rbp)'), next_address='word(rsp)', add=['bsd_return']),
        bsd_return=dict(vm=0, selected_only=True,
            capture=dict(raw_result=SIGNED, request="saved['bsd_entry']"), static_add=['bsd_entry']))
    for prefix, kind, vm in [('attr', 'getattrlist', 0x9f60), ('attrat', 'getattrlistat', 0x9f90)]:
        entry, returned = prefix+'_entry', prefix+'_return'
        stages[entry] = dict(image=adapter, vm=vm, selected_only=True, remember=True,
            capture=dict(request="attr_request('"+kind+"',r)", chain='return_chain(rbp)'),
            # Both public adapters call their native backend at entry+6;
            # entry+11 is the first instruction after that call, before errno.
            next_address='rip+11', add=[returned])
        stages[returned] = dict(vm=0, selected_only=True,
            capture=dict(response="attr_result(saved['"+entry+"']['request'],rax)",
                scope="'native backend return before public errno conversion'"),
            static_add=[entry])
    return cfg


def main():
    import sys
    from tools import measure_bootstrap_log_stream as controller
    output=Path(sys.argv[1]);output.mkdir(exist_ok=False)
    controller.configuration=configuration
    controller.render=render
    return controller.capture(output)


if __name__=='__main__': main()
