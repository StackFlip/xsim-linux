// Controlled dependencies around the complete production launch validator.
#include <darlingserver/fresh-launch.hpp>
#include <darlingserver/rpc.h>
#include <sys/socket.h>
#include <cassert>
#include <cerrno>
#include <cstring>
#include <map>
#include <set>
#include <stdexcept>
#include <cstdio>
using namespace DarlingServer;
struct Mock final: FreshLaunchOps {
    int next = 10, opened = 0, closed = 0, process_calls = 0;
    bool live = true, fail_open = false, fail_contents = false, throw_process = false;
    bool flip_second = false;
    std::map<int, std::string> fds; std::map<std::string, FreshBytes> bytes;
    std::map<std::string, FreshFileIdentity> ids;
    FreshProcessSample sample;
    int add(const std::string& path) { int fd = next++; fds[fd] = path; ++opened; return fd; }
    int pidfd(pid_t pid) override { assert(pid == 500); return add("pidfd"); }
    bool alive(int fd) override { assert(fds.at(fd) == "pidfd"); return live; }
    int openFile(const std::string& p, bool) override { if (fail_open || !ids.count(p)) return -1; return add(p); }
    bool identity(int fd, FreshFileIdentity& id) override { id = ids.at(fds.at(fd)); return true; }
    bool contents(int fd, FreshBytes& out) override { if (fail_contents) return false; out = bytes.at(fds.at(fd)); return true; }
    bool process(pid_t pid, FreshProcessSample& out) override {
        assert(pid == 500); ++process_calls;
        if (throw_process) throw std::bad_alloc();
        out = sample; if (flip_second && process_calls % 2 == 0) ++out.nice;
        return true;
    }
    void closeFd(int fd) noexcept override { assert(fds.erase(fd) == 1); ++closed; }
};
struct Setup {
    FreshLaunchPlan plan{"/prefix", "/host/mldr", "/host/vchroot", "/host/dyld", "/sbin/init"};
    std::shared_ptr<Mock> ops = std::make_shared<Mock>();
    std::shared_ptr<FreshLaunchTrustedChain> chain = std::make_shared<FreshLaunchTrustedChain>();
    std::shared_ptr<FreshLaunchRecord> record;
    dserver_rpc_call_checkin_t call{};
    std::vector<unsigned char> ancillary;
    Setup() {
        std::string paths[] = {plan.loader, plan.vchroot, plan.dyld, plan.prefix + plan.init};
        unsigned inode = 1;
        ops->ids[plan.prefix] = {4, 90, 4096, 1, 0, 1, 0};
        for (const auto& path : paths) {
            FreshBytes b(path.begin(), path.end()); chain->files.push_back({path, b});
            ops->bytes[path] = b; ops->ids[path] = {4, inode++, b.size(), 1, 0, 1, 0};
        }
        auto& s = ops->sample; s.pid = s.tid = 500; s.inner_pid = 1; s.uid = 1000; s.gid = 100;
        s.starttime = 123; s.namespace_device = 4; s.namespace_inode = 777;
        s.scheduler = 0; s.priority = 0; s.nice = 5; s.safe_environment = s.single_thread = true;
        s.executable = {4, 100, 10, 1, 0, 1, 0};
        call.header.number = dserver_callnum_checkin; call.header.pid = call.header.tid = 1;
        call.header.architecture = dserver_rpc_architecture_x86_64;
        call.body.is_fork = false; call.body.stack_hint = 0x12345678; call.body.lifetime_listener_pipe = -1;
        ancillary.resize(CMSG_SPACE(sizeof(ucred)));
        cmsghdr h{}; h.cmsg_level = SOL_SOCKET; h.cmsg_type = SCM_CREDENTIALS; h.cmsg_len = CMSG_LEN(sizeof(ucred));
        memcpy(ancillary.data(), &h, sizeof(h)); ucred c{500,1000,100};
        memcpy(ancillary.data() + CMSG_LEN(0), &c, sizeof(c));

    }
    ~Setup() { record.reset(); assert(ops->opened == ops->closed && ops->fds.empty()); }
    void capture() { record = FreshLaunchRecord::capture(500, plan, chain, ops); assert(record); }
    void loader() {
        ops->sample.executable = ops->ids[plan.loader]; ops->sample.command.clear();
        for (const auto& s : {"mldr!" + plan.vchroot, std::string("vchroot"), plan.prefix, plan.init}) {
            ops->sample.command.insert(ops->sample.command.end(), s.begin(), s.end()); ops->sample.command.push_back(0);
        }
    }
    void ready() { capture(); assert(record->release()); loader(); }
    FreshEnvelope envelope() { return {&call, sizeof(call), ancillary.data(), ancillary.size(), 0}; }
};
struct Publish final: FreshLaunchRecord::Publication {
    bool collision = false; unsigned calls = 0;
    bool publish(const FreshLaunchRecord::Binding& b) noexcept override { ++calls; assert(b.process == 7 && b.thread == 8 && b.generation == 9); return !collision; }
};
static const FreshLaunchRecord::Binding binding{7,8,9};
static int gate_calls, gate_mode;
static ssize_t gate(int, void* buffer, size_t size, int flags) {
    ++gate_calls;
    if (gate_calls == 1 && gate_mode == 1) { errno = EINTR; return -1; }
    if (gate_mode == 2) return 0;
    if (gate_mode == 3) { errno = EPIPE; return -1; }
    if (flags == MSG_NOSIGNAL) { assert(size == 1 && *(unsigned char*)buffer == 'G'); return gate_mode == 4 ? 2 : 1; }
    assert(flags == MSG_TRUNC && size == 2); *(unsigned char*)buffer = gate_mode == 5 ? 'X' : 'H';
    return gate_mode == 4 ? 3 : 1;
}
int main() {
    assert(!freshLaunchConfiguredChain());
    for (gate_mode = 0; gate_mode < 6; ++gate_mode) {
        gate_calls = 0; int receive = freshLaunchGateReceive(3, 'H', gate);
        assert(receive == (gate_mode <= 1 ? 0 : gate_mode == 3 ? EPIPE : EPROTO));
        assert(gate_calls == (gate_mode == 1 ? 2 : 1));
        gate_calls = 0; int send = freshLaunchGateSend(3, 'G', gate);
        assert(send == (gate_mode <= 1 || gate_mode == 5 ? 0 : gate_mode == 3 ? EPIPE : EPROTO));
    }
    { Setup x; x.ready(); auto c = x.record->begin(x.envelope(), true); assert(c && c->linuxPid() == 500);
      assert(!x.record->begin(x.envelope(), true)); Publish p; assert(c->commit(binding, p)); assert(p.calls == 1);
      assert(!c->commit(binding, p)); assert(!x.record->release()); c.reset(); assert(x.record->state() == FreshLaunchRecord::State::Consumed); }
    { Setup x; x.capture(); assert(!x.record->begin(x.envelope(), true)); assert(x.record->state() == FreshLaunchRecord::State::Held); }
    { Setup x; x.ready(); auto c = x.record->begin(x.envelope(), true); assert(c); c.reset(); assert(x.record->state() == FreshLaunchRecord::State::Retired); }
    { Setup x; x.ready(); auto c = x.record->begin(x.envelope(), true); Publish p; p.collision = true; assert(!c->commit(binding,p)); assert(x.record->state() == FreshLaunchRecord::State::Retired); }
    { Setup x; x.ready(); assert(!x.record->begin(x.envelope(), false)); assert(x.record->state() == FreshLaunchRecord::State::Retired); }
    { Setup x; x.capture(); x.chain->files[0].bytes.clear(); assert(x.record->release()); x.loader(); assert(x.record->begin(x.envelope(),true)); } // immutable record copy
    for (int mode=0; mode<20; ++mode) {
        Setup x; x.ready(); auto e=x.envelope();
        switch(mode) {
        case 0: x.call.header.pid=2; break;
        case 1: x.call.header.tid=2; break;
        case 2: x.call.body.is_fork=true; break;
        case 3: x.call.body.lifetime_listener_pipe=0; break;
        case 4: x.call.body.stack_hint=0; break;
        case 5: --e.body_size; break;
        case 6: ++e.body_size; break;
        case 7: e.message_flags=MSG_CTRUNC; break;
        case 8: e.message_flags=MSG_TRUNC; break;
        case 9: e.control_size=sizeof(cmsghdr)-1; break;
        case 10: { ucred c{501,1000,100};memcpy(x.ancillary.data()+CMSG_LEN(0),&c,sizeof(c)); break; }
        case 11: { ucred c{500,1001,100};memcpy(x.ancillary.data()+CMSG_LEN(0),&c,sizeof(c)); break; }
        case 12: { cmsghdr h{}; memcpy(&h,x.ancillary.data(),sizeof(h));h.cmsg_len=sizeof(cmsghdr)-1;memcpy(x.ancillary.data(),&h,sizeof(h)); break; }
        case 13: { cmsghdr h{}; memcpy(&h,x.ancillary.data(),sizeof(h));h.cmsg_len=65535;memcpy(x.ancillary.data(),&h,sizeof(h)); break; }
        case 14: e.control_size=0; break;
        case 15: x.call.header.number=dserver_callnum_checkout; break;
        case 16: x.call.header.architecture=dserver_rpc_architecture_i386; break;
        case 17: { cmsghdr h{};memcpy(&h,x.ancillary.data(),sizeof(h));h.cmsg_type=SCM_RIGHTS;memcpy(x.ancillary.data(),&h,sizeof(h));break; }
        case 18: { auto copy=x.ancillary;x.ancillary.insert(x.ancillary.end(),copy.begin(),copy.end());e.control=x.ancillary.data();e.control_size=x.ancillary.size();break; }
        case 19: *(reinterpret_cast<unsigned char*>(&x.call)+offsetof(dserver_rpc_call_checkin_t,body)+offsetof(dserver_call_checkin_t,is_fork))=2; break;
        }
        assert(!x.record->begin(e,true)); assert(x.record->state()==FreshLaunchRecord::State::Retired);
    }
    for (bool after_begin : {false,true}) for (int mode=0;mode<15;++mode) {
        Setup x; x.ready(); std::unique_ptr<FreshLaunchRecord::Claim> c;
        if(after_begin) { c=x.record->begin(x.envelope(),true);assert(c); }
        switch(mode) {
        case 0: x.ops->live=false; break;
        case 1: ++x.ops->sample.starttime; break;
        case 2: ++x.ops->sample.namespace_inode; break;
        case 3: x.ops->sample.single_thread=false; break;
        case 4: x.ops->sample.safe_environment=false; break;
        case 5: x.ops->sample.inner_pid=2; break;
        case 6: ++x.ops->sample.nice; break;
        case 7: ++x.ops->sample.executable.inode; break;
        case 8: x.ops->sample.command.back()='X'; break;
        case 9: x.ops->bytes[x.plan.vchroot][0]^=1; break;
        case 10: ++x.ops->ids[x.plan.prefix+x.plan.init].inode; break;
        case 11: ++x.ops->ids[x.plan.prefix].inode; break;
        case 12: x.ops->throw_process=true; break;
        case 13: x.ops->fail_contents=true; break;
        case 14: x.ops->flip_second=true; break;
        }
        if(after_begin) { Publish p;assert(!c->commit(binding,p));assert(p.calls==0); }
        else assert(!x.record->begin(x.envelope(),true));
        assert(x.record->state()==FreshLaunchRecord::State::Retired);
    }
    for(int mode=0;mode<7;++mode) {
        Setup x;
        switch(mode) { case 0:x.chain.reset();break;case 1:x.chain->files.clear();break;
        case 2:x.chain->files[3].path="/wrong";break;case 3:x.ops->fail_open=true;break;
        case 4:x.ops->throw_process=true;break;case 5:x.plan.init="../init";break;
        case 6:x.ops->bytes[x.plan.dyld][0]^=1;break; }
        assert(!FreshLaunchRecord::capture(500,x.plan,x.chain,x.ops));
    }
    puts("fresh launch: checked gate, exact envelope/chain, identity, one-use claims and cleanup pass; capabilities absent");
}
