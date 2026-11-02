"""Scoped bundle-node observer using the signal-qualified hardware engine."""
from tools.observe_lsd_registration import render as base_render

SIGNED32 = '(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'
FILE_SYSCALLS = (0, 2, 4, 5, 6, 8, 16, 72, 89, 137, 138, 191, 192, 193, 194, 195, 196, 217, 257, 262, 267, 332)


def render(config, source_root=None):
    script = base_render(config, source_root)
    script = script.replace("if spec.get('select_thread'): selected_thread=tid",
        "if 'condition' in spec and not evaluate(spec['condition'],r): return False\n            if spec.get('select_thread'): selected_thread=tid")
    return script


def configuration(process, maps=None, daemon=False):
    if daemon:
        raise ValueError('this observer selects lsd only')
    def stage(vm, capture=None, **options):
        return dict(vm=vm, capture=dict(stack='opaque(rsp,2048)', frame='rbp', **(capture or {})), **options)
    stages = dict(
        registration=stage(0x159082, dict(node='rsi', node_bytes='opaque(rsi,32)', url='opaque(word(rsi+8),256)', flags='rcx', caller='word(rsp)'), select_thread=True, remember=True, next_address='word(rsp)', add=['registration_return'], static_add=['resource_entry', 'conversion_entry', 'linux_entry']),
        registration_return=stage(0, dict(status=SIGNED32), selected_only=True, finish=True),
        resource_entry=stage(0xf637, dict(node='rdi', key='opaque(rcx,64)', key_payload='opaque(word(rcx+16),128)', key_pointer='rcx', value_out='rdx', error_out='r9'), selected_only=True, remember=True, scope=True, next_address='word(rsp)', add=['resource_return']),
        resource_return=stage(0, dict(result_bool='rax & 255', resource="saved['resource_entry']", value="word(saved['resource_entry']['value_out']) if saved['resource_entry']['value_out'] else 0", error_object="word(saved['resource_entry']['error_out']) if saved['resource_entry']['error_out'] else 0"), selected_only=True, static_add=['resource_entry']),
        conversion_entry=stage(0xfde5d, dict(error_object='rdi', error_bytes='opaque(rdi,128)', caller='word(rsp)'), selected_only=True, remember=True, static_add=['conversion_value']),
        conversion_value=stage(0xfdeba, dict(code='rax', domain='opaque(word(rbp-0x68),64)', domain_payload='opaque(word(word(rbp-0x68)+16),64)'), selected_only=True, next_address="saved['conversion_entry']['caller']", add=['conversion_return']),
        conversion_return=stage(0, dict(status=SIGNED32, conversion="saved['conversion_entry']"), selected_only=True, static_add=['conversion_entry']),
        linux_entry=stage(0x46590, dict(number='rdi', arg1='rsi', arg2='rdx', arg3='rcx', arg4='r8', arg5='r9', arg6='word(rsp+8)', path='string(rdx) if rdi in (257,262,267,332) else string(rsi) if rdi in (2,4,6,89,137,191,192,194,195) else None', caller='word(rsp)'), image='kernel', selected_only=True, condition='rdi in '+repr(FILE_SYSCALLS), remember=True, next_address='word(rsp)', add=['linux_return']),
        linux_return=stage(0, dict(result=SIGNED32, request="saved['linux_entry']", statx="opaque(saved['linux_entry']['arg5'],256) if saved['linux_entry']['number']==332 else None"), selected_only=True, static_add=['linux_entry']))
    images=dict(kernel=dict(image='/usr/libexec/darling/usr/lib/system/libsystem_kernel.dylib', sha256='c0639e7f383a6f04caa1111d7aa5ce0b0fc66769e77c6ae1f44fe16cf73cdd61', text_vm=0, fat_offset=0))
    if maps:
        import hashlib
        import struct
        from pathlib import Path
        provider=next(line.split(maxsplit=5)[5] for line in maps.splitlines() if 'r-x' in line and line.endswith('/libsystem_kernel.dylib'))
        images['kernel']['image']=provider
        for line in maps.splitlines():
            row=line.split(maxsplit=5)
            if len(row)!=6 or 'x' not in row[1]:continue
            name=row[5]
            if not any(part in name for part in ('libxsim_kernel','libsystem_c.dylib','libsystem_sim_kernel','CoreServicesInternal','CoreFoundation.framework','Foundation.framework')):continue
            raw=(Path('/proc')/str(process['pid'])/'root'/name.lstrip('/')).read_bytes()
            offset=0
            if raw[:4]==bytes.fromhex('cafebabe'):
                for n in range(struct.unpack_from('>I',raw,4)[0]):
                    cpu,_,off,_,_=struct.unpack_from('>5I',raw,8+n*20)
                    if cpu==0x1000007:offset=off;break
            images[name]=dict(image=name,sha256=hashlib.sha256(raw).hexdigest(),text_vm=0,fat_offset=offset)
    return dict(image='/System/Library/Frameworks/CoreServices.framework/CoreServices', sha256='f5c71c6e76b7564fac5342fb7be146862975ee07694aac8bd2c32f0f3e5207be', text_vm=0, fat_offset=16384, pid=process['pid'], start_ticks=process['start'], max_events=40000, initial=['registration'], stages=stages, images=images)
