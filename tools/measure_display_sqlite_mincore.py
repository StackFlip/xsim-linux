"""Observe original SQLite tokenizer checks after SpringBoard loads applications."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import measure_display_registration_followup as followup
from tools import measure_display_render_present as display


def configuration(process, role):
    cfg = followup.configuration(process, role)
    if role != 'springboard':
        return cfg
    cfg['images']['sqlite'] = dict(
        image='/usr/lib/libsqlite3.dylib',
        sha256='3934dcee9b252a44e3732cb06dc8d12b712f6862733b4bff38d01c7b490c3e35',
        text_vm=0, fat_offset=16384)
    stages = cfg['stages']
    stages['applications_loaded']['static_add'] = ['mincore', 'tokenizer_validated']
    stages['mincore'] = dict(image='sqlite', vm=0x19f10c,
        accept='rsi == 8', remember=True,
        capture=dict(pointer='rdi', length='rsi', vector='rdx',
                     mapping='mapping_row(rdi)', caller='word(rsp)',
                     chain='return_chain(rbp)'),
        next_address='word(rsp)', add=['mincore_return'])
    stages['mincore_return'] = dict(
        capture=dict(result='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff',
                     errno='tsd_errno()', request="saved['mincore']"),
        static_add=['mincore'])
    stages['tokenizer_validated'] = dict(image='sqlite', vm=0x13080d,
        capture=dict(module='r12', chain='return_chain(rbp)'),
        remove=['mincore', 'mincore_return'])
    return cfg


if __name__ == '__main__':
    display.configuration = configuration
    display.observe()
