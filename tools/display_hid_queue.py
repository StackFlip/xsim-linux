"""Four authenticated hardware sites joining HID queue dispatch to its caller."""
IOKIT = dict(image='/System/Library/Frameworks/IOKit.framework/Versions/A/IOKit', sha256='4cac30afd2948d5841b41dee2fc4d9cda63b670efaaee20e98dfc5f2eba9081f', text_vm=0, fat_offset=16384)
BK = dict(image='/System/Library/PrivateFrameworks/BackBoardHIDEventFoundation.framework/BackBoardHIDEventFoundation', sha256='34f4c83e38f72963c3274b20be7b2ce2d4100a758d5c92d0934950ba8fa9ad64', text_vm=0, fat_offset=16384)


def configuration(process):
    s = dict(
        dispatch=dict(vm=0x8a358, capture=dict(connection='rdi', event='rsi', caller='word(rsp)', fields='opaque(rdi,456)')),
        queue=dict(vm=0x8a3a2, capture=dict(connection='r14', event='r12', queue='rax', default_result='r15 & 0xffffffff', queue_fields='opaque(rax,160)')),
        enqueue=dict(vm=0x8a440, capture=dict(result='rax & 0xffffffff', connection='r14', event='r12')),
        caller=dict(image='bk', vm=0x7d7d, capture=dict(result='rax & 0xffffffff', connection='rbx', event='r14')))
    for spec in s.values(): spec['once'] = False
    return dict(IOKIT, pid=process['pid'], start_ticks=process['start_ticks'], images={'bk': BK}, profile_threads=False, sample_interval=.2, profile_seconds=1800, max_events=10000, initial=list(s), stages=s)
