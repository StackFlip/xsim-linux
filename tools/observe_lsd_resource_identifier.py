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
    return config
