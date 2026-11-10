// Only host plumbing is synthetic. The dispatcher, continuation entry and
// suspension functions below are extracted verbatim from the production source.
#include <cassert>
#include <chrono>
#include <condition_variable>
#include <cstdlib>
#include <functional>
#include <iostream>
#include <memory>
#include <mutex>
#include <queue>
#include <shared_mutex>
#include <sstream>
#include <stack>
#include <stdexcept>
#include <string>
#include <sys/socket.h>
#include <ucontext.h>
#include <unistd.h>
#include <vector>
#include "saved_reply_ring.hpp"

using libsimple_lock_t = std::mutex;
static void libsimple_lock_unlock(libsimple_lock_t* lock) { lock->unlock(); }
static libsimple_lock_t* unlockMeWhenSuspending = nullptr;
static int interruptDisableCount = 0;
static ucontext_t backToThreadTopContext;
static volatile bool returningToThreadTop = false;
static std::function<void()> currentContinuation;
static void dtape_thread_entering(void*) {}
static void dtape_thread_exiting(void*) {}

struct StackPool {
    struct Stack {
        void* base = nullptr;
        size_t size = 0;
        bool isValid() const { return base != nullptr; }
    };
    void allocate(Stack& stack) {
        assert(!stack.isValid());
        stack.size = 128 * 1024;
        stack.base = std::malloc(stack.size);
        assert(stack.base);
    }
    void free(Stack& stack) {
        std::free(stack.base);
        stack = {};
    }
} stackPool;

struct Log {
    std::ostringstream out;
    const char* endLog = "\n";
    std::ostream& debug() { return out; }
    std::ostream& info() { return out; }
    std::ostream& warning() { return out; }
} threadLog, microthreadLog;

namespace DarlingServer {
struct Thread;
struct Process { int id() const { return 83286; } int nsid() const { return 77; } };
struct Call {
    enum class Number { InterruptEnter = 14, MachMessage = 38, TimedWait = 62 };
    struct Header { int pid = 77, tid = 1052; } header;
    Number n;
    std::function<void()> body;
    std::chrono::steady_clock::time_point created = std::chrono::steady_clock::now();
    Call(Number number, std::function<void()> callback): n(number), body(callback) {}
    Number number() const { return n; }
    auto diagnosticCreated() const { return created; }
    const Header& diagnosticHeader() const { return header; }
    static const char* callNumberToString(Number) { return "synthetic"; }
    void processCall() { body(); }
};
struct Thread: std::enable_shared_from_this<Thread> {
    enum class DeferralState { NotDeferred, DeferredPending };
    DeferralState _deferralState = DeferralState::NotDeferred;
    std::shared_mutex _rwlock;
    std::condition_variable_any _runningCondvar;
    int _tid = 85106, _nstid = 1052, _eid = 1;
    std::shared_ptr<Process> _process = std::make_shared<Process>();
    std::shared_ptr<Call> _pendingCall, _activeCall;
    std::function<void()> _continuationCallback, _interruptedContinuation;
    std::queue<std::shared_ptr<Call>> _pendingInterrupts;
    struct Interrupt { StackPool::Stack savedStack; std::shared_ptr<Call> interruptedCall; };
    std::stack<Interrupt> _interrupts;
    SavedReplyCapture::Ring _replyEvents;
    StackPool::Stack _stack;
    ucontext_t _resumeContext{}, _syscallReturnHereDuringInterrupt{};
    void* _dtapeThread = nullptr;
    bool _running = false, _dead = false, _terminating = false, _suspended = false;
    bool _pendingCallOverride = false, _interruptedForSignal = false;
    bool _handlingInterruptedCall = false, _didSyscallReturnDuringInterrupt = false;
    void _recordReply(const char*) {}
    void _scheduleRelease() { assert(false); }
    void notifyDead() { assert(false); }
    void setPendingCall(std::shared_ptr<Call>);
    void makePendingCallActive();
    static void microthreadWorker();
    static void microthreadContinuation();
    void doWork();
    void suspend(std::function<void()> = nullptr, libsimple_lock_t* = nullptr);
    void resume();
    ~Thread() { stackPool.free(_stack); }
};
static std::shared_ptr<Thread> currentThreadVar;
static std::ostream& operator<<(std::ostream& out, const Thread& t) { return out << t._tid; }
struct Server {
    std::queue<std::shared_ptr<Thread>> ready;
    static Server& sharedInstance() { static Server server; return server; }
    void scheduleThread(std::shared_ptr<Thread> t) { ready.push(t); }
    void drain() {
        unsigned count = 0;
        while (!ready.empty()) {
            assert(++count < 20); // A pending RPC must not busy-loop a blocked wait.
            auto t = ready.front(); ready.pop(); t->doWork();
        }
    }
};
}
using namespace DarlingServer;

/* PRODUCTION */

using wait_result_t = int;
using kern_return_t = int;
using semaphore_t = void*;
using thread_continue_t = void (*)(void*, wait_result_t);
enum { THREAD_AWAKENED, THREAD_TIMED_OUT, THREAD_INTERRUPTED, THREAD_RESTART };
enum { TH_WAIT = 1, THREAD_WAITING = -1, KERN_SUCCESS = 0,
       KERN_OPERATION_TIMED_OUT = 49, KERN_ABORTED = 14, KERN_TERMINATED = 37,
       KERN_FAILURE = 5 };
struct XnuThread {
    std::mutex mutex;
    int state = TH_WAIT, wait_result = THREAD_WAITING;
    thread_continue_t continuation = nullptr;
    void* parameter = nullptr;
};
struct dtape_thread_t {
    XnuThread xnu_thread;
    libsimple_lock_t wait_publication_lock;
    Thread* context;
};
static void thread_lock(XnuThread* thread) { thread->mutex.lock(); }
static void thread_unlock(XnuThread* thread) { thread->mutex.unlock(); }
static void libsimple_lock_lock(libsimple_lock_t* lock) { lock->lock(); }
[[noreturn]] static void thread_terminate_self() { std::abort(); }
[[noreturn]] static void panic(const char*) { std::abort(); }
static void dtape_log_error(const char*, ...) {}
static XnuThread* current_thread() {
    return &static_cast<dtape_thread_t*>(currentThreadVar->_dtapeThread)->xnu_thread;
}
static struct Hooks {
    dtape_thread_t* (*current_thread)();
    void (*thread_suspend)(Thread*, void (*)(void*), void*, libsimple_lock_t*);
} hooks = {
    [] { return static_cast<dtape_thread_t*>(currentThreadVar->_dtapeThread); },
    [](Thread* thread, void (*continuation)(void*), void* context, libsimple_lock_t* lock) {
        thread->suspend(continuation ? std::function<void()>([=] { continuation(context); })
                                    : nullptr, lock);
    },
};
static Hooks* dtape_hooks = &hooks;
static wait_result_t thread_block_parameter(thread_continue_t, void*);

/* WAIT_GATE */

// A datagram client sends call numbers and reads actual completion results.
// No Apple program, process attachment, or container is used.
struct Client {
    int fd[2];
    std::shared_ptr<Thread> thread = std::make_shared<Thread>();
    dtape_thread_t dtape{{}, {}, thread.get()};
    std::vector<int> completed;
    bool sendDuringReply = false;
    int wakeResult = -1, continuationRuns = 0, messageRuns = 0, interrupts = 0;
    Client() {
        assert(socketpair(AF_UNIX, SOCK_DGRAM, 0, fd) == 0);
        thread->_dtapeThread = &dtape;
    }
    ~Client() { close(fd[0]); close(fd[1]); }
    void reply(int number, int result) {
        int packet[] = {number, result};
        assert(send(fd[1], packet, sizeof(packet), 0) == sizeof(packet));
        completed.push_back(number);
        thread->_activeCall = nullptr;
    }
    static void waitCompleted(void* context, wait_result_t result) {
        auto self = static_cast<Client*>(context);
        ++self->continuationRuns;
        self->reply(62, semaphore_convert_wait_result(result, nullptr, "fixture"));
        if (self->sendDuringReply) {
            self->sendCall(Call::Number::MachMessage);
            // Model a second worker taking the new dispatch before this
            // worker finishes. Production doWork sees _running and returns.
            Server::sharedInstance().drain();
            assert(self->messageRuns == 0);
        }
        setcontext(&backToThreadTopContext); // Same non-returning syscall exit.
        std::abort();
    }
    void wake(wait_result_t result) {
        thread_lock(&dtape.xnu_thread);
        assert(dtape.xnu_thread.state & TH_WAIT);
        dtape.xnu_thread.state &= ~TH_WAIT;
        dtape.xnu_thread.wait_result = result;
        thread_unlock(&dtape.xnu_thread);
        wakeResult = semaphore_convert_wait_result(result, nullptr, "wake");
    }
    void sendCall(Call::Number number) {
        int packet = int(number), received = -1;
        assert(send(fd[0], &packet, sizeof(packet), 0) == sizeof(packet));
        assert(recv(fd[1], &received, sizeof(received), 0) == sizeof(received));
        assert(received == packet);
        auto callback = [this, number] {
            if (number == Call::Number::TimedWait) {
                thread_block_parameter(waitCompleted, this);
                assert(false); // A continuation replaces the old stack.
            } else if (number == Call::Number::InterruptEnter) {
                ++interrupts;
                assert(thread->_interrupts.size() == 1);
                assert(thread->_interrupts.top().interruptedCall->number() == Call::Number::TimedWait);
                assert(thread->_interruptedContinuation);
                thread->_activeCall = nullptr;
            } else {
                ++messageRuns;
                assert(!(dtape.xnu_thread.state & TH_WAIT));
                reply(38, 0);
            }
        };
        thread->setPendingCall(std::make_shared<Call>(number, callback));
        Server::sharedInstance().scheduleThread(thread);
    }
    void checkReplies(int result) {
        assert((completed == std::vector<int>{62, 38}));
        for (auto expected : {std::pair<int,int>{62, result}, {38, 0}}) {
            int packet[2];
            assert(recv(fd[0], packet, sizeof(packet), MSG_DONTWAIT) == sizeof(packet));
            assert(packet[0] == expected.first && packet[1] == expected.second);
        }
        int extra;
        assert(recv(fd[0], &extra, sizeof(extra), MSG_DONTWAIT) == -1);
        assert(continuationRuns == 1 && messageRuns == 1);
        assert(!thread->_pendingCall && !thread->_activeCall);
        assert(!thread->_continuationCallback && !thread->_suspended);
    }
};

int main(int argc, char** argv) {
    assert(argc == 2);
    const std::string mode = argv[1];
    Client client;
    auto& server = Server::sharedInstance();
    client.sendCall(Call::Number::TimedWait);
    server.drain();
    assert(client.thread->_suspended && client.thread->_continuationCallback);
    if (mode == "interrupt") {
        client.sendCall(Call::Number::InterruptEnter);
        server.drain();
        assert(client.interrupts == 1 && client.continuationRuns == 0);
        stackPool.free(client.thread->_interrupts.top().savedStack);
        std::cout << "interrupt entry preserves the interrupted continuation\n";
        return 0;
    }
    if (mode == "repark") {
        client.thread->resume(); server.drain();
        assert(client.thread->_suspended && !client.thread->_continuationCallback);
    }
    if (mode == "sequential" || mode == "reply-race") {
        client.sendDuringReply = mode == "reply-race";
        client.wake(THREAD_TIMED_OUT);
        client.thread->resume(); server.drain();
    }
    if (mode != "reply-race") {
        client.sendCall(Call::Number::MachMessage);
        server.drain();
    }
    if (mode != "sequential" && mode != "reply-race") {
        assert(client.completed.empty() && client.messageRuns == 0);
        assert(client.thread->_suspended && client.thread->_pendingCall);
        // Repeat unrelated rescheduling: no false timeout, reply or spin.
        for (int i = 0; i < 3; ++i) { client.thread->resume(); server.drain(); }
        assert(client.completed.empty());
        client.wake(mode == "signal" ? THREAD_INTERRUPTED : THREAD_TIMED_OUT);
        client.thread->resume(); server.drain();
    }
    client.checkReplies(client.wakeResult);
    std::cout << mode << ": wait result=" << client.wakeResult
              << ", then Mach reply=0; each completed exactly once\n";
}
