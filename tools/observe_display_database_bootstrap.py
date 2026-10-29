"""Follow the executed defaults branch after the measured system URL return."""

def extend_config(c):
    s = c['stages']
    s['next_result'].update(remember=True, once=True, finish=False,
                            static_add=['system_url_release'])
    def stage(vm, capture, **kw):
        return dict(vm=vm, capture=dict(birth='thread_birth()', **capture), **kw)
    s['system_url_release'] = stage(0x1706b6, dict(
        value='rdi', returned_url='saved["next_result"]["value"]'),
        static_add=['defaults_branch_request'])
    s['defaults_branch_request'] = stage(0x1706ce, dict(
        receiver='rdi', selector='string(rsi)', errno='tsd_errno()'),
        remember=True, static_add=['defaults_branch_result'])
    s['defaults_branch_result'] = stage(0x1706d4, dict(
        value='rax', boolean='rax & 255', errno='tsd_errno()',
        caller='return_chain(rbp)'), once=False, finish=True)
    return c
