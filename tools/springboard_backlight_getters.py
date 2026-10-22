"""Render a read-only hardware observer for SpringBoard's backlight getters.

These are caller sites in original BacklightServicesHost, before objc_msgSend
and immediately on return, before retainAutoreleasedReturnValue. No inferior
expression calls a function. Four hardware breakpoints leave image bytes intact.
"""
import argparse
from pathlib import Path

from tools.observe_logger_reader import render_script

IMAGE = '/RuntimeRoot/System/Library/PrivateFrameworks/BacklightServicesHost.framework/BacklightServicesHost'
SHA256 = '0241496d45acd56c12bcca66c983d0df4507c3a3f6bf9590ebd010d92611744f'
RUNTIME = Path('/mnt/DATA/xsim-linux-cache/runtime26-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')
SITES = {'mainDisplay_call': 0x6823, 'mainDisplay_return': 0x6826,
         'stateControl_call': 0x683b, 'stateControl_return': 0x683e}


def render(path, image=IMAGE, sha256=SHA256, original=None, sites=None,
           text_vm=0, fat_offset=16384):
    original = Path(original) if original else RUNTIME / IMAGE.removeprefix('/RuntimeRoot/')
    sites = sites or SITES
    actions = {name: [['image', image, vm, text_vm, fat_offset],
                      ['frame-chain', 'selector-rsi', 'raw-object-rdi'] if name.endswith('_call')
                      else ['frame-chain', 'raw-object-rax']]
               for name, vm in sites.items()}
    target = dict(original_path=str(original), original_sha256=sha256,
                  map_suffix=image, text_vm=text_vm, text_file_offset=0,
                  fat_offset=fat_offset, preserve_sigtrap=True,
                  selected_thread_only=True, hardware_breakpoints=True,
                  detach_after_site='stateControl_return',
                  checked_mapped_images={image: dict(sha256=sha256, aliases=[str(original)])})
    render_script(path, actions, {}, target)
    return target


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    render(parser.parse_args().output)
