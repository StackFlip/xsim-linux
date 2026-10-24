/* Bounded opt-in observation. Never changes a message, right or result. */
#include "xsim-mach-correlation.h"
#include <array>
#include <atomic>
#include <cerrno>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <mutex>
#include <string>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

namespace {
struct PreserveErrno { int saved = errno; ~PreserveErrno() { errno = saved; } };
uint64_t monotonic_ns() {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count();
}
struct Message { uint64_t key = 0, token = 0; };
struct Rpc {
    uint64_t thread = 0, token = 0;
    uint32_t option = 0, send = 0, receive = 0, name = 0, timeout = 0, priority = 0;
    bool traced = false;
};
/* mmap state: magic, version, limit, records, dropped, termination,
 * started_monotonic_ns, deadline_monotonic_ns. All little-endian uint64_t.
 * termination: 0 armed, 1 record limit, 2 deadline, 3 clean shutdown,
 * 4 write error, 5 live table exhausted. No message is rejected by this code.
 */
struct Recorder {
    std::mutex mutex;
    int fd = -1;
    uint64_t *state = nullptr, next_message = 0, next_rpc = 0;
    std::array<Message, 1024> messages{};
    std::array<Rpc, 4096> rpcs{};
    Recorder() {
        const char *path = std::getenv("XSIM_MACH_CORRELATION_PATH");
        constexpr char root[] = "/mnt/DATA/xsim-linux-cache/";
        if (!path || std::strncmp(path, root, sizeof(root)-1)) return;
        const char *limit_text = std::getenv("XSIM_MACH_CORRELATION_LIMIT");
        const char *seconds_text = std::getenv("XSIM_MACH_CORRELATION_SECONDS");
        char *end = nullptr;
        unsigned long limit = limit_text ? std::strtoul(limit_text, &end, 10) : 8192;
        if (limit_text && (!*limit_text || *end)) return;
        if (limit < 1 || limit > 65536) return;
        unsigned long seconds = seconds_text ? std::strtoul(seconds_text, &end, 10) : 600;
        if (seconds_text && (!*seconds_text || *end)) return;
        if (seconds < 1 || seconds > 3600) return;
        fd = open(path, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0600);
        if (fd < 0) return;
        char state_path[4096];
        if (std::snprintf(state_path, sizeof(state_path), "%s.state", path) >= int(sizeof(state_path))) {
            close(fd); fd = -1; return;
        }
        int sfd = open(state_path, O_RDWR | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0600);
        if (sfd < 0 || ftruncate(sfd, 64)) {
            if (sfd >= 0) close(sfd);
            close(fd); fd = -1; return;
        }
        void *mapping = mmap(nullptr, 64, PROT_READ | PROT_WRITE, MAP_SHARED, sfd, 0);
        close(sfd);
        if (mapping == MAP_FAILED) { close(fd); fd = -1; return; }
        state = static_cast<uint64_t *>(mapping);
        state[0] = 0x5853494d4d433031ULL; state[1] = 1; state[2] = limit;
        state[6] = monotonic_ns(); state[7] = state[6] + seconds * 1000000000ULL;
    }
    ~Recorder() {
        if (state) { if (!state[5]) state[5] = 3; munmap(state, 64); }
        if (fd >= 0) close(fd);
    }
    bool accept() {
        if (!state) return false;
        if (!state[5] && monotonic_ns() >= state[7]) state[5] = 2;
        if (!state[5] && state[3] >= state[2]) state[5] = 1;
        if (state[5]) { ++state[4]; return false; }
        return true;
    }
    void write_record(const char *data, size_t count) {
        size_t done = 0;
        while (done < count) {
            ssize_t n = write(fd, data + done, count - done);
            if (n < 0 && errno == EINTR) continue;
            if (n <= 0) { state[5] = 4; ++state[4]; return; }
            done += n;
        }
        ++state[3];
    }
    Rpc *rpc(uint64_t thread) {
        for (auto &r : rpcs) if (r.thread == thread && thread) return &r;
        return nullptr;
    }
};
Recorder &recorder() { static Recorder value; return value; }
}

extern "C" int xsim_mc_enabled() { PreserveErrno saved; return recorder().state != nullptr; }

extern "C" void xsim_mc_rpc(void *thread, int end, uint32_t option,
    uint32_t send, uint32_t receive, uint32_t name, uint32_t timeout,
    uint32_t priority, uint32_t result) {
    PreserveErrno saved; auto &s = recorder(); if (!s.state) return;
    std::lock_guard guard(s.mutex);
    auto key = reinterpret_cast<uint64_t>(thread);
    Rpc *r = s.rpc(key);
    if (!end) {
        if (!r) for (auto &candidate : s.rpcs) if (!candidate.thread) { r = &candidate; break; }
        if (!r) { ++s.state[4]; s.state[5] = 5; return; }
        *r = {key, ++s.next_rpc, option, send, receive, name, timeout, priority, false};
    } else if (r) {
        if ((r->traced || result) && s.accept()) {
            char line[768];
            int n = std::snprintf(line, sizeof(line),
                "{\"stage\":\"%s\",\"ns\":%llu,\"rpc\":%llu,\"thread\":%llu,"
                "\"options\":%u,\"send_size\":%u,\"receive_size\":%u,\"receive_name\":%u,"
                "\"timeout\":%u,\"priority\":%u,\"result\":%u}\n",
                end == 2 ? "send-return" : "rpc-return", (unsigned long long)monotonic_ns(), (unsigned long long)r->token,
                (unsigned long long)key, r->option, r->send, r->receive, r->name,
                r->timeout, r->priority, result);
            s.write_record(line, n);
        }
        if (end == 1) *r = {};
    }
}

extern "C" void xsim_mc_emit(const char *stage, const xsim_mc_packet *p, int begin) {
    PreserveErrno saved; auto &s = recorder(); if (!s.state) return;
    std::lock_guard guard(s.mutex);
    Message *message = nullptr;
    for (auto &m : s.messages) if (m.key == p->kmsg && p->kmsg) { message = &m; break; }
    if (begin && (p->id == 40231 || p->id == 40331)) {
        /* A begin for a live entry is an integrity failure in the diagnostic.
         * End the recorder, never silently join separate allocations. */
        if (message) { ++s.state[4]; s.state[5] = 5; return; }
        for (auto &m : s.messages) if (!m.key) { message = &m; break; }
        if (!message) { ++s.state[4]; s.state[5] = 5; return; }
        *message = {p->kmsg, ++s.next_message};
    }
    if (!message) return;
    Rpc *r = s.rpc(p->thread); if (r) r->traced = true;
    if (!s.accept()) return;
    char receiver_audit[192] = "null";
    if (p->receiver) std::snprintf(receiver_audit,sizeof(receiver_audit),"[%u,%u,%u,%u,%u,%u,%u,%u]",
        p->receiver_audit[0],p->receiver_audit[1],p->receiver_audit[2],p->receiver_audit[3],
        p->receiver_audit[4],p->receiver_audit[5],p->receiver_audit[6],p->receiver_audit[7]);
    char line[2048];
    int n = std::snprintf(line, sizeof(line),
        "{\"stage\":\"%s\",\"ns\":%llu,\"message\":%llu,\"kmsg_address\":%llu,"
        "\"rpc\":%llu,\"thread\":%llu,\"actor_process\":%llu,\"audit\":[%u,%u,%u,%u,%u,%u,%u,%u],"
        "\"id\":%u,\"bits\":%u,\"size\":%u,\"remote\":%llu,\"local\":%llu,\"voucher\":%u,"
        "\"destination_object\":%llu,\"receiver_process\":%s,\"receiver_name\":%s,"
        "\"receiver_audit\":%s,\"result\":%u,"
        "\"options\":%u,\"send_size\":%u,\"receive_size\":%u,\"receive_name\":%u,\"timeout\":%u,\"priority\":%u}\n",
        stage, (unsigned long long)monotonic_ns(), (unsigned long long)message->token,
        (unsigned long long)p->kmsg, (unsigned long long)(r ? r->token : 0),
        (unsigned long long)p->thread, (unsigned long long)p->actor,
        p->audit[0],p->audit[1],p->audit[2],p->audit[3],p->audit[4],p->audit[5],p->audit[6],p->audit[7],
        p->id,p->bits,p->size,(unsigned long long)p->remote,(unsigned long long)p->local,p->voucher,
        (unsigned long long)p->destination,p->receiver ? std::to_string(p->receiver).c_str() : "null",
        p->receiver_name ? std::to_string(p->receiver_name).c_str() : "null",receiver_audit,p->result,
        r?r->option:0,r?r->send:0,r?r->receive:0,r?r->name:0,r?r->timeout:0,r?r->priority:0);
    if (n > 0 && n < int(sizeof(line))) s.write_record(line,n);
    else { ++s.state[4]; s.state[5] = 4; }
}

extern "C" void xsim_mc_retire(void *kmsg) {
    PreserveErrno saved; auto &s = recorder(); if (!s.state) return;
    std::lock_guard guard(s.mutex);
    for (auto &m : s.messages) if (m.key == reinterpret_cast<uint64_t>(kmsg) && m.key) {
        if (s.accept()) {
            char line[256];
            int n = std::snprintf(line,sizeof(line),
                "{\"stage\":\"retire\",\"ns\":%llu,\"message\":%llu}\n",
                (unsigned long long)monotonic_ns(),(unsigned long long)m.token);
            s.write_record(line,n);
        }
        m = {}; return;
    }
}

extern "C" void xsim_mc_process(uint64_t process, int pid, int nspid,
    uint64_t epoch, uint32_t audit_pid, uint32_t audit_version) {
    PreserveErrno saved; auto &s = recorder(); if (!s.state) return;
    /* Identity is copied by Process while its existing lifecycle lock is held.
     * /proc uses the server namespace PID, not the Darwin PID. */
    unsigned long long start = 0;
    char path[64], raw[4096];
    std::snprintf(path,sizeof(path),"/proc/%d/stat",pid);
    int fd = open(path,O_RDONLY|O_CLOEXEC);
    if (fd >= 0) {
        ssize_t count = read(fd,raw,sizeof(raw)-1); close(fd);
        if (count > 0) {
            raw[count] = 0; char *tail = std::strrchr(raw,')');
            if (tail) { char *save = nullptr; char *field = strtok_r(tail+2," ",&save);
                for (int i=0; field && i<19; ++i) field = strtok_r(nullptr," ",&save);
                if (field) start = std::strtoull(field,nullptr,10);
            }
        }
    }
    std::lock_guard guard(s.mutex); if (!s.accept()) return;
    char line[512];
    int n = std::snprintf(line,sizeof(line),
        "{\"stage\":\"process-epoch\",\"ns\":%llu,\"process\":%llu,\"server_namespace_pid\":%d,"
        "\"darwin_pid\":%d,\"start_ticks\":%s,\"epoch\":%llu,\"audit_pid\":%u,\"audit_version\":%u}\n",
        (unsigned long long)monotonic_ns(),(unsigned long long)process,pid,nspid,
        start ? std::to_string(start).c_str() : "null",(unsigned long long)epoch,audit_pid,audit_version);
    s.write_record(line,n);
}
