"""Render a read-only, four-hardware-site LaunchServices transaction observer.

Derivations and parent readiness instructions live in the r29 store-observer-prep
handoff. This module does not attach, launch, stage, or enter a container.
"""
import argparse
import inspect
import json
from pathlib import Path
import struct
import time

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = Path('/mnt/DATA/xsim-linux-cache/runtime26-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')
CS = '/RuntimeRoot/System/Library/Frameworks/CoreServices.framework/CoreServices'
FN = '/RuntimeRoot/System/Library/Frameworks/Foundation.framework/Foundation'
XPC = '/RuntimeRoot/usr/lib/system/libxpc.dylib'


def default_config():
    images = {
        XPC: {'sha256': 'e039e79b5d2ab833472a0c0b091117b83c8ce30104e83dc2e3d17dbbe4d3a313'},
        CS: {'sha256': 'f5c71c6e76b7564fac5342fb7be146862975ee07694aac8bd2c32f0f3e5207be'},
        FN: {'sha256': '1cb3f62a9e8ccfb1b01e456beefb6affc2f6d1ba22c7c8c401f5c7b76e1618c6'},
    }
    for suffix, image in images.items():
        image.update(path=str(RUNTIME / suffix.removeprefix('/RuntimeRoot/')),
                     text_vm=0, fat_offset=16384)
    return dict(images=images, original_image=CS, sites={
        'connection_created': [CS, 0xf770e],
        'request': [FN, 0xb6e62f],
        'completion': [CS, 0xfaeaa],
        'connection_dealloc': [FN, 0xb6e228]},
        callback=[CS, 0xfaeaa], max_events=96,
        selectors=['getServerStoreNonBlockingWithCompletionHandler:'],
        cached_peer=dict(nsxpc_anchor=[FN, 0xb71009], audit_anchor=[XPC, 0xc8d4], audit_lock_anchor=[XPC, 0xc8c3]),
        service_constants={str(0x288278): 'com.apple.lsd.system.mapdb',
                           str(0x288298): 'com.apple.lsd.mapdb'})


class StoreCapture:
    """Join observed object generations and copied completion-block captures."""
    def __init__(self, config, memory, resolve, validate=None):
        self.config, self.memory, self.resolve = config, memory, resolve
        self.validate, self.peer_validations = validate, None
        self.lifetimes, self.pending = {}, {}
        self.generation = self.transaction = self.emitted = self.suppressed = 0
        self.callback_processing_ns = self.callback_invocations = 0

    def word(self, address):
        return struct.unpack('<Q', self.memory(address, 8))[0]

    def cstring(self, address):
        data = bytearray()
        for offset in range(128):
            value = self.memory(address + offset, 1)
            if value == b'\0':
                return data.decode('utf-8')
            data.extend(value)
        raise ValueError('selector exceeds 128 bytes')

    def block(self, address):
        raw = self.memory(address, 80)
        invoke = struct.unpack_from('<Q', raw, 16)[0]
        captures = struct.unpack_from('<6Q', raw, 32)
        # These six byref captures and their forwarding loads are authenticated
        # by _LSCopyServerStore and its completion block, not inferred ivars.
        forwarding = [self.word(p + 8) for p in captures]
        return dict(address=address, bytes=raw.hex(), invoke=invoke,
                    captures=list(captures), forwarding=forwarding)

    def peer_snapshot(self, connection):
        layout = self.config.get('cached_peer')
        if not layout:
            return dict(unavailable='No authenticated peer layout configured.')
        if self.peer_validations is None:
            self.peer_validations = [self.validate(*layout[key]) for key in layout]
        flags = int.from_bytes(self.memory(connection + 0x24, 4), 'little')
        if flags & 0x40:
            return dict(nsxpc_flags=flags, unavailable='Original accessor rejects this external-connection variant.')
        xpc = self.word(connection + 8)
        if not xpc:
            return dict(nsxpc_flags=flags, xpc_connection=0, unavailable='Underlying XPC connection is null.')
        lock_before = self.memory(xpc + 0x58, 4)
        token = self.memory(xpc + 0x68, 32)
        token_again = self.memory(xpc + 0x68, 32)
        lock_after = self.memory(xpc + 0x58, 4)
        values = list(struct.unpack('<8I', token))
        return dict(nsxpc_flags=flags, xpc_connection=xpc,
                    cached_audit_bytes=token.hex(), cached_audit_values=values,
                    cached_audit_pid=values[5], cached_audit_version=values[7],
                    zero_token=not any(token), token_repeated_read_equal=token == token_again,
                    lock_before=lock_before.hex(), lock_after=lock_after.hex(),
                    coherence='raw all-stop sample; no lock is acquired; a stopped writer may hold the lock',
                    meaning='Cached connection audit data, not an observed Mach sender trailer. Linux peer identity and transport join remain unmeasured.',
                    authentication=self.peer_validations)

    def safe_peer_snapshot(self, connection):
        try:
            return self.peer_snapshot(connection)
        except Exception as error:
            return dict(unavailable='Authenticated cached-peer read failed', error=str(error))

    def capture(self, name, r, thread):
        started = time.monotonic_ns()
        self.callback_invocations += 1
        result = None
        try:
            if self.emitted >= self.config.get('max_events', 96):
                self.suppressed += 1
            else:
                result = self._capture(name, r, thread)
        finally:
            ended = time.monotonic_ns()
            self.callback_processing_ns += ended - started
        if result is None:
            return None
        self.emitted += 1
        result.update(kind='launchservices_store_' + name, monotonic_ns=ended,
                      callback_processing_start_ns=started, callback_processing_end_ns=ended,
                      callback_processing_ns=ended - started,
                      unix_time=time.time(), thread=list(thread))
        print(json.dumps(result), flush=True)
        return result

    def _capture(self, name, r, thread):
        if name == 'connection_created':
            connection = r['rax']
            if not connection:
                return dict(connection=0, creation_failed=True)
            self.generation += 1
            previous = self.lifetimes.get(connection)
            lifetime = dict(connection=connection, generation=self.generation,
                            service_object=r['rbx'], creation_thread=list(thread),
                            creation_monotonic_ns=time.monotonic_ns())
            image = self.config['callback'][0]
            lifetime['service'] = next((value for vm, value in self.config.get('service_constants', {}).items()
                if self.resolve(image, int(vm)) == r['rbx']), None)
            if lifetime['service'] is None:
                lifetime['service_unavailable'] = 'Object is not an authenticated static mapdb CFString; do not infer its text.'
            if previous:
                lifetime['previous_generation_without_dealloc'] = previous['generation']
            self.lifetimes[connection] = lifetime
            return dict(lifetime=lifetime)
        if name == 'connection_dealloc':
            lifetime = self.lifetimes.pop(r['rdi'], None)
            if lifetime is None:
                return None
            return dict(lifetime=lifetime, boundary='entry to original NSXPCConnection dealloc')
        if name == 'request':
            selector = self.cstring(r['rdx'])
            if selector not in self.config['selectors']:
                return None
            if self.word(r['r8'] + 16) != self.resolve(*self.config['callback']):
                return None
            block = self.block(r['r8'])
            self.transaction += 1
            lifetime = self.lifetimes.get(r['rdi'])
            result = dict(transaction=self.transaction, connection=r['rdi'], proxy=r['rcx'],
                          selector=selector, completion=block,
                          lifetime=dict(lifetime) if lifetime else None,
                          lifetime_unavailable=None if lifetime else 'Creation not observed; pointer alone is not a lifetime.',
                          cached_peer=self.safe_peer_snapshot(r['rdi']),
                          mach_header=None, mach_header_unavailable='No Mach message argument exists at this typed Objective-C method boundary.')
            key = tuple(block['forwarding'])
            self.pending.setdefault(key, []).append(result)
            return result
        if name == 'completion':
            block = self.block(r['rdi'])
            key = tuple(block['forwarding'])
            pending = self.pending.get(key, [])
            # Never force a match when more than one active request shares the
            # same forwarded byref captures.
            entry = pending.pop() if len(pending) == 1 else None
            if entry:
                self.pending.pop(key, None)
            live = self.lifetimes.get(entry['connection']) if entry else None
            same_lifetime = bool(live and entry['lifetime'] and live['generation'] == entry['lifetime']['generation'])
            peer = self.safe_peer_snapshot(entry['connection']) if same_lifetime else dict(unavailable='No matching live observed connection generation at completion.')
            return dict(cached_peer=peer, transaction=entry['transaction'] if entry else None,
                        connection=entry['connection'] if entry else None,
                        lifetime=entry['lifetime'] if entry else None,
                        match='six-forwarded-byref-captures' if entry else 'unmatched-or-ambiguous',
                        completion=block, store=r['rsi'], fsnode=r['rdx'],
                        listener_endpoint=r['rcx'], seeding=bool(r['r8'] & 0xff),
                        error=r['r9'], error_bytes=None,
                        error_decode='NSError is opaque; no calls or guessed layout.',
                        result='completion-with-opaque-nserror' if r['r9'] else 'completion-without-error')
        raise ValueError('unknown observer site ' + name)

    def summary(self):
        return dict(emitted=self.emitted, suppressed=self.suppressed,
                    callback_invocations=self.callback_invocations,
                    callback_processing_ns_lower_bound=self.callback_processing_ns,
                    callback_processing_scope='Only StoreCapture reader intervals, including suppressed calls. Excludes JSON emission, GDB all-stop, frame serialization, scheduling, attach and detach overhead.',
                    unclosed_lifetimes=list(self.lifetimes.values()),
                    pending_transactions=[entry['transaction'] for values in self.pending.values() for entry in values])


def render_gdb(config):
    """Return exact GDB text. Config and all emitted events are JSON serializable."""
    if set(config['sites']) != {'connection_created', 'request', 'completion', 'connection_dealloc'}:
        raise ValueError('exactly four named hardware sites are required')
    template = (ROOT / 'tools/bootstrap_logger_observer.gdb.in').read_text()
    # Reuse the already qualified trap/signal/detach and mapped-image engine.
    # Embed the new reader so the selected script pins its implementation bytes.
    template = template.replace('cadisplay_service', 'launchservices_store')
    setup = '''
CONFIG = json.loads(DEFAULT_CONFIG)
fixture_override = os.environ.get('XSIM_LS_FIXTURE_CONFIG')
if fixture_override:
    CONFIG = json.loads(fixture_override)
    assert CONFIG.get('qualification_only') is True
    fixture = pathlib.Path(CONFIG['images'][CONFIG['original_image']]['path'])
    assert fixture.read_bytes()[:4] == b'\\x7fELF', 'fixture override requires a synthetic ELF'
SITES = {name: [['image', suffix, vm, CONFIG['images'][suffix]['text_vm'],
                 CONFIG['images'][suffix]['fat_offset']], ['frame-chain']]
         for name, (suffix, vm) in CONFIG['sites'].items()}
GLOBALS_TABLE = {}
original = CONFIG['images'][CONFIG['original_image']]
TARGET = dict(original_path=original['path'], original_sha256=original['sha256'],
    map_suffix=CONFIG['original_image'], text_vm=original['text_vm'], text_file_offset=0,
    fat_offset=original['fat_offset'], preserve_sigtrap=True, selected_thread_only=True,
    hardware_breakpoints=True, checked_mapped_images={suffix: dict(sha256=image['sha256'],
        aliases=[image['path']]) for suffix, image in CONFIG['images'].items()},
    launchservices_store=CONFIG)
'''.replace('DEFAULT_CONFIG', repr(json.dumps(config)))
    old = "SITES = json.loads(r'''SITES_JSON''')\nGLOBALS_TABLE = json.loads(r'''GLOBALS_JSON''')\nTARGET = json.loads(r'''TARGET_JSON''')"
    assert old in template
    template = template.replace(old, setup)
    old = "    from tools.launchservices_store_observer import CADisplayServiceCapture\n    launchservices_store = CADisplayServiceCapture(TARGET['launchservices_store'], memory)"
    assert old in template
    # The class uses only struct, time, json and the two read-only callbacks.
    template = template.replace(old, "    from tools.observer_mapped_image import checked_image_site\n    resolve_ls = lambda suffix, vm: image_slide(suffix, CONFIG['images'][suffix]['text_vm'], CONFIG['images'][suffix]['fat_offset']) + vm\n    validate_ls = lambda suffix, vm: checked_image_site(gdb.selected_inferior().pid, maps(), suffix, resolve_ls(suffix, vm), CONFIG['images'][suffix]['sha256'], memory, [CONFIG['images'][suffix]['path']])\n    launchservices_store = StoreCapture(CONFIG, memory, resolve_ls, validate_ls)")
    template = template.replace('launchservices_store = None', inspect.getsource(StoreCapture) + '\nlaunchservices_store = None', 1)
    template = template.replace("sys.path.insert(0, '/workspace')", "sys.path.insert(0, %r)" % config.get('helper_root', str(ROOT)))
    return template


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    config = json.loads(args.config.read_text()) if args.config else default_config()
    args.output.write_text(render_gdb(config))


if __name__ == '__main__':
    main()
