/* Real local Linux scheduler/proc reads through the production observer source;
 * server classes are explicit fixture substitutes, not authentication proof. */
#include <darlingserver/thread.hpp>
#include <darlingserver/process.hpp>
#include <cassert>
#include <cstring>
#include <iostream>
#include <unistd.h>
#include <sched.h>
#include <sys/resource.h>
static int scheduler_override = -1, nice_reads;
static bool change_nice;
extern "C" int __real_sched_getscheduler(pid_t);
extern "C" int __wrap_sched_getscheduler(pid_t tid) {
    return scheduler_override >= 0 ? scheduler_override : __real_sched_getscheduler(tid);
}
extern "C" int __real_getpriority(__priority_which_t, id_t);
extern "C" int __wrap_getpriority(__priority_which_t which, id_t tid) {
    int value = __real_getpriority(which, tid);
    return value + (change_nice && nice_reads++ > 0);
}
static uint64_t generation = 19;
static bool change_generation;
static int generation_reads;
extern "C" void *dtape_thread_context(dtape_thread_t *thread) { return thread->context; }
extern "C" dtape_task_t *dtape_thread_policy_task(dtape_thread_t *thread) { return thread->task; }
extern "C" uint64_t dtape_task_policy_generation(dtape_task_t *) {
    return generation + (change_generation && generation_reads++ > 0);
}
static void rejected(dtape_thread_t *thread, uint64_t expected, int code) {
    dtape_thread_policy_observation_t value, before;
    memset(&value, 0xa5, sizeof(value)); before = value;
    assert(dtape_thread_policy_observe_linux(thread, expected, &value) == code);
    assert(!memcmp(&value, &before, sizeof(value)));
}
int main() {
    int pipefd[2]; assert(pipe(pipefd) == 0);
    dtape_task task = {}, foreign = {};
    dtape_thread native = {nullptr, &task};
    auto process = std::make_shared<DarlingServer::Process>(getpid(), &task, pipefd[0]);
    auto thread = std::make_shared<DarlingServer::Thread>(getpid(), process, &native);
    native.context = thread.get();
    dtape_thread_policy_observation_t observed = {};
    int kr = dtape_thread_policy_observe_linux(&native, generation, &observed);
    assert(kr == 0);
    assert(observed.linux_pid == getpid() && observed.linux_tid == getpid());
    assert(observed.scheduler == 0 && observed.scheduler_priority == 0);
    assert(observed.process_starttime > 0 && observed.thread_starttime == observed.process_starttime);
    std::cout << "actual_pid=" << getpid() << " starttime=" << observed.process_starttime
        << " scheduler=" << observed.scheduler << " priority=" << observed.scheduler_priority
        << " nice=" << observed.nice_value << '\n';
    scheduler_override = SCHED_RR; rejected(&native, generation, 46); scheduler_override = -1;
    change_nice = true; nice_reads = 0; rejected(&native, generation, 5); change_nice = false;
    process->set_nsid(1); rejected(&native, generation, 46); process->set_nsid(2);
    rejected(&native, 0, 4); rejected(&native, generation + 1, 46);
    thread->set_dead(true); rejected(&native, generation, 46); thread->set_dead(false);
    thread->set_tid(getpid() + 1); rejected(&native, generation, 46); thread->set_tid(getpid());
    native.task = &foreign; rejected(&native, generation, 46); native.task = &task;
    change_generation = true; generation_reads = 0; rejected(&native, generation, 5);
    change_generation = false;
    assert(write(pipefd[1], "x", 1) == 1); rejected(&native, generation, 46);
    char byte; assert(read(pipefd[0], &byte, 1) == 1);
    close(pipefd[1]); rejected(&native, generation, 46);
    std::cout << "PASS real Linux readback, stale generation, main-only binding, death/lifetime and output-preservation controls\n";
}
