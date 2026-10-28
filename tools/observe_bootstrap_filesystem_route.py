"""Observe original CSI's public stub, private dispatch and FSID copy window."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import observe_bootstrap_volume_attributes as volume
render=volume.render
volume_configure=volume.configure


def configure(original,prepared):
    config=volume_configure(original,prepared);s=config['stages'];config['max_events']=1024
    def stage(vm,capture,**kw):
        return dict(vm=vm,image='provider',selected_only=True,
                    capture=dict(instructions='opaque(rip,32)',**capture),**kw)
    roles=['route_public','route_dispatch','route_private','route_private_return',
           'route_convert','route_load','route_store','route_stored']
    s['preparation_table']['remove']=['preparation_prepare_return','resource_return','volume_producer']
    s['preparation_table']['static_add']+=['route_public','route_private']
    s['route_public']=stage(0x42ebc,dict(args='[rdi,rsi,rdx]',caller='word(rsp)',caller_bytes='opaque(word(rsp)-8,24)'),static_add=['route_dispatch'])
    s['route_dispatch']=stage(0x42ec1,dict(number='rax',args='[rdi,rsi,rdx]',caller='word(rsp)'))
    s['route_private']=stage(0x620a0,dict(args='[rdi,rsi,rdx]',caller='word(rsp)',caller_bytes='opaque(word(rsp)-8,24)'),
        remember=True,next_address='word(rsp)',add=['route_private_return'],remove=['route_public','route_dispatch'],
        next_stage="'route_convert' if rdi else None")
    s['route_private_return']=dict(vm=0,selected_only=True,
        capture=dict(result='rax',entry="saved['route_private']",instructions='opaque(rip,32)'),
        remove=['route_convert','route_load','route_store','route_stored'],static_add=['route_public','route_private'])
    s['route_convert']=stage(0x4a890,dict(source='rdi',destination='rsi',linux='opaque(rdi,120)',darwin='opaque(rsi,2168)',caller='word(rsp)'),remember=True,static_add=['route_load'])
    s['route_load']=stage(0x4a910,dict(source='rax',fsid='opaque(rax+0x38,8)'),static_add=['route_store'])
    s['route_store']=stage(0x4a918,dict(destination='rax',value='rcx',before='opaque(rax+0x30,8)'),static_add=['route_stored'])
    s['route_stored']=stage(0x4a91c,dict(destination='rax',after='opaque(rax+0x30,8)',conversion="saved['route_convert']"),static_add=['route_convert'])
    s['preparation_table_return']['remove']=roles
    s['preparation_table_return']['static_add']+=['preparation_prepare_return','resource_return','volume_producer']
    return config


def interpose_config(config, image, sha256, vm, text_vm=0):
    """Observe wrapper entry/return without exceeding four hardware sites."""
    s=config['stages']
    config['images']['libc']=dict(image='/usr/lib/system/libsystem_c.dylib',sha256='a9c74bab7c339a1b7402366d89c4632d677151a4938c868595ba4f9085787928',text_vm=0,fat_offset=16384)
    config['images']['counter']=dict(image=str(image),sha256=sha256,text_vm=text_vm,fat_offset=0)
    s['preparation_table']['static_add']=['route_wrapper' if x=='route_public' else x for x in s['preparation_table']['static_add']]
    s['route_wrapper']=dict(vm=vm,image='counter',selected_only=True,remember=True,
        capture=dict(args='[rdi,rsi,rdx]',caller='word(rsp)',caller_bytes='opaque(word(rsp)-8,24)',instructions='opaque(rip,32)'),
        next_address='word(rsp)',add=['route_wrapper_return'],static_add=['route_public'])
    s['route_wrapper_return']=dict(vm=0,selected_only=True,
        capture=dict(result='rax',entry="saved['route_wrapper']",instructions='opaque(rip,32)'),
        static_add=['route_wrapper'])
    s['route_private_return']['static_add']=['route_private']
    s['preparation_table_return']['remove']+=['route_wrapper','route_wrapper_return']
    return config


def capture(output):
    if '--interpose' in sys.argv:
        import json
        metadata=json.loads((Path(output).parent.parent/'loader-selection.json').read_text())
        def selected(original,prepared):
            output_path=Path(output)
            identity=json.loads(next(output_path.glob('identity-*-lsd.json')).read_text())['process']
            proc=Path('/proc')/str(identity['pid'])
            maps=(proc/'maps').read_text()
            environment=(proc/'environ').read_bytes().split(b'\0')
            receipt=dict(process=identity,library=metadata, maps=maps,
                loader_environment=[x.decode(errors='replace') for x in environment if x.startswith((b'DYLD_',b'IPHONE_SIMULATOR_ROOT=',b'SIMULATOR_ROOT='))],
                mapped=metadata['library'] in maps)
            (output_path/'interpose-loader-observation.json').write_text(json.dumps(receipt,indent=2)+'\n')
            base=configure(original,prepared)
            if receipt['mapped']:return interpose_config(base,metadata['library'],metadata['sha256'],metadata['wrapper_vm'])
            return base
        volume.configure=selected
    else:volume.configure=configure
    return volume.capture(output)

if __name__=='__main__':capture(sys.argv[1])
