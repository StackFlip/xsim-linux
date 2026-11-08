"""Read-only launchd adapter request capture using the qualified hardware engine."""
from tools.observe_lsd_registration import render


def stages(address):
    return dict(request=dict(vm=address, select_thread=True, remember=True,
        capture=dict(path='string(rsi)', argv0='string(word(rcx))',
                     label='string(word(rcx+8))', description='opaque(rdx,48)',
                     attributes='opaque(word(rdx+8),word(rdx))',
                     files='opaque(word(rdx+24),word(rdx+16))',
                     ports='opaque(word(rdx+40),word(rdx+32))'),
        next_address='word(rsp)', add=['result']),
        result=dict(vm=0, selected_only=True,
                    capture=dict(request="saved['request']", result='rax'),
                    static_add=['request']))
