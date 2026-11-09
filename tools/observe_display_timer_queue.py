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
        registry = gdb.parse_and_eval("&'DarlingServer::processRegistry()::registry'").cast(gdb.lookup_type("DarlingServer::Registry<DarlingServer::Process>").pointer()).dereference()
        printer = gdb.default_visualizer(registry['_map'])
        if printer is None:
            import sys
            sys.path.insert(0, '/usr/share/gcc/python')
            from libstdcxx.v6.printers import register_libstdcxx_printers
            register_libstdcxx_printers(None)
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


def server_configuration(server, client_pid, port_name):
    return dict(pid=server['pid'], start_ticks=str(server['starttime']),
        image='/usr/bin/darlingserver',
        sha256='f8069339bd596a38b39c2d7dfa428d54281693731b67e7db50cf103c34da1350',
        text_vm=0, fat_offset=0, initial=[], stages={}, profile_threads=False,
        sample_interval=15, profile_seconds=600, client_pid=client_pid,
        port_name=port_name)


def main():
    import argparse
    from tools.observe_bootstrap_container_result import controlled_debugger
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--client-pid',type=int,required=True)
    parser.add_argument('--port',type=int,required=True)
    parser.add_argument('--output-name',default='timer-queue')
    args=parser.parse_args()
    out=args.root/args.output_name
    out.mkdir(exist_ok=False)
    server=json.loads((args.root/'candidate-installed.stdout').read_text())['server'][0]
    cfg=server_configuration(server,args.client_pid,args.port)
    cfg['stop_path']=str(args.root/'finish')
    (out/'config.json').write_text(json.dumps(cfg,indent=2)+'\n')
    script=out/'observer.gdb';script.write_text(render(cfg))
    result=controlled_debugger(['gdb','-q','-nx','-batch','-p',str(server['pid']),'-x',str(script)],args.root/'finish',660,out/'stdout',out/'stderr')
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    return result['exit_code']


if __name__=='__main__':
    raise SystemExit(main())
