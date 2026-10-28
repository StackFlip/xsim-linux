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


def capture(output):
    volume.configure=configure
    return volume.capture(output)

if __name__=='__main__':capture(sys.argv[1])
