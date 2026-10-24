"""Render a read-only hardware observer for SpringBoard's system-app lookup.

The original API calls execute normally. Entry/return pairs replace one another
within four hardware slots; raw objects are never treated as decoded records.
"""
import inspect
import json
from pathlib import Path

from tools.observer_mapped_image import checked_image_site

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = Path('/mnt/DATA/xsim-linux-cache/runtime26-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')
SB = '/RuntimeRoot/System/Library/PrivateFrameworks/SpringBoard.framework/SpringBoard'
FBS = '/RuntimeRoot/System/Library/PrivateFrameworks/FrontBoardServices.framework/FrontBoardServices'


def default_config():
    images = {SB: dict(sha256='388caface0971705884317126bcfe088da9be8bad013482c18a507afc9dfd32a'),
              FBS: dict(sha256='a9dbdd983af5cb224b330aa6596f1ad4bf4fc8cc1dcd5446252c59727677fc79')}
    for suffix, image in images.items():
        image.update(path=str(RUNTIME / suffix.removeprefix('/RuntimeRoot/')), text_vm=0, fat_offset=16384)
    return dict(images=images, original_image=SB, max_events=32, pairs={
        'enumerator': [[FBS, 0xa137d], [FBS, 0xa1380]],
        'identifier_proxy': [[FBS, 0x9fa0f], [FBS, 0x9fa12]],
        'system_record': [[SB, 0x2ea3ca], [SB, 0x2ea3d0]]},
        terminal=[SB, 0x2ed624])


ENGINE = r'''
CONFIG = json.loads(DEFAULT_CONFIG)
override = os.environ.get('XSIM_SYSTEM_RECORD_FIXTURE')
if override:
    CONFIG = json.loads(override)
    assert CONFIG.get('qualification_only') is True
    assert pathlib.Path(CONFIG['images'][CONFIG['original_image']]['path']).read_bytes()[:4] == b'\x7fELF'
original = CONFIG['images'][CONFIG['original_image']]
SITES, GLOBALS_TABLE = {}, {}
TARGET = dict(original_path=original['path'], original_sha256=original['sha256'],
    map_suffix=CONFIG['original_image'], text_vm=original['text_vm'], text_file_offset=0,
    fat_offset=original['fat_offset'], preserve_sigtrap=True, selected_thread_only=True,
    hardware_breakpoints=True, checked_mapped_images={k:dict(sha256=v['sha256'],aliases=[v['path']]) for k,v in CONFIG['images'].items()})
active_pairs = {}
pending_rotation = None
processing_ns = 0
def address(spec):
    suffix, vm = spec
    image = CONFIG['images'][suffix]
    return image_slide(suffix, image['text_vm'], image['fat_offset']) + vm
def verify_site(spec):
    suffix, vm = spec
    image = CONFIG['images'][suffix]
    return checked_image_site(gdb.selected_inferior().pid, maps(), suffix,
        address(spec), image['sha256'], memory, [image['path']])
class SystemSite(gdb.Breakpoint):
    def __init__(self, name, spec, phase):
        self.name, self.phase, self.validation = name, phase, verify_site(spec)
        super().__init__('*%#x'%address(spec), type=gdb.BP_HARDWARE_BREAKPOINT, internal=True)
    def stop(self):
        global pending_rotation, processing_ns
        started = time.monotonic_ns()
        try:
            regs = {k:int(gdb.parse_and_eval('$'+k)) & ((1<<64)-1) for k in ('rax','rbx','rdi','rsi','rdx','rbp','rsp')}
            thread = list(gdb.selected_thread().ptid)
            row = dict(site=self.name,phase=self.phase,thread=thread,registers=regs,
                frame_chain=frames(),unix_time=time.time(),validation=self.validation)
            if self.phase == 'entry':
                row['selector'] = string(regs['rsi'])
                row['argument_raw'] = raw_object(regs['rdx'],32) if self.name!='enumerator' else None
                active_pairs[self.name] = dict(thread=thread,rbp=regs['rbp'],rsp=regs['rsp'],entry=row)
            elif self.phase == 'return':
                owner = active_pairs.get(self.name)
                if not owner or owner['thread']!=thread or owner['rbp']!=regs['rbp'] or owner['rsp']!=regs['rsp']:
                    return False
                row['entry'] = owner['entry']
                row['returned_object'] = raw_object(regs['rax'],32)
                active_pairs.pop(self.name)
            else:
                row['selector'] = string(regs['rsi'])
                row['cached_argument'] = regs['rdx']
                state['completed_site'] = self.name
            state['sites'].append(row)
            emit('LOGGER_SITE',row)
            if len(state['sites'])>=CONFIG.get('max_events',32):
                state['completed_site']='event-cap'
            pending_rotation = (self,self.name,'return' if self.phase=='entry' else 'entry') if self.phase!='terminal' else None
            return True
        except Exception as error:
            state['observer_failure']=repr(error)
            state['completed_site']='observer-error'
            return True
        finally:
            processing_ns += time.monotonic_ns()-started
def armed():
    for name,pair in CONFIG['pairs'].items():
        for spec in pair:verify_site(spec)
        SystemSite(name,pair[0],'entry')
    SystemSite('remove_cached_record',CONFIG['terminal'],'terminal')
    return len(CONFIG['pairs'])+1
'''


def render_gdb(config=None):
    config = config or default_config()
    if len(config['pairs']) != 3:
        raise ValueError('three rotating pairs plus one terminal site required')
    text = (ROOT/'tools/bootstrap_logger_observer.gdb.in').read_text()
    text = text.replace("sys.path.insert(0, '/workspace')", "from pathlib import Path\n" + inspect.getsource(checked_image_site))
    start = text.index("SITES = json.loads(r'''SITES_JSON''')")
    end = text.index("state = ", start)
    # Functions resolve names at execution, after the common template is loaded.
    text = text[:start] + ENGINE.replace('DEFAULT_CONFIG',repr(json.dumps(config))) + '\n' + text[end:]
    start = text.index('class Site(gdb.Breakpoint):')
    end = text.index('def compute_slide():',start)
    text = text[:start]+text[end:]
    start = text.index('def armed():', text.index('def compute_slide():'))
    end = text.index('def stopped(event):',start)
    text = text[:start]+text[end:]
    marker = "        if state.get('completed_site'):"
    rotation = """        if pending_rotation:
            previous,name,phase = pending_rotation
            pending_rotation = None
            previous.delete()
            SystemSite(name,CONFIG['pairs'][name][phase=='return'],phase)
"""
    text = text.replace(marker,rotation+marker)
    text = text.replace("state.update(outcome='sites-observed', reason='requested-site-captured')",
                        "state.update(outcome='observer-error' if state.get('observer_failure') else 'sites-observed', reason=state.get('observer_failure','requested-site-captured'))")
    text = text.replace("    state['elapsed_seconds']", "    state['callback_processing_ns'] = processing_ns\n    state['pending_pairs'] = active_pairs\n    state['elapsed_seconds']")
    return text
