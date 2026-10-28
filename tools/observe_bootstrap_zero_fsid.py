"""Observe the authenticated zero-FSID constructor and its actual caller path."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import observe_bootstrap_volume_attributes as volume
from tools.observe_bootstrap_volume_attributes import render


def configure(original, prepared):
    config = volume_configure(original, prepared)
    s = config['stages']
    config['max_events'] = 512
    # Keep the actual external return armed while observing each internal step.
    s['volume_producer']['static_add'] = ['zero_compare']
    def stage(vm, capture, following=None):
        spec = dict(vm=vm, image='csi', selected_only=True, capture=capture)
        if following:
            spec['static_add'] = [following]
        return spec
    s['zero_compare'] = stage(0x19819, dict(
        field='word(rsi+0x70) & 0xffffffff', flags="int_flags", attributes='rsi'))
    # EFLAGS is sampled through the renderer; no inferior execution is injected.
    s['zero_compare']['next_stage'] = "'zero_taken' if int_flags & 0x40 else 'zero_nonzero'"
    s['zero_taken'] = stage(0x19839, dict(output='rbx'), 'zero_store')
    s['zero_nonzero'] = stage(0x1981b, dict(attributes='rsi'), 'zero_store')
    s['zero_store'] = stage(0x1983b, dict(value='rax', output='rbx'), 'zero_ret')
    s['zero_ret'] = stage(0x19847, dict(result='rax', output="word(saved['volume_producer']['output'])", caller='word(rsp)'))
    s['volume_producer_return']['static_add'] = ['csi_null_test']
    s['csi_null_test'] = stage(0x1a28e, dict(value='word(rbp-0x30)', result='r13', flags='int_flags'))
    s['csi_null_test']['next_stage'] = "'csi_null_taken' if int_flags & 0x40 else 'csi_nonnull'"
    s['csi_null_taken'] = stage(0x1a2f4, dict(value='word(rbp-0x30)', result='r13'), 'url_return')
    s['csi_nonnull'] = stage(0x1a290, dict(value='word(rbp-0x30)'), 'url_return')
    # Tie error construction to this request, rather than a previous saved error.
    s['missing_value_error']['capture'].update(url="saved['url_entry']['url']", producer="saved['volume_producer']")
    cleanup = [n for n in s if n.startswith('zero_') or n.startswith('csi_null') or n == 'csi_nonnull']
    s['resource_return']['remove'] += cleanup
    return config


volume_configure = volume.configure
base_render = render

def render(config, source_root=None):
    script = base_render(config, source_root)
    return script.replace(
        "if spec.get('select_thread'): selected_thread=tid",
        "r['int_flags']=int(gdb.parse_and_eval('$eflags'))\n            if spec.get('select_thread'): selected_thread=tid")


def authenticate_constructor(path):
    import hashlib
    from xsim.macho import MachO
    data = Path(path).read_bytes()
    assert hashlib.sha256(data).hexdigest() == '291d08eefd4157b20fc158d860876a90fd31c0e3a1f365be9cdb81e18fe3c9c2'
    image = MachO.open(path)
    def code(vm, size):
        off = image.file_offset(vm)
        return image.data[off:off+size].hex()
    expected = '554889e54156534889d3837e7000741e4989f64983c670e82d480100be030000004889c74c89f2e83b480100eb0231c0488903b8010000005b415e5dc3'
    assert code(0x1980b, len(bytes.fromhex(expected))) == expected
    caller = '41ffd54189c583f802750f498b37488b55d04c89f7e887d8feff48837dd0007464'
    assert code(0x1a26f, len(bytes.fromhex(caller))) == caller
    return dict(sha256=hashlib.sha256(data).hexdigest(), constructor=expected, caller=caller,
                scope='entire constructor and caller through null conditional jump authenticated before attach')


def capture(output):
    import json
    from tools import run_bootstrap_lsd_user_container as c
    receipt = authenticate_constructor(c.RT/'System/Library/PrivateFrameworks/CoreServicesInternal.framework/CoreServicesInternal')
    (Path(output)/'constructor-authentication.json').write_text(json.dumps(receipt, indent=2))
    volume.configure = configure
    volume.render = render
    return volume.capture(output)

if __name__ == '__main__':
    capture(sys.argv[1])
