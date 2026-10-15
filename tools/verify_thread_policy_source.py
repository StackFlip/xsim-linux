#!/usr/bin/env python3
"""Compile dormant thread-policy source in isolated dependency fixtures.

This does not build or activate darlingserver. The observer performs read-only
queries of this test process; server identity classes and policy leases are
explicit substitutes. Full ABI/build/transaction acceptance remains separate.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / '.cache/large/native-task-special-v27-sources/darlingserver'
EXPECTED = {
    'duct-tape/src/thread.c': '9a1f96cedf7de5ce51c1c270662aabc66216e2673815b5aac13894845a38593d',
    'duct-tape/internal-include/darlingserver/duct-tape/thread.h': '97083c4ef6342bb545d74999851e2486dd82e3d20719135057747a0448ffd3eb',
    'internal-include/darlingserver/thread.hpp': 'e124327951a023caa0946c07fc70842ee0a741141f058fb40b47986dc1a90afe',
    'internal-include/darlingserver/process.hpp': '903e56a6e4d5ad8cb7261048d260d4e8780c8f94c5dd0b006044c7334ea91811',
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def function(source, name):
    start = source.index(name + '(')
    start = source.rfind('\n', 0, start) + 1
    opening = source.index('{', start)
    depth = 1
    end = opening + 1
    while depth:
        depth += (source[end] == '{') - (source[end] == '}')
        end += 1
    return source[start:end] + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to((ROOT / '.cache/large').resolve()):
        raise ValueError('Output must stay under .cache/large')
    output.mkdir(parents=True, exist_ok=False)
    source = output / 'source'
    names = ['duct-tape/src/thread.c', 'duct-tape/internal-include/darlingserver/duct-tape/thread.h',
             'internal-include/darlingserver/thread.hpp', 'internal-include/darlingserver/process.hpp']
    inputs = {name: digest(BASE / name) for name in names}
    if inputs != EXPECTED:
        raise ValueError("Unpinned server source")
    for name in names:
        target = source / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(BASE / name, target)
    commands = []

    def run(command):
        started = time.monotonic()
        result = subprocess.run(command, capture_output=True, text=True)
        commands.append(dict(command=command, exit_code=result.returncode, stdout=result.stdout,
                             stderr=result.stderr, elapsed_seconds=time.monotonic() - started))
        (output / 'commands.json').write_text(json.dumps(commands, indent=2) + '\n')
        if result.returncode:
            raise RuntimeError(result.stderr or result.stdout)

    patches = [ROOT / 'native/patches/darlingserver-thread-policy-v28.patch',
               ROOT / 'native/patches/darlingserver-thread-policy-observer-abi-v28.patch']
    for patch in patches:
        run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(source), '-i', str(patch)])
    headers = output / 'fixture-include'
    (headers / 'darlingserver/duct-tape').mkdir(parents=True)
    shutil.copyfile(ROOT / 'native/xsim-task-policy.h', headers / 'xsim-task-policy.h')
    shutil.copyfile(source / 'duct-tape/include/darlingserver/duct-tape/thread-policy.h',
                    headers / 'darlingserver/duct-tape/thread-policy.h')
    declarations = '''
int dtape_task_policy_thread_snapshot(dtape_task_t*, struct dtape_task_policy_thread_snapshot*);
int dtape_task_policy_thread_lease_begin(dtape_task_t*, uint64_t, uint64_t*);
int dtape_task_policy_thread_lease_end(dtape_task_t*, uint64_t);
'''
    original_types = (BASE / 'duct-tape/xnu/osfmk/mach/thread_policy.h').read_text()
    structs = ''
    for name in ('thread_requested_policy', 'thread_effective_policy'):
        start = original_types.index('struct ' + name + ' {')
        structs += original_types[start:original_types.index('};', start) + 2] + '\n'
    (headers / 'policy-fixture.h').write_text('''
#ifndef POLICY_FIXTURE_H
#define POLICY_FIXTURE_H
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <pthread.h>
#include <xsim-task-policy.h>
#include <darlingserver/duct-tape/thread-policy.h>
typedef int kern_return_t, thread_qos_t, boolean_t, thread_policy_flavor_t;
typedef int* thread_policy_t;
typedef unsigned mach_msg_type_number_t;
#define os_atomic_store(p,v,order) __atomic_store_n(p,v,__ATOMIC_RELEASE)
#define os_atomic_load(p,order) __atomic_load_n(p,__ATOMIC_ACQUIRE)
#define KERN_RESOURCE_SHORTAGE 3
#define KERN_TERMINATED 37
#define KERN_SUCCESS 0
#define KERN_INVALID_ARGUMENT 4
#define KERN_FAILURE 5
#define KERN_NOT_SUPPORTED 46
#define THREAD_QOS_UNSPECIFIED 0
#define THREAD_QOS_LEGACY 4
#define THREAD_QOS_USER_INITIATED 5
#define THREAD_QOS_LAST 7
#define THREAD_QOS_MIN_TIER_IMPORTANCE -15
#define THREAD_QOS_POLICY 9
#define THREAD_QOS_POLICY_COUNT 2
#define TASK_APPTYPE_DAEMON_INTERACTIVE 1
struct thread_qos_policy {int qos_tier, tier_importance;};
typedef struct thread_qos_policy thread_qos_policy_data_t, *thread_qos_policy_t;
''' + structs + '''
struct dtape_task {int unused;};
struct thread {struct thread_requested_policy requested_policy; struct thread_effective_policy effective_policy;
    dtape_task_t *task; bool active;};
typedef struct thread *thread_t;
struct dtape_thread {struct thread xnu_thread; uint64_t policy_epoch; uint32_t policy_cached_requested_qos; bool policy_legacy_valid;
    dtape_thread_policy_observation_t policy_observation;};
static pthread_mutex_t fixture_mutex = PTHREAD_MUTEX_INITIALIZER;
static inline void thread_mtx_lock(thread_t t) {(void)t; pthread_mutex_lock(&fixture_mutex);}
static inline void thread_mtx_unlock(thread_t t) {(void)t; pthread_mutex_unlock(&fixture_mutex);}
static inline dtape_task_t *dtape_task_for_thread(dtape_thread_t *t) {return t->xnu_thread.task;}
static inline dtape_thread_t *dtape_thread_for_xnu_thread(thread_t t) {return (dtape_thread_t*)t;}
''' + declarations + '''
thread_qos_t thread_get_requested_qos(thread_t, int*);
int thread_policy_get(thread_t, int, int*, unsigned*, int*);
int thread_policy_set(thread_t, int, int*, unsigned);
#endif
''')
    text = (source / 'duct-tape/src/thread.c').read_text()
    block = text[text.index('/* BEGIN XSIM BOUNDED THREAD POLICY */'):text.index('/* END XSIM BOUNDED THREAD POLICY */')]
    core = '#include "policy-fixture.h"\n' + block
    for name in ('thread_get_requested_qos', 'thread_policy_get', 'thread_policy_set'):
        core += function(text, name)
    (output / 'policy-core.c').write_text(core)
    (headers / 'darlingserver/fixture.hpp').write_text('''
#pragma once
#include <cstdint>
#include <memory>
#include <mutex>
#include <shared_mutex>
#include <unistd.h>
#include <xsim-task-policy.h>
#include <darlingserver/duct-tape/thread-policy.h>
struct dtape_task {};
struct dtape_thread {void *context; dtape_task_t *task;};
extern "C" void *dtape_thread_context(dtape_thread_t*);
extern "C" uint64_t dtape_task_policy_generation(dtape_task_t*);
namespace DarlingServer {
constexpr uint64_t EternalIDInvalid = UINT64_MAX;
class FD {int descriptor; public: FD(int fd):descriptor(fd) {} ~FD(){close(descriptor);} int fd()const{return descriptor;}};
class Process: public std::enable_shared_from_this<Process> {
    friend int ::dtape_thread_policy_observe_linux(dtape_thread_t*, uint64_t, dtape_thread_policy_observation_t*);
    int _pid; int _nspid=2; uint64_t _eid=31; std::shared_ptr<FD> _pidfd; mutable std::shared_mutex _rwlock;
    dtape_task_t *_dtapeTask; bool _dead=false;
public: Process(int pid, dtape_task_t* task, int fd):_pid(pid),_pidfd(std::make_shared<FD>(fd)),_dtapeTask(task){}
    int id()const{return _pid;} int nsid()const{return _nspid;} void set_nsid(int v){_nspid=v;} uint64_t eternalID()const{return _eid;}
};
class Thread: public std::enable_shared_from_this<Thread> {
    friend int ::dtape_thread_policy_observe_linux(dtape_thread_t*, uint64_t, dtape_thread_policy_observation_t*);
    int _tid; uint64_t _eid=32; std::shared_ptr<Process> _process; mutable std::shared_mutex _rwlock;
    dtape_thread_t *_dtapeThread; bool _dead=false;
public: Thread(int tid,std::shared_ptr<Process> p,dtape_thread_t*t):_tid(tid),_process(p),_dtapeThread(t){}
    int id()const{return _tid;} uint64_t eternalID()const{return _eid;}
    std::shared_ptr<Process> process()const{return _process;}
    void set_dead(bool v){_dead=v;} void set_tid(int v){_tid=v;}
};
}
''')
    for name in ('thread.hpp', 'process.hpp'):
        (headers / 'darlingserver' / name).write_text('#include "fixture.hpp"\n')
    common = ['-g', '-O1', '-fsanitize=undefined', '-fno-sanitize-recover=all', '-pthread', '-I', str(headers)]
    run(['cc', '-std=gnu11', *common, str(output / 'policy-core.c'), str(ROOT / 'native/thread_policy_probe.c'), '-o', str(output / 'policy-probe')])
    run([str(output / 'policy-probe')])
    run(['c++', '-std=c++17', *common, str(source / 'src/thread-policy-linux.cpp'), str(ROOT / 'native/thread_policy_observer_probe.cpp'), '-Wl,--wrap=sched_getscheduler', '-Wl,--wrap=getpriority', '-o', str(output / 'observer-probe')])
    run([str(output / 'observer-probe')])
    verification = dict(passed=True, source_only=True, integrated_server_verified=False,
                        runtime_apple_files_modified=False, source_inputs_sha256=inputs,
                        patches={p.name:digest(p) for p in patches},
                        task_header_sha256=digest(ROOT / 'native/xsim-task-policy.h'),
                        test_sha256={p.name:digest(p) for p in [ROOT/'native/thread_policy_probe.c', ROOT/'native/thread_policy_observer_probe.cpp',Path(__file__)]},
                        commands_sha256=digest(output/'commands.json'))
    (output/'verification.json').write_text(json.dumps(verification,indent=2)+'\n')
    print(json.dumps(verification,indent=2))

if __name__ == '__main__':
    main()
