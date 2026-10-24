"""Four read-only hardware sites for original QuartzCore's display-list RPC.

One local-render-server control can observe both threads. In bootstrap render
client and server roles separately after authenticating the actual receiving
task. A task-local port number alone never selects that task.
"""
from tools.cadisplay_service_observer import IMAGE, SHA256, RUNTIME
from tools.observe_logger_reader import render_script

SITES = {'state_request': 0x30c392, 'state_handler': 0x30efcc,
         'state_handler_reply': 0x30f023, 'state_reply': 0x30c397}


def render(path, original=None, image=IMAGE, sha256=SHA256, sites=None,
           text_vm=0, fat_offset=16384):
    original = original or RUNTIME / image.removeprefix('/RuntimeRoot/')
    target = dict(original_path=str(original), original_sha256=sha256,
        map_suffix=image, text_vm=text_vm, text_file_offset=0, fat_offset=fat_offset,
        preserve_sigtrap=True, selected_thread_only=True, hardware_breakpoints=True,
        checked_mapped_images={image: dict(sha256=sha256, aliases=[str(original)])},
        cadisplay_service=dict(operation='get-displays'))
    actions = {name: [['image', image, vm, text_vm, fat_offset], ['frame-chain']]
               for name, vm in (sites or SITES).items()}
    render_script(path, actions, {}, target)
    return target
