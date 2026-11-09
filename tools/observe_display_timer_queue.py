"""Read one authenticated server timer receive right without inferior calls."""
import json
from pathlib import Path
from tools import measure_display_threadpolicy as engine


def port_fields(port, space, name):
    """Common field reader used for the real IPC object and synthetic fixture."""
    if int(port['data']['receiver']) != int(space.address):
        raise ValueError('timer receiver space mismatch')
    q = port['ip_messages']['data']['port']
    if int(q['receiver_name']) != name:
        raise ValueError('timer receiver name mismatch')
    return dict(port=int(port.address), name=name, msgcount=int(q['msgcount']),
                qlimit=int(q['qlimit']), seqno=int(q['seqno']),
                bits=int(port['ip_object']['io_bits']))


def sample(config):
    import gdb
    pid = gdb.selected_inferior().pid
    maps = Path('/proc',str(pid),'maps').read_text()
    row = next(l.split(maxsplit=5) for l in maps.splitlines() if 'r-x' in l and l.endswith(config['image']))
    from tools.observer_mapped_image import checked_image_site
    proof = checked_image_site(pid,maps,config['image'],int(row[0].split('-')[0],16),config['sha256'],lambda a,n:bytes(gdb.selected_inferior().read_memory(a,n)))
    if config.get('fixture_space'):
        space = gdb.parse_and_eval(config['fixture_space'])
    else:
        registry = gdb.parse_and_eval("'DarlingServer::processRegistry()::registry'")
        printer = gdb.default_visualizer(registry['_map'])
        if printer is None:
            raise ValueError('libstdc++ registry reader unavailable')
        items = iter(printer.children())
        selected = []
        for index, (_, key) in enumerate(items):
            if index >= 4096:
                raise ValueError('process registry cap exceeded')
            _, value = next(items)
            process = value['_M_ptr'].dereference()
            if int(process['_pid']) == config['client_pid']:
                selected.append(process)
        if len(selected) != 1:
            raise ValueError('client process not unique in registry')
        task = selected[0]['_dtapeTask'].dereference()['xnu_task']
        space = task['itk_space'].dereference()
    name = config['port_name']
    if name >> 8 >= int(space['is_table_size']):
        raise ValueError('timer name outside table')
    entry = space['is_table'][name >> 8]
    port = entry['ie_object'].cast(gdb.lookup_type('struct ipc_port').pointer()).dereference()
    result = port_fields(port,space,name)
    result.update(proof=proof,entry_bits=int(entry['ie_bits']))
    return result


def render(config, source_root=None):
    script = engine.render(config,source_root)
    helper = """
def timer_queue_sample():
    from tools.observe_display_timer_queue import sample
    try: emit('timer_queue', **sample(CONFIG))
    except Exception as error: emit('timer_queue_error', error=repr(error))
"""
    script = script.replace('def memory(a, n):',helper+'\ndef memory(a, n):')
    return script.replace('            if CONFIG.get(\'profile_threads\', True): profile_sample()',
                          "            timer_queue_sample()\n            if CONFIG.get('profile_threads', True): profile_sample()")
