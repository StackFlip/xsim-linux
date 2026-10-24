"""Read-only state for the pinned launchd_sim/libdispatch signal route.

Offsets come from the authenticated binary catalog, not a guessed allocator.
kevent_qos_s: XNU f6217f89 bsd/sys/event_private.h:115-124; signal/error
constants: bsd/sys/event.h:75,175. No inferior calls or writes occur here.
"""
from observe_parent_unload import PARENT_SHA, number

DISPATCH_SHA = 'c8916ca8cc53d106df692b89a087324a6ce0b7b74e0772d95b6f1fbf3351c459'
PARENT_SITES = frozenset((0x10003d0a8, 0x10003d0b8, 0x10003d0c9, 0x100028a9c,
    0x100028b8d, 0x100028aad, 0x100028b1a, 0x100028b1f, 0x100028b3b,
    0x100028b40, 0x100028b4d, 0x100028b60, 0x100028b72, 0x10001043b,
    0x100019d65, 0x100019d6a, 0x100028b77, 0x100010443, 0x100010448))
ROUTE_SITES = {
    'create-call': (PARENT_SHA, 0x100028b3b),
    'create-return': (PARENT_SHA, 0x100028b40),
    'context': (PARENT_SHA, 0x100028b4d),
    'handler': (PARENT_SHA, 0x100028b60),
    'activation': (PARENT_SHA, 0x10001043b),
    'queue-activate': (PARENT_SHA, 0x100010443),
    'dispatch-main': (PARENT_SHA, 0x100010448),
    'kevent': (DISPATCH_SHA, 0x26934),
    'merge': (DISPATCH_SHA, 0x1915c),
    'invoke': (DISPATCH_SHA, 0x18018),
    'callback': (PARENT_SHA, 0x100028b8d),
}
FINAL_ROLES = frozenset(('kevent', 'merge', 'invoke', 'callback'))
MASK = (1 << 64) - 1


def validate_route(config):
    production = not config.get('qualification_only')
    route = config.get('signal_route')
    for phase in config['phases']:
        for site in phase['sites']:
            image = config['images'][site['image']]
            pin, vm = image['sha256'], number(site['vm_address'])
            role = site.get('route_role')
            if role and role not in ROUTE_SITES:
                raise ValueError('unsupported signal route role')
            if production:
                if not ((pin == PARENT_SHA and vm in PARENT_SITES) or
                        (pin == DISPATCH_SHA and role in FINAL_ROLES and
                         (pin, vm) == ROUTE_SITES[role])):
                    raise ValueError('production per-image site allowlist mismatch')
                if role and (pin, vm) != ROUTE_SITES[role]:
                    raise ValueError('production route role/image/VM mismatch')
                if pin == DISPATCH_SHA and not route:
                    raise ValueError('dispatch sites require explicit signal route')
    if not route:
        return
    if 'max_events' not in config:
        raise ValueError('signal route requires explicit max_events')
    if production:
        if set(config['images']) != {route['parent_image'], route['dispatch_image']}:
            raise ValueError('signal route requires exactly parent and dispatch images')
        if config['images'][route['parent_image']]['sha256'] != PARENT_SHA or config['images'][route['dispatch_image']]['sha256'] != DISPATCH_SHA:
            raise ValueError('signal route image pins mismatch')
        for name, expected in (('source_vm', 0x10005f860), ('queue_vm', 0x10005f180), ('domain_vm', 0x10005f850),
                               ('callback_vm', 0x100028b8d), ('type_vm', 0x100057100)):
            if number(route[name]) != expected:
                raise ValueError('production topology global mismatch')
        if 'type_literal' in route:
            raise ValueError('literal type is authored qualification only')
    if ('type_vm' in route) == ('type_literal' in route):
        raise ValueError('exactly one type_vm or qualification type_literal required')
    roles = [s.get('route_role') for p in config['phases'] for s in p['sites']]
    if not set(ROUTE_SITES) <= set(roles):
        raise ValueError('complete setup/queue/final route roles required')
    final = [p for p in config['phases'] if p.get('unload')]
    if len(final) != 1 or len(final[0]['sites']) != 4 or {s.get('route_role') for s in final[0]['sites']} != FINAL_ROLES:
        raise ValueError('exactly four final route hardware sites required')
    main = [s for p in config['phases'] for s in p['sites'] if s.get('route_role') == 'dispatch-main']
    activation = [s for p in config['phases'] for s in p['sites'] if s.get('route_role') == 'activation']
    if len(main) != 1 or not main[0].get('advance') or main[0].get('next_phase') != final[0]['name']:
        raise ValueError('dispatch-main must rotate to final phase')
    if len(activation) != 1 or not activation[0].get('advance'):
        raise ValueError('activation return must rotate to queue phase')
    queue = [p for p in config['phases'] if main[0] in p['sites']][0]
    if {s.get('route_role') for s in queue['sites']} != {'queue-activate', 'dispatch-main', 'callback'} or len(queue['sites']) != 3:
        raise ValueError('queue phase requires callback/activate/dispatch-main')


class SignalRoute:
    def __init__(self, config, memory, emit):
        self.config, self.memory, self.emit = config, memory, emit
        self.topology = None
        self.created = self.created_queue = self.domain = self.handler = None
        self.queue_seen = self.main_seen = False
        self.pending = {}
        self.selected = self.merged = self.invoked = self.callbacks = 0
        self.sequence = 0
        self.last_merge = None

    @property
    def ready(self):
        return bool(self.topology and self.queue_seen and self.main_seen)

    def capture(self, role, regs, tid, slide):
        # Raw values survive *every* read and guard failure, including later reads.
        self.sequence += 1
        row = dict(role=role, tid=tid, registers=regs, reads={}, classification='uninterpreted',
                   route_sequence=self.sequence, timestamp_meaning='observer collection time, not execution timestamp')
        budget = 0

        def read(name, address, size=8):
            nonlocal budget
            if size not in (4, 8) or budget + size > 96:
                raise ValueError('signal route scalar budget exceeded')
            budget += size
            rawrow = dict(address=address, size=size)
            row['reads'][name] = rawrow
            try:
                raw = self.memory(address, size)
                rawrow['raw_hex'] = raw.hex()
                if len(raw) != size:
                    raise ValueError('short signal route scalar read')
                rawrow.update(unsigned=int.from_bytes(raw, 'little'), signed=int.from_bytes(raw, 'little', signed=True))
                return rawrow['unsigned']
            except Exception as error:
                rawrow['error'] = repr(error)
                raise

        def require(test, message):
            if not test:
                raise ValueError(message)

        def topology():
            source = read('S', number(self.config['source_vm']) + slide)
            queue = read('Q', number(self.config['queue_vm']) + slide)
            domain = read('domain', number(self.config['domain_vm']) + slide)
            require(source and queue and domain, 'zero setup topology pointer')
            unote = read('U', source + 0x58)
            target = read('source_target', source + 0x18)
            owner = (~read('complemented_owner', unote + 8)) & MASK
            value = dict(source=source, unote=unote, queue=queue, domain=domain)
            require(source == self.created and queue == self.created_queue and domain == self.domain,
                    'created source/queue/context topology mismatch')
            require(unote and owner == source and target == queue, 'S/U/Q topology mismatch')
            if self.topology:
                require(value == self.topology, 'setup topology changed')
            return value

        try:
            if role == 'create-call':
                expected_type = (read('imported_signal_type', number(self.config['type_vm']) + slide)
                                 if 'type_vm' in self.config else number(self.config['type_literal']))
                row['source_create_arguments'] = dict(type=regs['rdi'], signal=regs['rsi'], mask=regs['rdx'], queue=regs['rcx'])
                row['expected_signal_type'] = expected_type
                require(expected_type and regs['rdi'] == expected_type and regs['rsi'] == 15 and regs['rdx'] == 0,
                        'signal source create type/15/0 arguments mismatch')
                self.created_queue = regs['rcx']
                row['classification'] = 'source-create-entry'
            elif role == 'create-return':
                self.created = regs['rax']
                require(self.created, 'source creation returned null')
                row['classification'] = 'source-created'
            elif role == 'context':
                require(regs['rdi'] == self.created, 'context source mismatch')
                self.domain = regs['rsi']
                row['classification'] = 'source-context'
            elif role == 'handler':
                require(regs['rdi'] == self.created, 'handler source mismatch')
                self.handler = regs['rsi']
                row['classification'] = 'source-handler'
            elif role == 'activation':
                require(self.handler, 'source handler not observed')
                require(self.handler == number(self.config['callback_vm']) + slide, 'source handler callback mismatch')
                self.topology = topology()
                row.update(classification='activated-topology', topology=self.topology)
            elif role == 'queue-activate':
                require(self.topology and regs['rdi'] == self.topology['queue'], 'queue activation target mismatch')
                self.queue_seen = True
                row['classification'] = 'queue-activation-call'
            elif role == 'dispatch-main':
                require(self.queue_seen, 'dispatch_main before queue activation')
                topology()
                self.main_seen = True
                row['classification'] = 'dispatch-main-after-queue-return'
            elif role == 'recheck':
                require(self.ready, 'signal route not ready')
                topology()
                row['classification'] = 'pre-unload-topology'
            elif role == 'kevent':
                event = regs['rsi']
                ident = read('ident', event)
                packed = read('filter_flags', event + 8, 4)
                read('qos', event + 12, 4)
                read('udata', event + 16)
                read('fflags', event + 24, 4)
                read('xflags', event + 28, 4)
                read('data', event + 32)
                owner = (~read('unote_owner', regs['rdi'] + 8)) & MASK
                filter_value = (packed & 0xffff) - (0x10000 if packed & 0x8000 else 0)
                flags = packed >> 16
                row['decoded'] = dict(ident=ident, filter=filter_value, flags=flags,
                                      data=row['reads']['data']['signed'], owner=owner)
                require(self.ready, 'kevent before final route ready')
                selected = regs['rdi'] == self.topology['unote']
                if selected:
                    require(owner == self.topology['source'], 'selected unote owner mismatch')
                if not selected or ident != 15 or filter_value != -6:
                    row['classification'] = 'unrelated-note'
                elif flags & 0x4000:
                    row['classification'] = 'selected-error-note'
                elif row['decoded']['data'] <= 0:
                    row['classification'] = 'selected-drop-note'
                else:
                    require(tid not in self.pending, 'selected note overtook unmatched source merge')
                    self.pending[tid] = dict(flags=flags, data=row['decoded']['data'], unote=regs['rdi'])
                    self.selected += 1
                    row['classification'] = 'selected-note'
            elif role == 'merge':
                require(self.ready, 'source merge before final route ready')
                row['raw_arguments'] = dict(unote=regs['rdi'], flags=regs['rsi'] & 0xffffffff,
                    data=regs['rdx'], priority=regs['rcx'])
                if regs['rdi'] != self.topology['unote']:
                    row['classification'] = 'unrelated-source-merge'
                else:
                    previous = self.pending.get(tid)
                    require(previous is not None, 'selected source merge without same-thread selected note')
                    require(previous['flags'] == row['raw_arguments']['flags'] and
                            previous['data'] == regs['rdx'], 'selected source merge flags/data/order mismatch')
                    del self.pending[tid]
                    self.merged += 1
                    self.last_merge = dict(tid=tid, route_sequence=self.sequence)
                    row['classification'] = 'selected-source-merge'
            elif role == 'invoke':
                require(self.ready, 'source invoke before final route ready')
                if regs['rdi'] != self.topology['source']:
                    row['classification'] = 'unrelated-source-invoke'
                else:
                    require(read('source_target', regs['rdi'] + 0x18) == self.topology['queue'], 'source invocation target queue mismatch')
                    if not self.selected:
                        row['classification'] = 'selected-invoke-before-event'
                    else:
                        require(tid not in self.pending, 'same-thread selected invocation before matched source merge')
                        if not self.last_merge:
                            row['classification'] = 'selected-invoke-before-collected-merge'
                            row['ordering'] = 'cross-thread collection order; execution order and causality unknown'
                        else:
                            self.invoked += 1
                            row['classification'] = 'selected-source-invoke'
                            row['last_matched_merge'] = self.last_merge
                            row['ordering'] = ('same-thread program order after matched merge' if self.last_merge['tid'] == tid
                                else 'cross-thread observer collection order only; execution order and causality unknown')
            elif role == 'callback':
                if not self.topology:
                    row['classification'] = 'callback-before-activation'
                else:
                    require(regs['rdi'] == self.topology['domain'], 'callback domain mismatch')
                    self.callbacks += 1
                    row['classification'] = 'selected-callback'
                    row['ordering'] = 'callback entry observed; causality from a particular selected event unknown'
            else:
                raise ValueError('unsupported signal route capture')
        except Exception as error:
            row['error'] = repr(error)
            self.emit('signal-route', **row)
            raise
        self.emit('signal-route', **row)
        return row

    def summary(self):
        return dict(topology=self.topology, queue_activation=self.queue_seen, dispatch_main=self.main_seen,
                    selected_notes=self.selected, matched_merges=self.merged, post_event_invocations=self.invoked,
                    callbacks=self.callbacks, unmatched_notes=self.pending,
                    ordering_limits='Timestamps are collection times. Cross-thread execution order/causality unknown; repeated invokes are not separate deliveries.',
                    public_child_selection='UNKNOWN', child_delivery='UNKNOWN', original_waiter='UNKNOWN')
