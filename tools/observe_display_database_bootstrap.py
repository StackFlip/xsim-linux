"""Follow the executed defaults branch after the measured system URL return."""

def extend_config(c):
    install_readiness_renderer()
    s = c['stages']
    s['directory_result']['remember'] = True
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
    add('false_request', 0x1706e7, dict(receiver='rdi', selector='string(rsi)',
        return_address='rip+6', return_bytes='opaque(rip+6,32)'),
        ['false_query'], remember=True)
    add('false_query', 0xc166e, dict(query='rdi', query_bytes='opaque(rdi,128)',
        errno='tsd_errno()', caller='word(rbp+8)', chain='return_chain(rbp)',
        caller_bytes='opaque(word(rbp+8),32)', caller_mapping='mapping_row(word(rbp+8))',
        directory_error='saved["directory_result"]'),
        ['false_response'], remember=True, select_thread=True,
        next_address='word(rbp+8)', add=['false_caller'])
    add('false_response', 0xc1673, dict(value='rax', errno='tsd_errno()',
        query='saved["false_query"]["query"]', caller='saved["false_query"]["caller"]'),
        ['false_path'], remember=True)
    # The saved frame return is an executed wrapper continuation, not assumed
    # to be the outer defaults caller. Authenticate both dynamic return sites.
    add('false_caller', 0, dict(value='rax', errno='tsd_errno()',
        query='saved["false_query"]["query"]', caller='word(rbp+8)',
        chain='return_chain(rbp)', caller_bytes='opaque(word(rbp+8),32)',
        caller_mapping='mapping_row(word(rbp+8))'), remember=True,
        next_address='saved["false_request"]["return_address"]', add=['false_result'],
        remove=['false_path'], selected_only=True)
    add('false_path', 0xc1687, dict(path='string(rax)', address='rax'))
    add('false_result', 0x1706ed, dict(value='rax', errno='tsd_errno()',
        saved_caller='saved["false_request"]["return_address"]'), ['false_release'],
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
    # Bound the inner enumeration trace to the authenticated worker continuation.
    # Keep the caller consumer while replacing the outer return watch until the
    # timed rebuild returns. No object messages are injected by the observer.
    inner = []
    def lower(name, vm, capture, following=(), **kw):
        inner.append(name)
        add(name, vm, capture, following, **kw)
    s['enumerate_entry']['static_add'] = ['stats_request']
    lower('stats_request', 0x50ff6, dict(receiver='rdi', caller='return_chain(rbp)'), ['stats_result'])
    lower('stats_result', 0x50ffb, dict(value='rax', object='opaque(rax,64)'), ['rebuild_request'])
    lower('rebuild_request', 0x5105a, dict(receiver='rdi', block='rsi',
        invoke='word(rsi+16)', result_cell='word(rsi+40)',
        result_before='opaque(word(rsi+40),32)'), ['rebuild_response','rebuild_body'], remember=True)
    lower('rebuild_body', 0x510c8, dict(block='rdi', invoke='word(rdi+16)',
        stats='word(rdi+32)', result_cell='word(rdi+40)'), ['rebuild_context_request'])
    lower('rebuild_context_request', 0x51136, dict(receiver='rdi', stats='rsi', block='rdx',
        invoke='word(rdx+16)'), ['rebuild_context_body'])
    lower('rebuild_context_body', 0x51153, dict(block='rdi', context='rsi',
        context_object='opaque(rsi,128)'), ['scan_request'], remember=True)
    lower('scan_request', 0x51258, dict(receiver='rdi', block='rsi', invoke='word(rsi+16)'), ['workspace_request'])
    lower('workspace_request', 0x515ab, dict(receiver='rdi', selector='string(rsi)'), ['workspace_result'])
    lower('workspace_result', 0x515b5, dict(value='rax', object='opaque(rax,128)'), ['content_request'], remember=True)
    lower('content_request', 0x51612, dict(receiver='rdi', selector='string(rsi)',
        block='rdx', invoke='word(rdx+16)', error_out='rcx', error_before='opaque(rcx,8)',
        object='opaque(rdi,128)', caller='return_chain(rbp)'), ['content_response'], remember=True)
    lower('content_response', 0x51618, dict(boolean='rax & 255',
        error='word(saved["content_request"]["error_out"])',
        error_object='opaque(word(saved["content_request"]["error_out"]),128)'), ['scan_stored'], remember=True)
    lower('scan_stored', 0x51634, dict(cell='rax', value='opaque(rax+24,1)'), ['save_context_request','scan_error'])
    lower('scan_error', 0x516a8, dict(context='rdi', error='rsi', object='opaque(rsi,128)'))
    lower('save_context_request', 0x518c8, dict(context_out='rdi', error_out='rsi',
        context_before='opaque(rdi,8)', error_before='opaque(rsi,8)'), ['save_context_response'],
        remember=True, remove=['scan_error'])
    lower('save_context_response', 0x518cd, dict(boolean='rax & 255',
        context='word(saved["save_context_request"]["context_out"])',
        error='word(saved["save_context_request"]["error_out"])',
        error_object='opaque(word(saved["save_context_request"]["error_out"]),128)'), ['container_scan_request'])
    lower('container_scan_request', 0x51411, dict(receiver='rdi',block='rsi',invoke='word(rsi+16)'), ['final_scan_results'])
    lower('final_scan_results', 0x51429, dict(error='r15',error_object='opaque(r15,128)',
        system_scan='opaque(word(rbp-0x68)+24,1)',
        system_save='opaque(word(rbp-0x88)+24,1)',
        container_scan='opaque(word(rbp-0x48)+24,1)'), ['enumeration_store'])
    lower('enumeration_store', 0x514a6, dict(boolean='rax & 255', cell='rcx',
        outer_cell='saved["rebuild_request"]["result_cell"]'))
    # The return retires any unexecuted optional inner branch as well.
    add('rebuild_response', 0x5105f, dict(result='opaque(word(saved["rebuild_request"]["result_cell"]+8)+24,1)'),
        ['enumerate_return'], remove=inner)
    c['images']['icl'] = dict(image='/RuntimeRoot/System/Library/PrivateFrameworks/InstalledContentLibrary.framework/InstalledContentLibrary', sha256='333b174d277e13ccb80a563955359c14239e66ed7b62a913b147a4be046ba563', text_vm=0, fat_offset=16384)
    s['container_scan_request'].update(static_add=['registration_options'],
        remove=['enumerate_consumer','rebuild_response'])
    lower('registration_options', 0x519b8, dict(receiver='rdi',selector='string(rsi)',uid='rdx & 0xffffffff'), ['container_registration'])
    lower('container_registration', 0x51a4d, dict(receiver='rdi',selector='string(rsi)',
        options='rdx',options_object='opaque(rdx,128)',block='rcx',invoke='word(rcx+16)',
        context='word(rcx+32)',cell='word(rcx+48)'),
        ['container_registration_return','installation_connection','container_callback'], remember=True)
    def iclstage(name, vm, capture, following=(), **kw):
        lower(name,vm,capture,following,**kw);s[name]['image']='icl'
    iclstage('installation_connection', 0x3cf8f, dict(receiver='rdi',selector='string(rsi)',error_out='rdx'),
        ['connection_namespace'], remember=True)
    iclstage('connection_namespace', 0x3cdc1, dict(receiver='rdi',selector='string(rsi)',
        service='rdx',service_object='opaque(rdx,64)',service_bytes='opaque(word(rdx+16),128)',options='rcx'),
        ['connection_initialized'], remember=True)
    iclstage('connection_initialized', 0x3cdc7, dict(value='rax',object='opaque(rax,320)'),
        ['installation_connected'], remember=True)
    iclstage('installation_connected', 0x3cf9d, dict(value='rax',
        error='word(saved["installation_connection"]["error_out"])',
        object='opaque(rax,320)'), ['registration_proxy'], remember=True)
    iclstage('registration_proxy', 0x3d059, dict(receiver='rdi',selector='string(rsi)',
        block='rdx',invoke='word(rdx+16)'), ['registration_proxy_result','installation_error'], remember=True)
    iclstage('registration_proxy_result', 0x3d064, dict(value='rax',object='opaque(rax,320)'), ['installation_request'], remember=True)
    iclstage('installation_request', 0x3d07a, dict(receiver='rdi',selector='string(rsi)',
        options='rdx',block='rcx',invoke='word(rcx+16)',caller='return_chain(rbp)'))
    iclstage('installation_error', 0x3d172, dict(block='rdi',error='rsi',
        object='opaque(rsi,128)',completion='word(rdi+32)',invoke='word(word(rdi+32)+16)',caller='word(rsp)'), remember=True)
    lower('container_registration_return', 0x51a53, dict(raw_rax='rax'))
    lower('container_callback', 0x51a9a, dict(block='rdi',error='rsi',object='opaque(rsi,128)',
        context='word(rdi+32)',cell='word(rdi+48)',caller='word(rsp)'),
        ['container_error_store','final_scan_results'], remember=True,
        remove=['installation_error','registration_proxy','registration_proxy_result','installation_request'])
    lower('container_error_store', 0x1beef8, dict(error='rsi',cell='rax',before='opaque(rax+24,1)'), ['container_error_record'])
    lower('container_error_record', 0x1bce99, dict(context='rdi',error='rsi',object='opaque(rsi,128)'))
    s['final_scan_results'].update(static_add=['enumeration_store','rebuild_response','enumerate_consumer'],
        remove=['container_error_store','container_error_record','container_registration_return'])
    # Original Foundation constructor, armed only for the selected request.
    # Retire the synchronous outer return watch to keep four hardware sites.
    c['images']['foundation'] = dict(image='/RuntimeRoot/System/Library/Frameworks/Foundation.framework/Foundation', sha256='1cb3f62a9e8ccfb1b01e456beefb6affc2f6d1ba22c7c8c401f5c7b76e1618c6', text_vm=0, fat_offset=16384)
    s['installation_request'].update(remove=['container_registration_return'], static_add=['installation_error_constructor'])
    s['installation_error_constructor'] = dict(image='foundation', vm=0x99bbce,
        capture=dict(birth='thread_birth()', receiver='rdi', selector='string(rsi)',
            domain='rdx', domain_object='opaque(rdx,64)', domain_bytes='opaque(word(rdx+16),128)',
            code='rcx', user_info='r8', caller='word(rsp)', chain='return_chain(rbp)'),
        remember=True, static_add=['installation_error_constructed'])
    s['installation_error_constructed'] = dict(image='foundation', vm=0x99bc88,
        capture=dict(birth='thread_birth()', error='rax', object='opaque(rax,128)',
            caller='word(rsp)', chain='return_chain(rbp)'),
        static_add=['installation_error_constructor'])
    s['installation_error']['capture']['chain'] = 'return_chain(rbp)'
    s['connection_namespace']['static_add'] = ['foundation_mach_create']
    def foundation_stage(name, vm, capture, following=(), **kw):
        s[name] = dict(image='foundation', vm=vm, capture=dict(birth='thread_birth()', **capture), static_add=list(following), **kw)
    foundation_stage('foundation_mach_create', 0xb6da92,
        dict(connection='rbx', name='string(rdi)', queue='rsi', flags='rdx'),
        ['foundation_mach_created'], remember=True)
    foundation_stage('foundation_mach_created', 0xb6da97,
        dict(connection='rbx', xpc='rax', object='opaque(rax,320)'), ['connection_initialized'], remember=True)
    s['connection_initialized'].update(remove=['container_registration_return'], static_add=['installation_connected','installation_endpoint_lookup'])
    def xpc_stage(name, vm, capture, following=(), **kw):
        s[name] = dict(image='xpc', vm=vm, capture=dict(birth='thread_birth()', **capture), static_add=list(following), **kw)
    xpc_stage('installation_endpoint_lookup', 0xbdcc,
        dict(connection='rbx', name='string(rdi)', type='rsi', handle='rdx', lookup_handle='rcx',
            flags='r9', output='word(rsp+8)', caller='return_chain(rbp)'),
        ['installation_endpoint_request'], remember=True)
    xpc_stage('installation_endpoint_request', 0x395e,
        dict(routine='rdi', request='rsi', request_object='opaque(rsi,512)', reply_out='rdx'),
        ['installation_endpoint_response'], remember=True)
    xpc_stage('installation_endpoint_response', 0x3963,
        dict(result='rax & 0xffffffff', reply='word(saved["installation_endpoint_request"]["reply_out"])',
            reply_object='opaque(word(saved["installation_endpoint_request"]["reply_out"]),512)'),
        ['installation_endpoint_result'])
    xpc_stage('installation_endpoint_result', 0xbdd1,
        dict(result='rax & 0xffffffff', port='opaque(saved["installation_endpoint_lookup"]["output"],4)',
            connection='rbx', object='opaque(rbx,320)'))
    s['container_callback']['remove'] += ['installation_endpoint_lookup','installation_endpoint_request','installation_endpoint_response','installation_endpoint_result']
    s['container_callback']['remove'] += ['installation_error_constructor','installation_error_constructed']
    # Authenticate dictionary namespaces by executed setters, independently of
    # protocol routine IDs. Retire the outer connection watch during this scope.
    s['installation_endpoint_lookup'].update(static_add=['lookup_type'], remove=['installation_connected'])
    for name, vm, following in (
        ('lookup_type',0x38b6,'lookup_handle'),
        ('lookup_handle',0x38c8,'lookup_lookup_handle'),
        ('lookup_lookup_handle',0x38de,'lookup_flags'),
        ('lookup_flags',0x38f0,'lookup_name'),
        ('lookup_name',0x3902,'installation_endpoint_request')):
        xpc_stage(name,vm,dict(request='rdi',key='string(rsi)',
            value='string(rdx)' if name=='lookup_name' else 'rdx'),[following],remember=True)
    s['installation_endpoint_request']['static_add']=['bootstrap_pipe_call']
    xpc_stage('bootstrap_pipe_call',0x32db,
        dict(pipe='rdi',pipe_object='opaque(rdi,64)',routine='rsi',request='rdx',
             reply_out='rcx',flags='r8',caller='return_chain(rbp)'),
        ['bootstrap_pipe_entry','bootstrap_pipe_return'],remember=True)
    xpc_stage('bootstrap_pipe_entry',0x23670,
        dict(pipe='rdi',routine='rsi',request='rdx',reply_out='rcx',flags='r8',caller='word(rsp)'),
        ['bootstrap_pack'],remember=True)
    xpc_stage('bootstrap_pack',0x2371b,
        dict(pipe='rdi',routine='rsi',request='rdx',reply_port='rcx',pack_flags='r8',direction='r9'),
        ['bootstrap_wire_call'],remember=True)
    xpc_stage('bootstrap_wire_call',0x237ef,
        dict(serializer='rdi',header='rsi',header_bytes='opaque(rsi,128)',options='rdx',length='rcx',reply_port='r8'),
        ['bootstrap_wire_return'],remember=True)
    xpc_stage('bootstrap_wire_return',0x237f4,
        dict(result='rax & 0xffffffff',header='saved["bootstrap_wire_call"]["header"]',
             header_bytes='opaque(saved["bootstrap_wire_call"]["header"],128)'),remember=True)
    xpc_stage('bootstrap_pipe_return',0x32e0,
        dict(result='rax & 0xffffffff',reply='word(saved["bootstrap_pipe_call"]["reply_out"])',
             reply_object='opaque(word(saved["bootstrap_pipe_call"]["reply_out"]),512)'),
        ['bootstrap_error_extract','bootstrap_reply_release','installation_endpoint_response'],remember=True,
        remove=['bootstrap_pipe_entry','bootstrap_pack','bootstrap_wire_call','bootstrap_wire_return'])
    xpc_stage('bootstrap_error_extract',0x3314,
        dict(reply='rdi',key='string(rsi)'),['bootstrap_error_extracted'],remember=True)
    xpc_stage('bootstrap_error_extracted',0x3319,dict(error='rax'),remember=True)
    xpc_stage('bootstrap_reply_release',0x332a,
        dict(reply='rdi',error='r14',reply_object='opaque(rdi,512)'),remember=True)
    s['installation_endpoint_response']['remove']=['bootstrap_error_extract','bootstrap_error_extracted','bootstrap_reply_release']
    s['installation_endpoint_result']['static_add']=['installation_connected']
    # R16 is opt-in: first selected-thread endpoint lookup after the observed
    # builder call site. This establishes ordering, not builder causality.
    import os
    if (os.environ.get('XSIM_DISPLAY_PENDING_LOOKUP') == '1'
            or os.environ.get('XSIM_DISPLAY_DATABASE_BOOTSTRAP') == '1'):
        s['builder_request']['static_add'].append('pending_lookup')
        def pending(name, vm, capture, following=(), **kw):
            xpc_stage(name, vm, {k:v for k,v in capture.items() if k != "birth"}, following, selected_only=True, **kw)
        pending('pending_lookup', 0x3862, dict(
            name_pointer='rdi', name='string(rdi)', name_raw='opaque(rdi,128)',
            type='rsi & 0xffffffff', handle='rdx', lookup_handle='rcx',
            instance='r8', flags='r9', cputypes='word(rsp+8)',
            port_out='word(rsp+16)', boolean_out='word(rsp+24)',
            caller='word(rsp)', caller_mapping='mapping_row(word(rsp))',
            caller_bytes='opaque(word(rsp),32)', frames='opaque(rbp,256)',
            chain='return_chain(rbp)'), ['pending_request'], remember=True,
            remove=['seeding_dispatch'], next_address='word(rsp)', add=['pending_return'])
        pending('pending_request', 0x395e, dict(
            routine='rdi & 0xffffffff', request='rsi', request_raw='opaque(rsi,128)',
            reply_out='rdx', reply_before='opaque(rdx,8)'),
            ['pending_pipe_call'], remember=True)
        # Keep the caller output distinct from the interface-local reply slot.
        # At most four watches: saved endpoint return plus these three.
        pending('pending_pipe_call', 0x32db,
            dict(s['bootstrap_pipe_call']['capture']),
            ['pending_pipe_return','pending_mach_call'], remember=True)
        pending('pending_pipe_return', 0x32e0, dict(
            status='rax & 0xffffffff',
            internal_reply_out='saved["pending_pipe_call"]["reply_out"]',
            internal_slot='opaque(saved["pending_pipe_call"]["reply_out"],8)',
            reply='word(saved["pending_pipe_call"]["reply_out"])',
            reply_raw='opaque(word(saved["pending_pipe_call"]["reply_out"]),128)'),
            ['pending_error_extract','pending_reply_release','pending_response'], remember=True)
        pending('pending_error_extract', 0x3314,
            dict(s['bootstrap_error_extract']['capture'], key_raw='opaque(rsi,16)'),
            ['pending_error_extracted'], remember=True)
        pending('pending_error_extracted', 0x3319,
            dict(s['bootstrap_error_extracted']['capture'], scalar='rax & 0xffffffff'), remember=True)
        pending('pending_reply_release', 0x332a,
            dict(s['bootstrap_reply_release']['capture']), remember=True)
        pending('pending_mach_call', 0x242a6, dict(
            message='rdi', options='rsi & 0xffffffff', send_size='rdx & 0xffffffff',
            receive_limit='rcx & 0xffffffff', receive_port='r8 & 0xffffffff',
            timeout='r9 & 0xffffffff', notify='word(rsp) & 0xffffffff',
            wire='mach_message(rdi)', wire_extent='opaque(rdi,256)'), ['pending_mach_return'], remember=True)
        pending('pending_mach_return', 0x242ab, dict(
            status='rax & 0xffffffff', wire_extent='opaque(saved["pending_mach_call"]["message"],256)',
            wire='mach_message(saved["pending_mach_call"]["message"]) if (rax & 0xffffffff)==0 and (saved["pending_mach_call"]["options"] & 2) else None'),
            remember=True)
        pending('pending_response', 0x3963, dict(status='rax & 0xffffffff',
            reply_slot_after='opaque(saved["pending_request"]["reply_out"],8)',
            reply='word(saved["pending_request"]["reply_out"]) if (rax & 0xffffffff)==0 else None',
            reply_raw='opaque(word(saved["pending_request"]["reply_out"]),128) if (rax & 0xffffffff)==0 else None'), remember=True,
            remove=['pending_error_extract','pending_error_extracted','pending_reply_release'])
        pending('pending_return', 0, dict(status='rax & 0xffffffff',
            port='opaque(saved["pending_lookup"]["port_out"],4) if (rax & 0xffffffff)==0 else None',
            boolean='opaque(saved["pending_lookup"]["boolean_out"],1) if (rax & 0xffffffff)==0 else None',
            caller='saved["pending_lookup"]["caller"]'), remember=True, once=False, finish=True)
    if os.environ.get('XSIM_DISPLAY_POST_DIAGNOSTICD') == '1':
        # Begin at the original builder, retaining image/birth/read/site bounds.
        c['initial'] = ['builder_request']
        s['builder_request']['select_thread'] = True
        s['pending_return'].update(once=True, finish=False,
            static_add=['diagnostic_error_branch'], remove=['pending_mach_return'])
        xpc_stage('diagnostic_error_branch', 0x23493, dict(
            value='rax & 0xffffffff', port='rbx & 0xffffffff',
            caller='word(rbp+8)', same_caller='saved["pending_lookup"]["caller"]',
            branch_bytes='opaque(rip-7,9)'), ['diagnostic_pipe_null'], selected_only=True)
        xpc_stage('diagnostic_pipe_null', 0x23425, dict(value='rbx',
            caller='word(rbp+8)'), ['diagnostic_log_return'], selected_only=True)
        c['images']['trace'] = dict(image='/RuntimeRoot/usr/lib/system/libsystem_trace.dylib',
            sha256='7af6b3407f78b0d38639cfb00f867a1dd0bd9f1882904f49bf0fdf0f09d9c1e6', text_vm=0, fat_offset=16384)
        s['diagnostic_log_return'] = dict(image='trace', vm=0x1608d,
            selected_only=True, capture=dict(birth='thread_birth()', value='rax',
            branch='opaque(rip,18)', chain='return_chain(rbp)'),
            static_add=['diagnostic_original_caller'])
        s['diagnostic_original_caller'] = dict(vm=0xaaffd, selected_only=True,
            capture=dict(birth='thread_birth()', value='rax', chain='return_chain(rbp)',
                bytes='opaque(rip,48)'), static_add=['persistent_request'])
        add('persistent_request', 0xaabf4, dict(flags='rdi & 0xffffffff',
            recovery='rsi & 255', version_out='rdx', error_out='rcx',
            chain='return_chain(rbp)'), ['persistent_result'], remember=True, selected_only=True)
        add('persistent_result', 0xaabf9, dict(value='rax',
            error='word(saved["persistent_request"]["error_out"])',
            error_object='opaque(word(saved["persistent_request"]["error_out"]),128)'),
            ['seeding_dispatch'], selected_only=True)
    return c


def install_readiness_renderer():
    """Share bounded readiness only; receipts are never transaction identity."""
    from tools import observe_display_container_error as observer
    if getattr(observer.registration_render, '_display_readiness', False): return
    original = observer.registration_render
    def wrapped(config):
        script = original(config)
        script = script.replace('def memory(a, n):', READINESS_HELPERS + '\ndef memory(a, n):')
        script = script.replace('word=word, string=string,', 'selected_send_ready=selected_send_ready, word=word, string=string,')
        return script.replace("            if next_stage is not None: add(next_stage)",
            "            if next_stage is not None: add(next_stage)\n            display_readiness(role)")
    wrapped._display_readiness = True
    observer.registration_render = wrapped


READINESS_HELPERS = r'''
def readiness_root():
    path = CONFIG.get('observer_ready_path')
    return pathlib.Path(path).parents[2] if path else None
def live_receipt(row):
    try:
        raw=pathlib.Path('/proc/%d/stat'%row['pid']).read_text()
        return raw[raw.rindex(')')+2:].split()[19] == str(row['birth']) and pathlib.Path('/proc/%d/ns/pid'%row['pid']).readlink().as_posix() == row['pid_namespace']
    except (OSError,KeyError): return False
def selected_send_ready():
    root=readiness_root()
    if root is None: return True # standalone qualification fixture
    try:
        row=json.loads((root/'selected-send.json').read_text())
        return row['generation']==str(root) and live_receipt(row)
    except (OSError,ValueError,KeyError): return False
def display_readiness(role):
    root=readiness_root()
    if root is None or role not in ('ownership','pending_mach_call'): return
    row=dict(generation=str(root),pid=pid,birth=start,
        pid_namespace=pathlib.Path('/proc/%d/ns/pid'%pid).readlink().as_posix(),
        monotonic_ns=time.monotonic_ns(),role=role,thread=list(gdb.selected_thread().ptid),
        scope='readiness and selection only; no audit or delivery identity')
    if role=='pending_mach_call':
        row['selected']=saved[role]
        deadline=time.monotonic()+2
        while True:
            try:
                receiver=json.loads((root/'receiver-armed.json').read_text())
                if receiver['generation']==str(root) and live_receipt(receiver): break
            except (OSError,ValueError,KeyError): pass
            if time.monotonic()>=deadline: raise ValueError('receiver readiness timeout before selected send')
            time.sleep(.01)
        row['receiver_armed']=receiver
    name='receiver-armed' if role=='ownership' else 'selected-send'
    path=root/(name+'.json');tmp=root/(name+'.tmp')
    tmp.write_text(json.dumps(row));tmp.replace(path)
'''
