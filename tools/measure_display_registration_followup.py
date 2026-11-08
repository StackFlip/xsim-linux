"""Follow the decompiled self-record lookup and application-load return into CA."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import measure_display_render_present as display
base_configuration = display.configuration
SB = dict(image='/System/Library/PrivateFrameworks/SpringBoard.framework/SpringBoard',
          sha256='388caface0971705884317126bcfe088da9be8bad013482c18a507afc9dfd32a',
          text_vm=0, fat_offset=16384)

def configuration(process, role):
    cfg = base_configuration(process, role)
    if role == 'springboard':
        cfg['images']['sb'] = SB
        cfg['initial'] = ['migration_reply', 'system_info', 'applications_entry', 'applications_loaded']
        cfg['stages'].update(
            system_info=dict(image='sb', vm=0x2ea3d0,
                capture=dict(system_info='rax', controller='rbx', library='r12')),
            applications_entry=dict(image='sb', vm=0x2ed59f,
                capture=dict(controller='rdi', applications='rdx', system_info='word(rdi+0x40)')),
            applications_loaded=dict(image='sb', vm=0x2ea50e,
                capture=dict(controller='rbx', system_info='word(rbx+0x40)'),
                remove=['system_info', 'applications_entry'],
                static_add=['client_send', 'display_mask', 'display_id']))
    return cfg

if __name__ == '__main__':
    display.configuration = configuration
    display.observe()
