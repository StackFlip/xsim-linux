// Host primitives only: timer operations below are extracted from production.
#include <algorithm>
#include <atomic>
#include <cassert>
#include <cerrno>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <poll.h>
#include <stdexcept>
#include <string>
#include <sys/timerfd.h>
#include <system_error>
#include <thread>
#include <unistd.h>
#include <vector>

#define __DARLING__ 1
#define TRUE true
#define FALSE false
#define TIMER_CALL_RATELIMITED 1
#define TIMER_CALL_URGENCY_MASK 6
#define TIMER_CALL_LEEWAY 8
#define LCK_GRP_NULL nullptr
#define DBG(...)
#define TIMER_KDEBUG_TRACE(...)
#define TCOAL_DEBUG(...)
#define __improbable(x) (x)
#define __probable(x) (x)
using boolean_t = bool;
using spl_t = int;
using timer_call_param_t = void*;
using timer_call_func_t = void (*)(void*, void*);
struct timer_call;
using timer_call_t = timer_call*;
struct queue_head { std::vector<timer_call_t> entries; };
using queue_t = queue_head*;
struct timer_call {
    std::mutex tc_lock;
    queue_t tc_queue = nullptr;
    struct { uint64_t deadline = 0; timer_call_t owner = nullptr; } tc_pqlink;
    struct { timer_call_t owner = nullptr; } tc_qlink;
    uint64_t tc_soft_deadline = 0, tc_ttd = 0;
    uint32_t tc_flags = 0;
    bool tc_async_dequeue = false;
    timer_call_func_t tc_func = nullptr;
    void *tc_param0 = nullptr, *tc_param1 = nullptr;
};
struct mpqueue_head {
    queue_head head;
    std::mutex lock_data;
    queue_head mpq_pqhead;
    uint64_t earliest_soft_deadline = UINT64_MAX;
    unsigned count = 0;
};
using mpqueue_head_t = mpqueue_head;
static mpqueue_head_t timer_queue, longterm;
static mpqueue_head_t* timer_longterm_queue = &longterm;
static uint32_t timer_queue_expire_lock_skips;
static thread_local bool pause_on_unlock, pause_before_queue;
static std::mutex gate_lock;
static std::condition_variable gate_cv;
static bool paused, released;
static void pause_here() {
    std::unique_lock lock(gate_lock);
    paused = true;
    gate_cv.notify_all();
    if (!gate_cv.wait_for(lock, std::chrono::seconds(2), [] { return released; }))
        throw std::runtime_error("barrier release timed out");
}
static void await_pause() {
    std::unique_lock lock(gate_lock);
    if (!gate_cv.wait_for(lock, std::chrono::seconds(2), [] { return paused; }))
        throw std::runtime_error("barrier arrival timed out");
}
static void release_pause() {
    std::lock_guard lock(gate_lock);
    released = true;
    gate_cv.notify_all();
}
static void lck_mtx_lock_spin_always(std::mutex* lock) {
    if (pause_before_queue) { pause_before_queue = false; pause_here(); }
    lock->lock();
}
static void lck_mtx_unlock_always(std::mutex* lock) {
    lock->unlock();
    if (pause_on_unlock) { pause_on_unlock = false; pause_here(); }
}
static void simple_lock(std::mutex* lock, void*) { lock->lock(); }
static bool simple_lock_try(std::mutex* lock, void*) { return lock->try_lock(); }
static void simple_unlock(std::mutex* lock) { lock->unlock(); }
static uint64_t mach_absolute_time() {
    timespec ts;
    assert(clock_gettime(CLOCK_MONOTONIC, &ts) == 0);
    return uint64_t(ts.tv_sec) * 1000000000 + ts.tv_nsec;
}
static spl_t splclock() { return 0; }
static void splx(spl_t) {}
static void* current_thread() { return nullptr; }
static uint64_t timer_call_slop(uint64_t, uint64_t, uint32_t, void*, bool* limited) {
    *limited = false;
    return 0;
}
static uint64_t timer_call_past_deadline_timer_handle(uint64_t, uint64_t now) { return now + 1; }
static bool timer_resort_threshold(uint64_t) { return false; }
static void timer_longterm_dequeued_locked(timer_call_t) { assert(false); }
static mpqueue_head_t* timer_longterm_enqueue_unlocked(timer_call_t, uint64_t, uint64_t,
    mpqueue_head_t**, uint64_t, uint64_t, void*, uint32_t) { return nullptr; }
static void erase(queue_head* q, timer_call_t entry) {
    auto it = std::find(q->entries.begin(), q->entries.end(), entry);
    assert(it != q->entries.end());
    q->entries.erase(it);
}
template<class Link> static void priority_queue_remove(queue_head* q, Link* e) { erase(q, e->owner); }
template<class Link> static void priority_queue_insert(queue_head* q, Link* e) { q->entries.push_back(e->owner); }
template<class Link> static void priority_queue_entry_increased(queue_head*, Link*) {}
template<class Link> static void priority_queue_entry_decreased(queue_head*, Link*) {}
static timer_call_t minimum(queue_head* q) {
    if (q->entries.empty()) return nullptr;
    return *std::min_element(q->entries.begin(), q->entries.end(), [](auto a, auto b) {
        return a->tc_pqlink.deadline < b->tc_pqlink.deadline;
    });
}
#define priority_queue_min(q, type, member) minimum(q)
#define __container_of(ptr, type, member) ((ptr) ? reinterpret_cast<type*>(ptr) : nullptr)
static void remqueue(decltype(timer_call::tc_qlink)* e) { erase(e->owner->tc_queue, e->owner); }
static void enqueue_tail(queue_head* q, decltype(timer_call::tc_qlink)* e) { q->entries.push_back(e->owner); }
static void re_queue_tail(queue_head* q, decltype(timer_call::tc_qlink)* e) { remqueue(e); enqueue_tail(q, e); }
static bool queue_empty(queue_head* q) { return q->entries.empty(); }
#define qe_queue_first(q, type, member) ((q)->entries.empty() ? nullptr : (q)->entries.front())
static timer_call_t next(queue_head* q, timer_call_t e) {
    auto it = std::find(q->entries.begin(), q->entries.end(), e);
    return it == q->entries.end() || ++it == q->entries.end() ? nullptr : *it;
}
#define qe_queue_next(q, e, type, member) next(q, e)
/* DECLARATIONS */
/* QUEUE_MACROS */
/* QUEUE_CODE */
namespace DarlingServer {
struct Server {
    int _timerFD = timerfd_create(CLOCK_MONOTONIC, TFD_NONBLOCK | TFD_CLOEXEC);
    uint64_t _currentTimerDeadline = 0;
    std::mutex _timerLock;
    static Server& sharedInstance() { static Server server; return server; }
    void consume();
};
}
struct DTapeHooks {
    /* ARM_HOOK */
};
struct { void (*timer_arm)(uint64_t, bool); } hooks = { DTapeHooks::dtape_hook_timer_arm };
static auto* dtape_hooks = &hooks;
/* BRIDGE */
struct Thread {
    static void kernelAsync(void (*callback)()) { callback(); }
};
void DarlingServer::Server::consume() {
    do {
        /* CONSUME */
    } while (false);
}
static void fired(void* context, void*) {
    static_cast<std::atomic<uint64_t>*>(context)->store(mach_absolute_time());
}
static void init(timer_call& call, std::atomic<uint64_t>& result) {
    call.tc_pqlink.owner = call.tc_qlink.owner = &call;
    call.tc_func = fired;
    call.tc_param0 = &result;
}
static void arm(timer_call& call, uint64_t deadline) {
    timer_call_enter_internal(&call, nullptr, deadline, 0, 0, false);
}
struct callback_context {
    timer_call *self, *other;
    std::atomic<uint64_t>* result;
    int count = 0;
};
static void rearm_callback(void* arg, void*) {
    auto& context = *static_cast<callback_context*>(arg);
    if (++context.count == 1) {
        timer_call_cancel(context.other);
        arm(*context.self, mach_absolute_time() + 20000000);
    } else context.result->store(mach_absolute_time());
}
static void check(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}
static uint64_t armed_deadline() {
    auto& server = DarlingServer::Server::sharedInstance();
    std::lock_guard lock(server._timerLock);
    return server._currentTimerDeadline;
}
static uint64_t wait_short(std::atomic<uint64_t>& result, uint64_t start) {
    auto& server = DarlingServer::Server::sharedInstance();
    uint64_t limit = start + 500000000;
    while (!result.load() && mach_absolute_time() < limit) {
        pollfd fd = {server._timerFD, POLLIN, 0};
        uint64_t now = mach_absolute_time();
        if (now >= limit) break;
        int ready = poll(&fd, 1, int((limit - now) / 1000000 + 1));
        check(ready >= 0, "poll failed");
        if (ready) server.consume();
    }
    check(result.load() != 0, "20 ms timer missed 500 ms bound (later timer still armed)");
    uint64_t elapsed = result.load() - start;
    check(elapsed >= 20000000 && elapsed <= 500000000, "20 ms timer fired outside bounds");
    return elapsed;
}
static void run_case(int argc, char** argv) {
    check(argc == 2, "missing case");
    std::string mode = argv[1];
    std::atomic<uint64_t> long_result{0}, short_result{0};
    timer_call long_call, short_call;
    init(long_call, long_result);
    init(short_call, short_result);
    auto& server = DarlingServer::Server::sharedInstance();
    check(server._timerFD >= 0, "timerfd_create failed");
    arm(long_call, mach_absolute_time() + 10000000000ull);
    if (mode == "stale-expiry" || mode == "stale-disarm") {
        if (mode == "stale-disarm") timer_call_cancel(&long_call);
        std::thread expiry([] { pause_on_unlock = true; dtape_timer_fired(); });
        await_pause();
        auto start = mach_absolute_time();
        std::thread inserter([&] { arm(short_call, start + 20000000); });
        inserter.join();
        release_pause();
        expiry.join();
        printf("%s: short fired after %.3f ms\n", mode.c_str(), wait_short(short_result, start) / 1e6);
    } else if (mode == "publication") {
        auto start = mach_absolute_time();
        std::thread inserter([&] { pause_before_queue = true; arm(short_call, start + 20000000); });
        await_pause();
        dtape_timer_fired();
        release_pause();
        inserter.join();
        printf("publication: short fired after %.3f ms\n", wait_short(short_result, start) / 1e6);
    } else if (mode == "contention") {
        std::atomic<bool> stop{false};
        std::vector<std::thread> workers;
        for (int i = 0; i < 4; ++i) workers.emplace_back([&] {
            std::atomic<uint64_t> unused{0}; timer_call other; init(other, unused);
            while (!stop.load()) {
                arm(other, mach_absolute_time() + 5000000000ull);
                arm(other, mach_absolute_time() + 9000000000ull);
                timer_call_cancel(&other);
                std::this_thread::yield();
            }
        });
        uint64_t worst = 0;
        for (int i = 0; i < 40; ++i) {
            short_result = 0;
            auto start = mach_absolute_time();
            std::thread inserter([&] { arm(short_call, start + 20000000); });
            inserter.join();
            worst = std::max(worst, wait_short(short_result, start));
        }
        stop = true;
        for (auto& worker : workers) worker.join();
        check(!long_result.load(), "ten second timer fired early");
        printf("contention: 40 x 20 ms, four workers, worst %.3f ms\n", worst / 1e6);
    } else if (mode == "cancel") {
        uint64_t first = mach_absolute_time() + 2000000000;
        arm(short_call, first);
        check(armed_deadline() == first, "new minimum not armed");
        arm(short_call, first + 1000000000);
        check(armed_deadline() == first + 1000000000, "same entry rearm did not update minimum");
        check(timer_call_cancel(&short_call), "cancel missed pending short timer");
        check(armed_deadline() == long_call.tc_pqlink.deadline, "cancel did not arm next minimum");
        check(timer_call_cancel(&long_call), "cancel missed long timer");
        itimerspec spec;
        check(timerfd_gettime(server._timerFD, &spec) == 0, "timerfd_gettime failed");
        check(armed_deadline() == 0 && !spec.it_value.tv_sec && !spec.it_value.tv_nsec, "empty queue not disarmed");
        check(!timer_call_cancel(&long_call), "double cancel claimed pending timer");
        puts("cancel, rearm, empty queue and double cancel passed");
    } else if (mode == "consumed") {
        // Inspect the production read-to-dispatch window, before expiry executes.
        check(timer_call_cancel(&long_call), "cancel missed long timer");
        auto start = mach_absolute_time();
        arm(short_call, start + 20000000);
        pollfd fd = {server._timerFD, POLLIN, 0};
        check(poll(&fd, 1, 500) == 1, "timer did not expire");
        // Pause the queue lock so consume has read the fd but not scanned the queue.
        std::thread consumer([&] { pause_before_queue = true; server.consume(); });
        await_pause();
        uint64_t cached = armed_deadline();
        release_pause();
        consumer.join();
        check(cached == 0, "consumed one-shot deadline remained cached");
        puts("consumed one-shot deadline invalidated before asynchronous expiry");
    } else if (mode == "callback") {
        callback_context context{&short_call, &long_call, &short_result};
        short_call.tc_func = rearm_callback;
        short_call.tc_param0 = &context;
        auto start = mach_absolute_time();
        arm(short_call, start + 20000000);
        auto elapsed = wait_short(short_result, start);
        check(context.count == 2 && !long_call.tc_queue && armed_deadline() == 0,
              "callback rearm/cancel did not finish with empty queue");
        printf("callback cancelled sibling and rearmed itself: %.3f ms\n", elapsed / 1e6);
    } else if (mode == "spurious") {
        auto start = mach_absolute_time();
        arm(short_call, start + 20000000);
        pollfd fd = {server._timerFD, POLLIN, 0};
        check(poll(&fd, 1, 500) == 1, "timer did not become readable");
        uint64_t new_deadline = mach_absolute_time() + 20000000;
        arm(short_call, new_deadline); // clears the old unread expiration
        server.consume(); // handles the stale epoll readiness as EAGAIN
        check(armed_deadline() == new_deadline, "stale readiness cleared the new deadline");
        printf("rearm survives stale readiness: %.3f ms\n", wait_short(short_result, start) / 1e6);
    } else throw std::runtime_error("unknown case");
    if (short_call.tc_queue) timer_call_cancel(&short_call);
    if (long_call.tc_queue) timer_call_cancel(&long_call);
}
int main(int argc, char** argv) {
    try { run_case(argc, argv); }
    catch (const std::exception& error) { fprintf(stderr, "%s\n", error.what()); return 1; }
}
