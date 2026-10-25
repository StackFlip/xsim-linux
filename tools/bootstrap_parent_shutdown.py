#!/usr/bin/env python3
"""Bootstrap's narrow shutdown configuration for the retained hardware observer.

Reuse observe_parent_startup's FIFO/exec rendezvous, thread tracking, hardware
rotation and signal-preserving detach. Add pinned shutdown sites and bounded
read-only service/domain snapshots. No provider or Apple image is changed.
"""
import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import observe_parent_startup as startup
from observe_parent_unload import PARENT_SHA, number, save, sha256
from parent_signal_route import PARENT_SITES

EXTRA_SITES = frozenset((0x100021833, 0x1000226a8, 0x100021c35,
                        0x100019ac2, 0x100043138, 0x100037f48, 0x100037f4d))


def validate(config):
    # Keep the original structural/ABI validation, then pin this adapter's
    # additional original sites independently of the signal-route experiment.
    structural = dict(config, qualification_only=True)
    if config.get('signal_route'):
        raise ValueError('signal-route experiment is outside this adapter')
    startup.validate(structural)
    if not config.get('qualification_only'):
        if not config.get('wrapper_ready'):
            raise ValueError('completed wrapper ready evidence required')
        for phase in config['phases']:
            for site in phase['sites']:
                if (config['images'][site['image']]['sha256'] != PARENT_SHA or
                        number(site['vm_address']) not in PARENT_SITES | EXTRA_SITES):
                    raise ValueError('shutdown original image/site pin mismatch')


def phases():
    def site(name, vm, **kw):
        return dict(name=name, image='parent', vm_address=hex(vm), **kw)
    def read(name, register, offset=0, size=8, **kw):
        return dict(name=name, register=register, offset=offset, size=size, **kw)
    return [
        dict(name='paths-and-guard', sites=[
            site('paths-store', 0x10003d0c9),
            site('setup-entry', 0x100028a9c),
            site('guard', 0x100028aad, advance=True,
                 reads=[read('paths', 'rax')],
                 branches=[dict(read='paths', equals=0, phase='guard-skipped')])]),
        dict(name='signal-and-source', sites=[
            site('signal-call', 0x100028b1a), site('signal-return', 0x100028b1f),
            site('create-call', 0x100028b3b), site('create-return', 0x100028b40, advance=True)]),
        dict(name='context-handler-activation', sites=[
            site('context', 0x100028b4d), site('handler', 0x100028b60),
            site('activate-tail', 0x100028b72, advance=True,
                 reads=[read('caller-return', 'rsp', expect_vm=0x10001043b)])]),
        dict(name='activation-and-queue-return', sites=[
            site('activation-return', 0x10001043b),
            site('queue-activate', 0x100010443),
            site('dispatch-main', 0x100010448, advance=True),
            site('callback', 0x100028b8d)]),
        dict(name='unload', unload=True, sites=[
            site('callback', 0x100028b8d, advance=True),
            site('domain-entry', 0x100021833),
            site('service-removal', 0x1000226a8)]),
        dict(name='shutdown-domain', sites=[
            site('domain-entry', 0x100021833, advance=True),
            site('service-removal', 0x1000226a8)]),
        dict(name='child-selection', sites=[
            site('service-removal', 0x1000226a8),
            site('child-domain', 0x100021c35),
            site('service-stop', 0x100019ac2),
            site('proc-call', 0x100019d65, role='send', advance=True)]),
        dict(name='public-operation', sites=[
            site('public-proc-terminate', 0x100043138),
            site('proc-return', 0x100019d6a, role='return', advance=True),
            site('service-removal', 0x1000226a8)]),
        dict(name='original-wait', sites=[
            site('wait-call', 0x100037f48), site('wait-return', 0x100037f4d),
            site('proc-call', 0x100019d65, role='send'),
            site('proc-return', 0x100019d6a, role='return')]),
        dict(name='guard-skipped', unload=True, sites=[
            site('guard-skip-return', 0x100028b77),
            site('callback', 0x100028b8d), site('domain-entry', 0x100021833)])]


def snapshot(memory, kind, regs):
    """Keep partial raw reads on failure. Reads describe layout, not semantics."""
    out = dict(kind=kind, reads={})
    def read(name, address, size):
        row = out['reads'][name] = dict(address=address, size=size)
        try:
            raw = memory(address, size)
            row['raw_hex'] = raw.hex()
            if len(raw) != size:
                raise ValueError('short shutdown snapshot read')
            return raw
        except Exception as error:
            row['error'] = repr(error)
            return None
    domain = service = None
    if kind in ('callback', 'domain-entry', 'child-domain'):
        domain = regs['rdi']
    elif kind == 'context':
        domain = regs['rsi']
    elif kind == 'service-removal':
        domain, service = regs['rdi'], regs['rdx']
    elif kind in ('service-stop', 'proc-call'):
        service = regs['rdi']
    if service:
        out['service'] = service
        raw = read('service', service, 0x480)
        label = read('service-label', service+0x480, 128)
        if label is not None:
            out['label'] = label.split(b'\0', 1)[0].decode('utf-8', 'replace')
        if raw is not None:
            out.update(pid=int.from_bytes(raw[0x3a0:0x3a4], 'little', signed=True),
                       state=raw[0x1a0], owner=int.from_bytes(raw[0xf8:0x100], 'little'))
            domain = domain or out['owner']
    if domain:
        out['domain'] = domain
        raw = read('domain', domain, 0x3e8)
        if raw is not None:
            out['domain_flags'] = int.from_bytes(raw[0x3e0:0x3e4], 'little')
            out['domain_type_pointer'] = int.from_bytes(raw[0x68:0x70], 'little')
            out['child_head'] = int.from_bytes(raw[0x138:0x140], 'little')
    return out


class Observer(startup.Observer):
    def emit(self, kind, **fields):
        if kind == 'hardware':
            fields['shutdown_snapshot'] = snapshot(self.memory, fields['name'], fields['registers'])
        super().emit(kind, **fields)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--seconds', type=float, default=180)
    args = parser.parse_args()
    if not 0 < args.seconds <= 600:
        parser.error('positive bound <=600 seconds required')
    config_path, output = Path(args.config), Path(args.output)
    config = json.loads(config_path.read_text())
    validate(config)
    output.mkdir(parents=True, exist_ok=False)
    (output/'config.json').write_bytes(config_path.read_bytes())
    started = time.monotonic()
    observer = Observer(config, output, args.seconds)
    observer.record['shutdown_adapter_sha256'] = sha256(__file__)
    code = observer.run()
    save(output/'driver.json', dict(command=sys.argv, exit_code=code,
         elapsed_seconds=time.monotonic()-started, source_sha256=sha256(__file__),
         startup_source_sha256=sha256(startup.__file__),
         runtime_image_sha256=config.get('runtime_image_sha256', 'UNKNOWN'),
         provider_snapshot_sha256=config.get('provider_snapshot_sha256', 'UNKNOWN')))
    return code


if __name__ == '__main__':
    sys.exit(main())
