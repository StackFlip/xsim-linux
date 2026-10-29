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
        caller='return_chain(rbp)'), once=True, finish=False, static_add=['false_request'])
    # Selected instructions come from the unchanged original CoreServices image.
    def add(name, vm, capture, following=(), **kw):
        s[name] = stage(vm, capture, static_add=list(following), **kw)
    add('false_request', 0x1706e7, dict(receiver='rdi', selector='string(rsi)'),
        ['false_result', 'false_query'], remember=True)
    add('false_query', 0xc166e, dict(query='rdi', errno='tsd_errno()'),
        ['false_response'], remember=True)
    add('false_response', 0xc1673, dict(value='rax', errno='tsd_errno()'),
        ['false_path'], remember=True)
    add('false_path', 0xc1687, dict(path='string(rax)', address='rax'))
    add('false_result', 0x1706ed, dict(value='rax'), ['false_release'],
        remember=True, remove=['false_query','false_response','false_path'])
    add('false_release', 0x1706f8, dict(value='rdi', returned='saved["false_result"]["value"]'),
        ['sync_request'])
    add('sync_request', 0x170731, dict(caller='return_chain(rbp)'), ['sync_result'])
    add('sync_result', 0x170736, dict(boolean='rax & 255'), ['context_result'])
    add('context_result', 0x1707b2, dict(value='rax'), ['context_set'], remember=True)
    add('context_set', 0x1707c0, dict(value='rdi'), ['context_get'])
    add('context_get', 0x1707d3, dict(value='rax'), ['bootstrap_request'], remember=True)
    add('bootstrap_request', 0x170815, dict(receiver='rdi', block='rsi',
        block_bytes='opaque(rsi,40)', flag='opaque(r13+24,1)'),
        ['bootstrap_entry','bootstrap_result'], remember=True)
    add('bootstrap_entry', 0x37407, dict(receiver='rdi', block='rsi', caller='word(rsp)'),
        ['bootstrap_lower_request'])
    add('bootstrap_lower_request', 0x3744d, dict(receiver='rdi', selector='string(rsi)'),
        ['bootstrap_lower_response'])
    add('bootstrap_lower_response', 0x37453, dict(value='rax'), ['bootstrap_block_call'])
    add('bootstrap_block_call', 0x3746a, dict(block='rdi', invoke='word(rbx+16)'),
        ['builder_init','bootstrap_block_return'])
    add('builder_init', 0x170d0c, dict(receiver='rdi', selector='string(rsi)', queue='rdx'),
        ['builder_initialized'])
    add('builder_initialized', 0x170d0f, dict(value='rax'), ['builder_request'], remember=True)
    add('builder_request', 0x170d35, dict(receiver='rdi', selector='string(rsi)', output='rdx'),
        ['builder_result'], remember=True)
    add('builder_result', 0x170d38, dict(raw_rax='rax',
        output='opaque(saved["builder_request"]["output"],1)'))
    add('bootstrap_block_return', 0x3746d, dict(raw_rax='rax'))
    add('bootstrap_result', 0x17081a, dict(raw_rax='rax',
        flag='opaque(r13+24,1)', caller='return_chain(rbp)'), once=False, finish=True)
    # Follow the copied block on whichever worker executes it. Retire the
    # synchronous return watches before dispatch to retain the four-site bound.
    s['builder_request'].update(remove=['bootstrap_result','bootstrap_block_return'],
                                static_add=['seeding_dispatch'])
    add('seeding_dispatch', 0xb7a46, dict(queue='rdi', block='rsi',
        invoke='word(rsi+16)', builder='word(rsi+32)', flags='opaque(rsi+40,2)',
        output='opaque(saved["builder_request"]["output"],1)'),
        ['seeding_worker'], remember=True)
    add('seeding_worker', 0xb7b20, dict(block='rdi', invoke='word(rdi+16)',
        builder='word(rdi+32)', flags='opaque(rdi+40,2)', caller='word(rsp)'),
        ['enumerate_entry','enumerate_consumer'], remember=True)
    add('enumerate_entry', 0x50f37, dict(argument='rdi', flags='rsi & 65535',
        caller='word(rsp)'), ['enumerate_return'], remember=True)
    s['enumerate_return'] = stage(0x510ac, dict(boolean='rax & 255', caller='word(rsp)'))
    add('enumerate_consumer', 0xb7bb3, dict(boolean='rax & 255',
        block='rbx', builder='word(rbx+32)'), ['seeding_write','seeding_completion'], remember=True)
    add('seeding_write', 0xb7c58, dict(context='rdi', block='rsi',
        builder='word(rsi+32)', complete='opaque(rsi+40,1)'),
        ['seeding_write_callback'], remember=True)
    add('seeding_write_callback', 0xb7d2b, dict(block='rdi', context='rsi',
        error='rdx', builder='word(rdi+32)', complete='opaque(rdi+40,1)'),
        ['seeding_write_selector'])
    add('seeding_write_selector', 0xb7d47, dict(receiver='rdi', selector='string(rsi)',
        complete='rdx & 255'), ['seeding_write_return'])
    add('seeding_write_return', 0xb7c5d, dict(raw_rax='rax'))
    add('seeding_completion', 0xb7cb1, dict(group='rdi'), ['seeding_worker_return'])
    add('seeding_worker_return', 0xb7cce, dict(caller='word(rsp)'), once=False, finish=True)
    return c
