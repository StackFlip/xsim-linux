// Local production-parser/receive controls. No Darling, child or process control.
#include <darlingserver/call-envelope.hpp>
#include <darlingserver/message.hpp>
#include <darlingserver/rpc.h>
#include <darlingserver/rpc.internal.h>
#include <darlingserver/rpc-supplement.h>
#include <array>
#include <cassert>
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <new>
#include <unistd.h>
using namespace DarlingServer;
using Error = CallEnvelopeError;
int factoryEntries = 0;
void* callEntryForFixture(Message&&); // Exact production entry prefix, isolated by verifier.
static long failNew = -1;
static bool failAfterReceive = false;
void* operator new(size_t n) {
    if (failNew >= 0 && failNew-- == 0) { failNew = -1; throw std::bad_alloc(); }
    if (void* p=std::malloc(n?n:1)) return p;
    throw std::bad_alloc();
}
void* operator new[](size_t n) { return ::operator new(n); }
void operator delete(void* p) noexcept { std::free(p); }
void operator delete[](void* p) noexcept { std::free(p); }
void operator delete(void* p,size_t) noexcept { std::free(p); }
void operator delete[](void* p,size_t) noexcept { std::free(p); }
struct Seen {int fd;unsigned closed;};
static Seen seen[256];static size_t seenCount=0;static int receives=0,results=0;
extern "C" int __real_close(int);
extern "C" int __wrap_close(int fd) {for(size_t i=0;i<seenCount;i++)if(seen[i].fd==fd)++seen[i].closed;return __real_close(fd);}
extern "C" int __real_recvmmsg(int,mmsghdr*,unsigned,int,timespec*);
extern "C" int __wrap_recvmmsg(int fd,mmsghdr* messages,unsigned n,int flags,timespec* timeout){
    ++receives;int ret=__real_recvmmsg(fd,messages,n,flags,timeout);
    for(int i=0;i<ret;i++){
        ++results;
        for(auto h=CMSG_FIRSTHDR(&messages[i].msg_hdr);h;h=CMSG_NXTHDR(&messages[i].msg_hdr,h)){
            if(h->cmsg_level!=SOL_SOCKET||h->cmsg_type!=SCM_RIGHTS)continue;
            for(size_t j=0;j<(h->cmsg_len-CMSG_LEN(0))/sizeof(int);j++){
                assert(seenCount<std::size(seen));int value;memcpy(&value,CMSG_DATA(h)+j*sizeof(int),sizeof(int));
                seen[seenCount++]={value,0};assert(fcntl(value,F_GETFD)&FD_CLOEXEC);
            }
        }
    }
    if(ret>0&&failAfterReceive){failNew=0;failAfterReceive=false;}
    return ret;
}
static void closed(){for(size_t i=0;i<seenCount;i++){assert(seen[i].closed==1);assert(fcntl(seen[i].fd,F_GETFD)<0&&errno==EBADF);}}
static void reset(){closed();seenCount=0;receives=results=factoryEntries=0;failNew=-1;}
struct Pair {
    int sock[2],pipefd[2];
    Pair(){assert(socketpair(AF_UNIX,SOCK_DGRAM|SOCK_CLOEXEC,0,sock)==0);assert(pipe2(pipefd,O_CLOEXEC)==0);int one=1;assert(setsockopt(sock[1],SOL_SOCKET,SO_PASSCRED,&one,sizeof(one))==0);}
    ~Pair(){for(int fd:sock)__real_close(fd);for(int fd:pipefd)__real_close(fd);}
    void send(const void* data,size_t size,unsigned rights=1){
        alignas(cmsghdr) unsigned char control[512]{};iovec io{const_cast<void*>(data),size};msghdr m{};m.msg_iov=&io;m.msg_iovlen=1;
        if(rights){m.msg_control=control;m.msg_controllen=CMSG_SPACE(rights*sizeof(int));assert(m.msg_controllen<=sizeof(control));auto h=CMSG_FIRSTHDR(&m);h->cmsg_level=SOL_SOCKET;h->cmsg_type=SCM_RIGHTS;h->cmsg_len=CMSG_LEN(rights*sizeof(int));for(unsigned i=0;i<rights;i++)memcpy(CMSG_DATA(h)+i*sizeof(int),&pipefd[0],sizeof(int));}
        assert(sendmsg(sock[0],&m,MSG_NOSIGNAL)==static_cast<ssize_t>(size));
    }
    void alive(){assert(fcntl(pipefd[0],F_GETFD)>=0&&fcntl(pipefd[1],F_GETFD)>=0);}
};
static dserver_rpc_call_checkin_t checkin(){dserver_rpc_call_checkin_t c{};c.header={dserver_callnum_checkin,41,43,dserver_rpc_architecture_x86_64};c.body.lifetime_listener_pipe=-1;return c;}
static void realSequences(){
    reset();Pair p;auto good=checkin(),bad=good;bad.body.lifetime_listener_pipe=1;
    std::array<unsigned char,300> tooLarge{};memcpy(tooLarge.data(),&good,sizeof(good));
    {MessageQueue q;p.send(&good,3);p.send(&bad,sizeof(bad));p.send(tooLarge.data(),tooLarge.size());p.send(&good,sizeof(good),32);p.send(&good,sizeof(good));
     assert(!q.receiveMany(p.sock[1]));assert(results==5&&seenCount>=5);
     int delivered=0;for(auto m=q.pop();m;m=q.pop()){
         ++delivered;int before=factoryEntries;failNew=0;void* r=callEntryForFixture(std::move(*m));assert(failNew==0);failNew=-1;
         if(delivered<3){assert(!r&&factoryEntries==before);}else{
             assert(r&&factoryEntries==before+1);ucred c{};assert(m->copyCredentialsOut(c)&&c.pid==getpid());
             // Header namespace IDs deliberately differ from actual SCM PID/TID.
             auto fds=m->descriptors();assert(fds.size()==1);char x='v',y=0;assert(write(p.pipefd[1],&x,1)==1&&read(fds[0],&y,1)==1&&y==x);
         }
     }assert(delivered==3&&factoryEntries==1);}
    closed();p.alive();
    // A subsequent receive after the malformed batch still reaches the entry.
    reset();{MessageQueue q;p.send(&good,sizeof(good));q.receiveMany(p.sock[1]);auto m=q.pop();assert(m&&callEntryForFixture(std::move(*m))&&factoryEntries==1);}
    closed();p.alive();puts("actual_receive: short_bad_index_payload_trunc_control_trunc_then_valid_and_next_batch pass");
}
static void realCredentialAndHeaderRejection(){
    reset();Pair p;auto good=checkin();
    {MessageQueue q;int off=0;assert(setsockopt(p.sock[1],SOL_SOCKET,SO_PASSCRED,&off,sizeof(off))==0);
     p.send(&good,sizeof(good));q.receiveMany(p.sock[1]);auto missing=q.pop();assert(missing);
     assert(validateCallEnvelope(*missing)==Error::Credentials&&!callEntryForFixture(std::move(*missing))&&factoryEntries==0);
     missing.reset();reset();int on=1;assert(setsockopt(p.sock[1],SOL_SOCKET,SO_PASSCRED,&on,sizeof(on))==0);
     auto bad=good;bad.header.pid=0;p.send(&bad,sizeof(bad));bad=good;bad.header.tid=-1;p.send(&bad,sizeof(bad));
     bad=good;bad.header.architecture=dserver_rpc_architecture_invalid;p.send(&bad,sizeof(bad));
     bad=good;uint32_t number=0xffffffffu;memcpy(&bad.header.number,&number,sizeof(number));p.send(&bad,sizeof(bad));
     dserver_rpc_call_push_reply_t push{};push.header=good.header;push.header.number=dserver_callnum_push_reply;p.send(&push,sizeof(push),0);
     p.send(&good,sizeof(good));q.receiveMany(p.sock[1]);unsigned n=0;
     for(auto m=q.pop();m;m=q.pop()){++n;void* accepted=callEntryForFixture(std::move(*m));assert((accepted!=nullptr)==(n==6));}
     assert(n==6&&factoryEntries==1);
    }closed();p.alive();puts("actual_receive: missing_credentials_bad_pid_tid_arch_number_push_without_sync_then_valid pass");
}
static void currentOwnership(){
    reset();Pair p;auto c=checkin();c.body.lifetime_listener_pipe=0;
    {MessageQueue q;p.send(&c,sizeof(c));q.receiveMany(p.sock[1]);auto m=q.pop();assert(m&&validateCallEnvelope(*m)==Error::None);
     m->rawHeader().msg_control=nullptr;m->rawHeader().msg_controllen=SIZE_MAX;
     assert(validateCallEnvelope(*m)==Error::None); // Saved actual bounds win.
     int extracted=m->extractDescriptorAtIndex(0);assert(extracted>=0);assert(validateCallEnvelope(*m)==Error::DescriptorIndex);
     assert(close(extracted)==0); // Stale raw rights bytes cannot restore current count.
    }closed();p.alive();puts("current_inventory: extracted_right_not_reacquired_by_raw_bytes pass");
}
static void allocationFailures(){
    reset();Pair p;auto c=checkin();{MessageQueue q;p.send(&c,sizeof(c));failNew=0;bool threw=false;try{q.receiveMany(p.sock[1]);}catch(const std::bad_alloc&){threw=true;}failNew=-1;assert(threw&&receives==0);q.receiveMany(p.sock[1]);auto m=q.pop();assert(m&&validateCallEnvelope(*m)==Error::None);}closed();
    reset();{MessageQueue q;p.send(&c,sizeof(c));p.send(&c,sizeof(c));failAfterReceive=true;bool threw=false;try{q.receiveMany(p.sock[1]);}catch(const std::bad_alloc&){threw=true;}failNew=-1;assert(threw&&results==2&&seenCount==2&&q.empty());}closed();p.alive();puts("allocation: before_receive_no_syscall_after_receive_all_inventory_propagation pass");
}
struct Synthetic {
    alignas(cmsghdr) unsigned char control[128]{};
    std::array<unsigned char,512> data{};
    CallEnvelopeView view{};
    Synthetic(){auto h=reinterpret_cast<cmsghdr*>(control);h->cmsg_level=SOL_SOCKET;h->cmsg_type=SCM_CREDENTIALS;h->cmsg_len=CMSG_LEN(sizeof(ucred));ucred c{123,456,789};memcpy(CMSG_DATA(h),&c,sizeof(c));view={data.data(),sizeof(dserver_rpc_callhdr_t),control,CMSG_SPACE(sizeof(c)),sizeof(control),1,0};}
    void header(uint32_t n){dserver_rpc_callhdr_t h{static_cast<dserver_callnum_t>(n),1,2,dserver_rpc_architecture_x86_64};memcpy(data.data(),&h,sizeof(h));}
};
static void syntheticBoundaries(){
    unsigned cases=0;
#define CALL_CASE(name, klass) {Synthetic s;s.header(dserver_callnum_##name);s.view.size=sizeof(dserver_rpc_call_##name##_t);assert(validateCallEnvelopeView(s.view)==Error::None);++cases;s.view.size--;assert(validateCallEnvelopeView(s.view)!=Error::None);s.view.size+=2;assert(validateCallEnvelopeView(s.view)==Error::None);}
    DSERVER_CONSTRUCT_CASES
#undef CALL_CASE
    Synthetic s;s.header(dserver_callnum_checkout);s.view.size=sizeof(dserver_rpc_call_checkout_t);
    auto original=s.view;
    for(size_t n=0;n<sizeof(dserver_rpc_callhdr_t);n++){s.view.size=n;assert(validateCallEnvelopeView(s.view)==Error::Header);}s.view=original;
    for(auto flag:{MSG_TRUNC,MSG_CTRUNC}){s.view.flags=flag;assert(validateCallEnvelopeView(s.view)==Error::Truncated);}s.view=original;
    s.view.controlLength=0;assert(validateCallEnvelopeView(s.view)==Error::Credentials);s.view=original;
    s.view.controlLength=sizeof(s.control)+1;assert(validateCallEnvelopeView(s.view)==Error::Credentials);s.view=original;
    auto h=reinterpret_cast<cmsghdr*>(s.control);size_t len=h->cmsg_len;h->cmsg_len=len-1;assert(validateCallEnvelopeView(s.view)==Error::Credentials);h->cmsg_len=len;
    memcpy(s.control+CMSG_SPACE(sizeof(ucred)),s.control,CMSG_SPACE(sizeof(ucred)));s.view.controlLength*=2;assert(validateCallEnvelopeView(s.view)==Error::Credentials);s.view=original;
    ucred c{0,456,789};memcpy(CMSG_DATA(h),&c,sizeof(c));assert(validateCallEnvelopeView(s.view)==Error::Credentials);c.pid=123;memcpy(CMSG_DATA(h),&c,sizeof(c));
    auto set=[&](size_t offset,uint32_t value){memcpy(s.data.data()+offset,&value,sizeof(value));};
    for(uint32_t arch:{0u,5u,0xffffffffu}){set(offsetof(dserver_rpc_callhdr_t,architecture),arch);assert(validateCallEnvelopeView(s.view)==Error::Architecture);}
    for(uint32_t arch=1;arch<=4;arch++){set(offsetof(dserver_rpc_callhdr_t,architecture),arch);assert(validateCallEnvelopeView(s.view)==Error::None);}
    for(auto offset:{offsetof(dserver_rpc_callhdr_t,pid),offsetof(dserver_rpc_callhdr_t,tid)}){for(uint32_t v:{0u,0xffffffffu}){set(offset,v);assert(validateCallEnvelopeView(s.view)==Error::NamespaceIdentity);}set(offset,1);}
    set(offsetof(dserver_rpc_callhdr_t,number),0xffffffffu);assert(validateCallEnvelopeView(s.view)==Error::Number);
    // Synthetic controls remain nonowning, even with integers naming live FDs.
    int fds[2];assert(pipe2(fds,O_CLOEXEC)==0);Synthetic raw;raw.header(dserver_callnum_checkout);raw.view.size=sizeof(dserver_rpc_call_checkout_t);auto r=reinterpret_cast<cmsghdr*>(raw.control+CMSG_SPACE(sizeof(ucred)));r->cmsg_level=SOL_SOCKET;r->cmsg_type=SCM_RIGHTS;r->cmsg_len=CMSG_LEN(sizeof(int));memcpy(CMSG_DATA(r),&fds[0],sizeof(int));raw.view.controlLength+=CMSG_SPACE(sizeof(int));assert(validateCallEnvelopeView(raw.view)==Error::None);r->cmsg_len=0;assert(validateCallEnvelopeView(raw.view)==Error::Credentials);assert(fcntl(fds[0],F_GETFD)>=0);__real_close(fds[0]);__real_close(fds[1]);
    printf("synthetic: %u generated_body_boundaries trailing_bytes architecture_namespace_credentials_nonownership pass\n",cases);
}
static void specialBoundaries(){
    Synthetic s;auto c=checkin();memcpy(s.data.data(),&c,sizeof(c));s.view.size=sizeof(c);
    for(int index:{-2,1,2}){memcpy(s.data.data()+offsetof(dserver_rpc_call_checkin_t,body)+offsetof(dserver_call_checkin_t,lifetime_listener_pipe),&index,sizeof(index));assert(validateCallEnvelopeView(s.view)==Error::DescriptorIndex);}
    c.body.lifetime_listener_pipe=0;memcpy(s.data.data(),&c,sizeof(c));assert(validateCallEnvelopeView(s.view)==Error::None);s.view.descriptorCount=0;assert(validateCallEnvelopeView(s.view)==Error::DescriptorIndex);c.body.lifetime_listener_pipe=-1;memcpy(s.data.data(),&c,sizeof(c));assert(validateCallEnvelopeView(s.view)==Error::None);
    s.data[offsetof(dserver_rpc_call_checkin_t,body)+offsetof(dserver_call_checkin_t,is_fork)]=2;assert(validateCallEnvelopeView(s.view)==Error::Body);
    s.header(dserver_callnum_push_reply);s.view.size=sizeof(dserver_rpc_call_push_reply_t);assert(validateCallEnvelopeView(s.view)==Error::DescriptorIndex);s.view.descriptorCount=1;assert(validateCallEnvelopeView(s.view)==Error::None);s.view.size--;assert(validateCallEnvelopeView(s.view)==Error::Body);
    for(uint32_t sub=1;sub<=4;sub++){s.header(dserver_callnum_s2c);memcpy(s.data.data()+offsetof(dserver_s2c_replyhdr_t,s2c_number),&sub,sizeof(sub));s.view.size=sub==1?sizeof(dserver_s2c_reply_mmap_t):sizeof(dserver_s2c_reply_munmap_t);assert(validateCallEnvelopeView(s.view)==Error::None);s.view.size--;assert(validateCallEnvelopeView(s.view)==Error::ReplyEnvelope);s.view.size+=2;assert(validateCallEnvelopeView(s.view)==Error::ReplyEnvelope);}
    uint32_t bad=5;memcpy(s.data.data()+offsetof(dserver_s2c_replyhdr_t,s2c_number),&bad,sizeof(bad));assert(validateCallEnvelopeView(s.view)==Error::ReplyEnvelope);
    Message outbound;assert(validateCallEnvelope(outbound)==Error::NotReceived);
    puts("special: checkin_bool_index push_sync_right s2c_sizes_and_subtypes outbound_refusal pass");
}
int main(){syntheticBoundaries();specialBoundaries();realSequences();realCredentialAndHeaderRejection();currentOwnership();allocationFailures();closed();puts("PASS local envelope controls; full Call lifecycle and provider execution not exercised");}
