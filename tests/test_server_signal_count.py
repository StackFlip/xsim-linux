"""Qualify the registration/count/callback observer before original use.

The executable form adds the already pinned shutdown sites to the retained
signal-note observer. It only reads inferior memory and hardware debug state.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if (ROOT/'tools').is_dir():
    sys.path.insert(0, str(ROOT/'tools'))
import bootstrap_parent_signal_note as note
import bootstrap_parent_shutdown as shutdown
from observe_parent_unload import save, sha256


def phases():
    result = note.phases(reply=True)
    result[-1]['sites'][-1]['advance'] = True
    result.extend(shutdown.phases()[5:9])
    return result


def validate(config):
    if config.get('qualification_only'):
        note.validate(config)
        return
    if config['phases'] != phases() or not config.get('channel_reply'):
        raise ValueError('pinned signal-count composition phases required')
    note.validate(dict(config, phases=note.phases(reply=True)))
    for phase in config['phases'][6:]:
        for site in phase['sites']:
            if site['image'] != 'parent' or int(site['vm_address'],0) not in shutdown.EXTRA_SITES | shutdown.PARENT_SITES:
                raise ValueError('shutdown site pin mismatch')


class Observer(note.Observer):
    def emit(self, kind, **fields):
        if kind in ('hardware', 'signal-note') and fields.get('registers'):
            fields['shutdown_snapshot'] = shutdown.snapshot(self.memory, fields['name'], fields['registers'])
        if kind == 'signal' and fields.get('signal') in (4, 7, 11):
            fields['fault_reads'] = {}
            regs = fields['registers']
            for name, address, size in [('message', regs['rbx'], 512), ('stack', regs['rsp'], 256), ('frame', regs['rbp'], 64)]:
                row = fields['fault_reads'][name] = dict(address=address, size=size)
                try:
                    row['raw_hex'] = self.memory(address, size).hex()
                except Exception as error:
                    row['error'] = repr(error)
        super().emit(kind, **fields)


class ServerSignalCountTests(unittest.TestCase):
    def qualify(self, mode):
        spec = importlib.util.spec_from_file_location('count_startup_fixture', ROOT/'tests/test_parent_startup_observer.py')
        fixture = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fixture)
        with patch.object(fixture, 'SOURCE', Path(__file__).resolve()):
            fixture.ParentStartupObserverTests().qualify(mode, 'service_proc_terminate')

    def test_exact_composed_observer_signals_trap_then_fault(self):
        self.qualify('fault')

    def test_exact_composed_observer_bounded_detach(self):
        self.qualify('bound')

    def test_actual_async_readiness_uses_queue_mutex_under_concurrency(self):
        import subprocess
        import tempfile
        import textwrap
        patch_text = (ROOT/'native/patches/darlingserver-signal-count-composition.patch').read_text()
        target = '\n'.join(line[1:] for line in patch_text.splitlines()
                           if line.startswith((' ', '+')) and not line.startswith('+++'))
        start = target.index('void DarlingServer::Kqchan::Process::_checkForEventsAsync()')
        end = target.index('\n};', start)+3
        actual = target[start:end].replace('DarlingServer::Kqchan::Process', 'Probe')
        program = r"""
#include <atomic>
#include <cassert>
#include <deque>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
struct Mutex {
 std::mutex mutex; std::atomic<size_t> owner{0};
 static size_t current(){return std::hash<std::thread::id>{}(std::this_thread::get_id())+1;}
 void lock(){mutex.lock();owner.store(current());}
 void unlock(){owner.store(0);mutex.unlock();}
};
struct Thread {template<class F> static void kernelAsync(F fn){fn();}};
struct Probe : std::enable_shared_from_this<Probe> {
 Mutex _mutex; std::atomic<int> violations{0},reads{0},notifications{0};
 struct Events {
  Probe *probe; std::deque<int> queue;
  bool empty(){probe->reads++;if(probe->_mutex.owner.load()!=Mutex::current())probe->violations++;return queue.empty();}
 } _events{this};
 void _sendNotification(){if(_mutex.owner.load()!=Mutex::current())violations++;notifications++;}
 void _checkForEventsAsync();
};
""" + actual + r"""
int main(){
 auto probe=std::make_shared<Probe>();
 std::thread writer([&]{for(int i=0;i<20000;i++){std::unique_lock lock(probe->_mutex);probe->_events.queue.push_back(i);if(i%2)probe->_events.queue.clear();}});
 std::thread reader([&]{for(int i=0;i<20000;i++)probe->_checkForEventsAsync();});
 writer.join();reader.join();if(probe->violations)return 33;assert(probe->reads==20000);
 {std::unique_lock lock(probe->_mutex);probe->_events.queue.push_back(1);}
 auto before=probe->notifications.load();probe->_checkForEventsAsync();assert(probe->notifications==before+1);
 {std::unique_lock lock(probe->_mutex);probe->_events.queue.clear();}
 before=probe->notifications.load();probe->_checkForEventsAsync();assert(probe->notifications==before);
}
"""
        root = Path(os.environ.get('XSIM_PARENT_STARTUP_TEST_ROOT', tempfile.gettempdir()))
        root.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='count-concurrency-',dir=root) as temporary:
            source=Path(temporary)/'probe.cpp';binary=Path(temporary)/'probe'
            source.write_text(textwrap.dedent(program))
            compiled=subprocess.run(['c++','-std=c++17','-O1','-pthread',str(source),'-o',str(binary)],capture_output=True,text=True,timeout=30)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            ran=subprocess.run([str(binary)],capture_output=True,text=True,timeout=15)
            self.assertEqual(ran.returncode,0,ran.stderr)
            source.write_text(program.replace('std::unique_lock lock(self->_mutex);', '/* mutation control: readiness lock removed */'))
            compiled=subprocess.run(['c++','-std=c++17','-O1','-pthread',str(source),'-o',str(binary)],capture_output=True,text=True,timeout=30)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            ran=subprocess.run([str(binary)],capture_output=True,text=True,timeout=15)
            self.assertEqual(ran.returncode,33,'unlocked readiness must fail the concurrent ownership check')

    def test_signal_count_reply_and_copyout_are_actual_values(self):
        import struct
        reply = struct.pack('<iiI4xq', 5, 0, 0x08000000, 2)
        event = struct.pack('<QhHIqQ2Q', 15, -6, 0x21, 0, 2, 0x5000, 0, 0)
        capture = note.NoteCapture(lambda address,size: {0x1000-0x38:reply,0x2000:event}[address][:size])
        capture.topology = dict(unote=0x5000)
        row = capture.capture('copyout-reply',dict(rax=24,r14=14,rbp=0x1000,rbx=0x2000),1)
        self.assertEqual(row['reply'], dict(command=5,code=0,fflags=0x08000000,data=2))
        row = capture.capture('copyout-result',dict(rax=0,rbx=0x2000),1)
        self.assertTrue(row['selected'])
        self.assertEqual(row['event64']['data'],2)
        self.assertEqual(row['event64']['filter'],-6)

    def test_production_pins_reject_phase_or_provider_change(self):
        config = dict(pid=1,start_ticks='1',association_evidence='fixture',exec_argv=['fixture'],
                      wrapper_ready='fixture',wrapper_images={},phases=phases(),channel_reply=True,
                      send=dict(operation='service_proc_terminate',target_register='rdi',target_offset=0x3a0,signal_output_register='rcx',return_register='rax'),
                      images={name:dict(sha256=value)for name,value in [('parent',note.PARENT_SHA),('dispatch',note.DISPATCH_SHA),('provider',note.PROVIDER_SHA),('kernel',note.KERNEL_SHA)]})
        validate(config)
        config['phases'][-1]['sites'][0]['vm_address']='1'
        with self.assertRaisesRegex(ValueError,'pinned signal-count'):
            validate(config)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--seconds',type=float,default=180)
    args = parser.parse_args()
    if not 0 < args.seconds <= 600:
        parser.error('positive bound <=600 required')
    config=json.loads(Path(args.config).read_text());validate(config)
    output=Path(args.output);output.mkdir(parents=True,exist_ok=False)
    save(output/'config.json',config);started=time.monotonic()
    observer=Observer(config,output,args.seconds);code=observer.run()
    save(output/'driver.json',dict(command=sys.argv,exit_code=code,elapsed_seconds=time.monotonic()-started,
         source_sha256=sha256(__file__),runtime_image_sha256=config.get('runtime_image_sha256'),
         provider_snapshot_sha256=config.get('provider_snapshot_sha256')))
    return code


if __name__=='__main__':
    sys.exit(main())
