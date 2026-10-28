"""Scope the qualified registration observer to namespace and filesystem calls."""
from copy import deepcopy
from tools.observe_lsd_registration import render


SIGNED = '(rax & 0xffffffffffffffff)-0x10000000000000000 if rax & 0x8000000000000000 else rax'


def configure(original):
    config = deepcopy(original)
    stages = config['stages']
    stages['resource_entry']['remove'] += ['returned']
    stages['resource_entry']['static_add'] = ['modern_getattr_entry']
    cleanup = ['expand_entry', 'expand_return', 'linux_entry', 'linux_return']
    stages['resource_return']['remove'] += cleanup
    stages['resource_return']['static_add'] += ['returned']
    stages['modern_getattr_entry']['static_add'] = ['expand_entry', 'linux_entry']
    stages['modern_getattr_return']['remove'] = cleanup
    stages['expand_entry'] = dict(vm=0x4e0d0, image='provider', selected_only=True,
        remember=True, capture=dict(arguments='rdi', path='string(rdi)',
            flags='word(rdi+4096) & 0xffffffff', directory='word(rdi+4096) >> 32'),
        next_address='word(rsp)', add=['expand_return'])
    stages['expand_return'] = dict(vm=0, selected_only=True,
        capture=dict(raw_result=SIGNED, signed32='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff', path="string(saved['expand_entry']['arguments'])",
                     request="saved['expand_entry']"), add=['expand_entry'])
    stages['linux_entry'] = dict(vm=0x46590, image='provider', selected_only=True,
        remember=True, capture=dict(number='rdi', arg1='rsi', arg2='rdx', arg3='rcx',
            arg4='r8', arg5='r9', arg6='word(rsp+8)',
            path='string(rdx) if rdi==257 else None'),
        next_address='word(rsp)', add=['linux_return'])
    stages['linux_return'] = dict(vm=0, selected_only=True,
        capture=dict(raw_result=SIGNED, signed32='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff', request="saved['linux_entry']"), add=['linux_entry'])
    # During volume selection use the two filesystem-stat producers instead of
    # attribute probes; the resource phase retains its existing open observer.
    if 'volume_property_call' in stages:
        stages['volume_property_call']['add'] = ['statfs_entry', 'getfsstat_entry', 'volume_property_result']
        stages['volume_property_result']['remove'] += ['statfs_entry', 'statfs_return', 'getfsstat_entry', 'getfsstat_return']
        for role, vm in [('statfs', 0x62d30), ('getfsstat', 0x620a0)]:
            stages[role+'_entry'] = dict(vm=vm, image='provider', selected_only=True,
                remember=True, capture=dict(arg1='rdi', arg2='rsi', arg3='rdx',
                    path='string(rdi)' if role=='statfs' else 'None', caller='word(rsp)'),
                next_address='word(rsp)', add=[role+'_return'],
                remove=['statfs_entry', 'getfsstat_entry'])
            pointer = "saved['statfs_entry']['arg2']" if role=='statfs' else "saved['getfsstat_entry']['arg1']"
            length = '2168' if role=='statfs' else "(saved['getfsstat_entry']['arg2'] if saved['getfsstat_entry']['arg2'] <= 131072 else 131072)"
            stages[role+'_return'] = dict(vm=0, selected_only=True,
                capture=dict(result=SIGNED, buffer='opaque('+pointer+','+length+') if '+pointer+' else opaque(0)'),
                add=['statfs_entry','getfsstat_entry'])
    return config
