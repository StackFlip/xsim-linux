// Only microthread scheduling/semaphore plumbing is replaced by host threads.
// The queue dispatcher and timer implementation are inserted from production.
#include <functional>
#include <memory>
#include <queue>
#include <sys/epoll.h>
#include <sys/eventfd.h>
#include <sys/socket.h>

struct WorkerExit {};
static std::mutex hostLock;
static std::condition_variable hostCV;
static bool stopping = false, gateArmed = false, gateEntered = false, gateReleased = false;
static bool releaseBlocker = false, timerConsumed = false;
static std::vector<std::thread> hostWorkers;
static thread_local unsigned hostWorkerID;
struct dtape_semaphore_t { unsigned count = 0; };
static dtape_semaphore_t* dtape_semaphore_create(void*, int) {
    static dtape_semaphore_t semaphore;
    return &semaphore;
}
static void dtape_semaphore_up(dtape_semaphore_t* semaphore) {
    std::lock_guard lock(hostLock);
    ++semaphore->count;
    hostCV.notify_all();
}
static bool dtape_semaphore_down_simple(dtape_semaphore_t* semaphore) {
    std::unique_lock lock(hostLock);
    hostCV.wait(lock, [&] { return stopping || semaphore->count; });
    if (stopping) throw WorkerExit{};
    --semaphore->count;
    // Pause a signaled worker before it can decrement the available count,
    // modeling an ordinary scheduler interleaving, not a slow timer clock.
    if (hostWorkerID == 0 && gateArmed) {
        gateArmed = false;
        gateEntered = true;
        hostCV.notify_all();
        hostCV.wait(lock, [] { return stopping || gateReleased; });
        if (stopping) throw WorkerExit{};
    }
    return true;
}
using libsimple_lock_t = std::mutex;
static void libsimple_lock_lock(libsimple_lock_t* lock) { lock->lock(); }
static void libsimple_lock_unlock(libsimple_lock_t* lock) { lock->unlock(); }
namespace DarlingServer {
struct Process {
    void* _dtapeTask = nullptr;
    static Process* kernelProcess() { static Process process; return &process; }
};
struct Thread : std::enable_shared_from_this<Thread> {
    struct KernelThreadConstructorTag {};
    explicit Thread(KernelThreadConstructorTag) {}
    static void kernelAsync(std::function<void()>);
    void startKernelThread(std::function<void()> callback) {
        std::lock_guard lock(hostLock);
        unsigned id = hostWorkers.size();
        hostWorkers.emplace_back([id, callback] {
            hostWorkerID = id;
            try { callback(); } catch (const WorkerExit&) {}
        });
    }
    static Thread* currentThread() { static Thread thread(KernelThreadConstructorTag{}); return &thread; }
    [[noreturn]] void terminate() { throw WorkerExit{}; }
};
}
using DarlingServer::Thread;
/* TIMER_HARNESS */

static bool await(const std::function<bool()>& predicate) {
    std::unique_lock lock(hostLock);
    return hostCV.wait_for(lock, std::chrono::seconds(2), predicate);
}
static void await_available() {
    auto end = std::chrono::steady_clock::now() + std::chrono::seconds(2);
    while (std::chrono::steady_clock::now() < end) {
        {
            std::lock_guard lock(kernelAsyncRunnerQueueLock);
            if (kernelAsyncRunnersAvailable && kernelAsyncRunnerQueue.empty()) return;
        }
        std::this_thread::yield();
    }
    throw std::runtime_error("worker did not become idle");
}
struct Client {
    timer_call call;
    std::atomic<uint64_t> result{0};
    int sockets[2];
};
static void reply_expired(void* pointer, void*) {
    auto& client = *static_cast<Client*>(pointer);
    client.result = mach_absolute_time();
    int result = 49; // KERN_OPERATION_TIMED_OUT, delivered over a real datagram.
    check(send(client.sockets[0], &result, sizeof(result), 0) == sizeof(result), "reply failed");
}
static void run(const std::string& mode) {
    Thread::kernelAsync([] {});
    await_available();
    if (mode == "backlog") {
        {
            std::lock_guard lock(hostLock);
            gateArmed = true;
        }
        Thread::kernelAsync([] {
            std::unique_lock lock(hostLock);
            hostCV.wait(lock, [] { return releaseBlocker || stopping; });
        });
        check(await([] { return gateEntered; }), "worker reservation gate missed");
    }

    auto& server = DarlingServer::Server::sharedInstance();
    int epollFD = epoll_create1(EPOLL_CLOEXEC);
    int stopFD = eventfd(0, EFD_CLOEXEC | EFD_NONBLOCK);
    check(epollFD >= 0 && stopFD >= 0, "event loop descriptors failed");
    epoll_event event{};
    event.events = EPOLLIN;
    for (int fd : {server._timerFD, stopFD}) {
        event.data.fd = fd;
        check(epoll_ctl(epollFD, EPOLL_CTL_ADD, fd, &event) == 0, "epoll add failed");
    }
    std::thread loop([&] {
        epoll_event events[16];
        while (true) {
            // Same indefinite wait and level-triggered timer registration as Server::start.
            int count = epoll_wait(epollFD, events, 16, -1);
            if (count < 0 && errno == EINTR) continue;
            assert(count > 0);
            for (int i = 0; i < count; ++i) {
                if (events[i].data.fd == stopFD) return;
                server.consume();
                std::lock_guard lock(hostLock);
                timerConsumed = true;
                hostCV.notify_all();
            }
        }
    });
    Client clients[12];
    uint64_t start = mach_absolute_time();
    for (auto& client : clients) {
        check(socketpair(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0,
                         client.sockets) == 0, "client socketpair failed");
        init(client.call, client.result);
        client.call.tc_func = reply_expired;
        client.call.tc_param0 = &client;
        arm(client.call, start + 20000000);
    }
    bool consumed = await([] { return timerConsumed; });
    {
        std::lock_guard lock(hostLock);
        gateReleased = true;
        hostCV.notify_all();
    }
    unsigned replies = 0;
    uint64_t worst = 0;
    for (auto& client : clients) {
        pollfd fd{client.sockets[1], POLLIN, 0};
        uint64_t now = mach_absolute_time();
        int remaining = now < start + 500000000 ? (start + 500000000 - now) / 1000000 : 0;
        if (poll(&fd, 1, remaining) == 1) {
            int result = 0;
            check(recv(fd.fd, &result, sizeof(result), 0) == sizeof(result) && result == 49,
                  "wrong timeout reply");
            ++replies;
            worst = std::max(worst, client.result.load() - start);
        }
    }
    // Let blocked callbacks unwind before cleaning up, including the red control.
    {
        std::lock_guard lock(hostLock);
        releaseBlocker = true;
        hostCV.notify_all();
    }
    await_available();
    eventfd_write(stopFD, 1);
    loop.join();
    {
        std::lock_guard lock(hostLock);
        stopping = true;
        hostCV.notify_all();
    }
    for (auto& worker : hostWorkers) worker.join();
    for (auto& client : clients) {
        timer_call_cancel(&client.call);
        close(client.sockets[0]);
        close(client.sockets[1]);
    }
    close(stopFD);
    close(epollFD);
    printf("%s: timerfd consumed=%d, replies within 500 ms=%u/12, worst=%.3f ms\n",
           mode.c_str(), consumed, replies, worst / 1e6);
    check(consumed && replies == 12 && worst >= 20000000 && worst <= 500000000,
          "20 ms clients starved behind reserved kernel worker");
}
int main(int argc, char** argv) {
    try { check(argc == 2, "missing case"); run(argv[1]); }
    catch (const std::exception& error) { fprintf(stderr, "%s\n", error.what()); return 1; }
}
