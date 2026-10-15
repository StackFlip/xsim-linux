// Standalone host-only ownership controls. No Darling, fork or exec.
#include <darlingserver/message.hpp>
#include <darlingserver/received-rights.hpp>
#include <cassert>
#include <cerrno>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <sys/stat.h>
#include <new>
#include <cstdio>
#include <unistd.h>
#include <array>
#include <algorithm>
#include <stdexcept>
using namespace DarlingServer;

static long failNew = -1, failMalloc = -1, afterReceiveNew = -1;
static bool allocationFails(long& n) { if (n < 0) return false; if (n-- == 0) { n=-1; return true; } return false; }
void* operator new(size_t n) { if (allocationFails(failNew)) throw std::bad_alloc(); if (void* p=std::malloc(n?n:1)) return p; throw std::bad_alloc(); }
void* operator new[](size_t n) { return ::operator new(n); }
void operator delete(void* p) noexcept { std::free(p); }
void operator delete[](void* p) noexcept { std::free(p); }
void operator delete(void* p,size_t) noexcept { std::free(p); }
void operator delete[](void* p,size_t) noexcept { std::free(p); }
extern "C" void* __real_malloc(size_t);
extern "C" void* __wrap_malloc(size_t n) { if (allocationFails(failMalloc)) {errno=ENOMEM;return nullptr;}return __real_malloc(n); }
struct Seen { int fd=-1; unsigned closes=0; };
static Seen seen[512];
static size_t seenCount=0;
static int recvCalls=0, receivedMessages=0, rightsHeaders=0, truncated=0;
static int lastRet=0;
extern "C" int __real_close(int);
extern "C" int __wrap_close(int fd) {
    for (size_t i=0;i<seenCount;i++) if (seen[i].fd==fd) ++seen[i].closes;
    return __real_close(fd);
}
extern "C" int __real_recvmmsg(int,mmsghdr*,unsigned,int,timespec*);
extern "C" int __wrap_recvmmsg(int fd,mmsghdr* messages,unsigned count,int flags,timespec* timeout) {
    ++recvCalls;
    int result=__real_recvmmsg(fd,messages,count,flags,timeout);
    lastRet=result;
    // Read-only evidence from actual kernel results, never a synthetic receive.
    for (int i=0;i<result;i++) {
        ++receivedMessages;
        if(messages[i].msg_hdr.msg_flags&MSG_CTRUNC) ++truncated;
        for(auto h=CMSG_FIRSTHDR(&messages[i].msg_hdr);h;h=CMSG_NXTHDR(&messages[i].msg_hdr,h)) {
            if(h->cmsg_level!=SOL_SOCKET||h->cmsg_type!=SCM_RIGHTS) continue;
            ++rightsHeaders;
            size_t n=(h->cmsg_len-CMSG_LEN(0))/sizeof(int);
            for(size_t j=0;j<n;j++) {
                assert(seenCount<std::size(seen));
                int value;memcpy(&value,CMSG_DATA(h)+j*sizeof(int),sizeof(value));
                assert(value>=0 && value<1024 && fcntl(value,F_GETFD)&FD_CLOEXEC);
                seen[seenCount++]={value,0};
            }
        }
    }
    if(result>0 && afterReceiveNew>=0) {failNew=afterReceiveNew;afterReceiveNew=-1;}
    return result;
}
static int fdCount(){int n=0;for(int i=0;i<1024;i++)if(fcntl(i,F_GETFD)>=0)++n;return n;}
static void resetEvidence(){
    for(size_t i=0;i<seenCount;i++)assert(seen[i].closes==1);
    seenCount=0;recvCalls=receivedMessages=rightsHeaders=truncated=0;lastRet=0;
    failNew=failMalloc=afterReceiveNew=-1;
}
static void allClosed(){for(size_t i=0;i<seenCount;i++){assert(seen[i].closes==1);assert(fcntl(seen[i].fd,F_GETFD)==-1&&errno==EBADF);}}
struct Pair {
    int s[2],p[2];
    Pair(){assert(socketpair(AF_UNIX,SOCK_DGRAM|SOCK_CLOEXEC,0,s)==0);assert(pipe2(p,O_CLOEXEC)==0);int yes=1;assert(setsockopt(s[1],SOL_SOCKET,SO_PASSCRED,&yes,sizeof(yes))==0);}
    ~Pair(){for(int f:s)__real_close(f);for(int f:p)__real_close(f);}
    void send(unsigned rights=1,bool separate=false,size_t bytes=1){
        alignas(cmsghdr) unsigned char control[512]{};
        char data[300]{};assert(bytes<=sizeof(data));iovec io{data,bytes};msghdr m{};m.msg_iov=&io;m.msg_iovlen=1;
        if(rights){
            m.msg_control=control;
            if(separate){assert(rights==2);m.msg_controllen=2*CMSG_SPACE(sizeof(int));for(unsigned i=0;i<2;i++){auto h=reinterpret_cast<cmsghdr*>(control+i*CMSG_SPACE(sizeof(int)));h->cmsg_level=SOL_SOCKET;h->cmsg_type=SCM_RIGHTS;h->cmsg_len=CMSG_LEN(sizeof(int));memcpy(CMSG_DATA(h),&p[0],sizeof(int));}}
            else{m.msg_controllen=CMSG_SPACE(rights*sizeof(int));assert(m.msg_controllen<=sizeof(control));auto h=CMSG_FIRSTHDR(&m);h->cmsg_level=SOL_SOCKET;h->cmsg_type=SCM_RIGHTS;h->cmsg_len=CMSG_LEN(rights*sizeof(int));for(unsigned i=0;i<rights;i++)memcpy(CMSG_DATA(h)+i*sizeof(int),&p[0],sizeof(int));}
        }
        assert(sendmsg(s[0],&m,MSG_NOSIGNAL)==static_cast<ssize_t>(bytes));
    }
    void senderAlive(){assert(fcntl(p[0],F_GETFD)>=0&&fcntl(p[1],F_GETFD)>=0);}
};
static void ordinary(){
    resetEvidence();Pair f;int before=fdCount();
    {
        MessageQueue q;f.send(2,true);assert(!q.receiveMany(f.s[1]));
        auto a=q.pop();assert(a&&q.empty());auto ids=a->descriptors();assert(ids.size()==2&&ids[0]!=ids[1]);
        struct stat original{},received{};assert(fstat(f.p[0],&original)==0);for(int id:ids){assert(fstat(id,&received)==0&&received.st_ino==original.st_ino&&received.st_dev==original.st_dev);}
        char value='q',readback=0;assert(write(f.p[1],&value,1)==1&&read(ids[0],&readback,1)==1&&readback==value);
        ucred cred{};assert(a->copyCredentialsOut(cred)&&cred.pid==getpid()&&cred.uid==getuid()&&cred.gid==getgid());
        Message b(std::move(*a));a.reset();assert(b.descriptors()==ids);
        auto* self=&b;b=std::move(*self);assert(b.descriptors()==ids);
        int take=b.extractDescriptorAtIndex(0);assert(take==ids[0]);assert(b.extractDescriptor(take)==-1);assert(b.extractDescriptor(-1)==-1);assert(b.extractDescriptorAtIndex(5)==-1);
        assert(close(take)==0);f.senderAlive();
        int spare=dup(f.p[0]);assert(spare>=0);
        bool refused=false;try{b.pushDescriptor(spare);}catch(const std::logic_error&){refused=true;}assert(refused&&fcntl(spare,F_GETFD)>=0);__real_close(spare);
        refused=false;try{b.replaceDescriptors({f.p[0]});}catch(const std::logic_error&){refused=true;}assert(refused);
        // Raw mutation cannot reclaim extracted FDs or corrupt inventory cleanup.
        auto h=static_cast<cmsghdr*>(b.rawHeader().msg_control);h->cmsg_len=0;
        ucred untouched{123,456,789};assert(!b.copyCredentialsOut(untouched)&&untouched.pid==123&&untouched.uid==456);
    }
    allClosed();f.senderAlive();assert(fdCount()==before);
    printf("ordinary: distinct_rights=%zu kernel_rights_headers=%d credentials=actual move_extract_raw_mutation=pass\n",seenCount,rightsHeaders);
}
static void moveAssignment(){
    resetEvidence();Pair f;int before=fdCount();
    {MessageQueue q;f.send();f.send();q.receiveMany(f.s[1]);auto a=q.pop(),b=q.pop();assert(a&&b);int old=a->descriptors()[0],keep=b->descriptors()[0];*a=std::move(*b);b.reset();assert(fcntl(old,F_GETFD)==-1&&a->descriptors()[0]==keep);}
    allClosed();assert(fdCount()==before);puts("move_assignment: occupied_owner_closed_once=pass");
}
static void transfer(){
    resetEvidence();Pair f;int before=fdCount();
    {MessageQueue q;f.send(2);q.receiveMany(f.s[1]);auto a=q.pop();assert(a);
     failNew=0;bool failed=false;try{Message out(1024,0);}catch(const std::bad_alloc&){failed=true;}assert(failed&&a->descriptors().size()==2);
     Message out(1,0);auto ids=a->descriptors();failMalloc=0;failed=false;try{out.replaceDescriptors(ids);}catch(const std::bad_alloc&){failed=true;}assert(failed&&out.descriptors().empty()&&a->descriptors()==ids);
     out.replaceDescriptors(ids);failNew=0;failMalloc=0;a->replaceDescriptors({});assert(failNew==0&&failMalloc==0);failNew=failMalloc=-1;
     assert(a->descriptors().empty());a.reset();for(int n:ids)assert(fcntl(n,F_GETFD)>=0);
     // The outbound object owns and closes the original transferred numbers.
    }
    allClosed();f.senderAlive();assert(fdCount()==before);puts("transfer: failed_construction_failed_outbound_adoption_successful_nonthrowing_relinquish=pass");
}
static void syncPipeOnlyTransfer(){
    resetEvidence();Pair f;int before=fdCount();int caller=-1;
    {
        MessageQueue q;f.send();q.receiveMany(f.s[1]);auto request=q.pop();assert(request);
        assert(request->descriptors().size()==1);
        caller=request->extractDescriptorAtIndex(request->descriptors().size()-1);
        assert(caller>=0&&request->descriptors().empty());
        Message reply(1,0);
        reply.replaceDescriptors(request->descriptors());
        failNew=0;failMalloc=0;request->replaceDescriptors({});
        assert(failNew==0&&failMalloc==0);failNew=failMalloc=-1;
        assert(reply.descriptors().empty()&&request->descriptors().empty());
        assert(fcntl(caller,F_GETFD)>=0&&seenCount==1&&seen[0].closes==0);
        // Header removal still occurs for preallocated empty outbound slots.
        Message reserved(1,1);reserved.replaceDescriptors({});assert(reserved.descriptors().empty());
    }
    assert(fcntl(caller,F_GETFD)>=0&&seen[0].closes==0);
    char value='s',readback=0;assert(write(f.p[1],&value,1)==1&&read(caller,&readback,1)==1&&readback==value);
    assert(close(caller)==0);allClosed();f.senderAlive();assert(fdCount()==before);
    puts("sync_pipe_only: empty_outbound_adopt_received_relinquish_caller_one_close=pass");
}
static void outboundSend(){
    resetEvidence();Pair f;int before=fdCount();
    {MessageQueue send,receive;Message out(1,1);int copy=dup(f.p[0]);assert(copy>=0);out.pushDescriptor(copy);send.push(std::move(out));assert(send.sendMany(f.s[0]));assert(send.empty()&&fcntl(copy,F_GETFD)==-1);receive.receiveMany(f.s[1]);auto a=receive.pop();assert(a&&a->descriptors().size()==1);f.senderAlive();}
    allClosed();assert(fdCount()==before);puts("outbound: source_copy_transfer_send_close=pass");
}
static void receivedSendRefusal(){
    resetEvidence();Pair f;int before=fdCount();
    {MessageQueue q,send;f.send();q.receiveMany(f.s[1]);auto a=q.pop();assert(a);int fd=a->descriptors()[0];send.push(std::move(*a));a.reset();bool refused=false;try{send.sendMany(f.s[0]);}catch(const std::logic_error&){refused=true;}assert(refused&&!send.empty()&&fcntl(fd,F_GETFD)>=0);}
    allClosed();f.senderAlive();assert(fdCount()==before);puts("received_send: refuses_raw_retransmission_preserves_owner=pass");
}
static void controlAllocationFailure(){
    resetEvidence();Pair f;int before=fdCount();MessageQueue q;f.send();
    failMalloc=1;bool failed=false;try{q.receiveMany(f.s[1]);}catch(const std::bad_alloc&){failed=true;}assert(failed&&recvCalls==0&&seenCount==0&&q.empty());failMalloc=-1;
    {q.receiveMany(f.s[1]);auto a=q.pop();assert(a&&a->descriptors().size()==1);}
    allClosed();assert(fdCount()==before);puts("pre_receive: control_malloc_failure_no_syscall=pass");
}
static void preReceiveFailure(long allocationIndex){
    resetEvidence();Pair f;int before=fdCount();
    MessageQueue q;f.send();
    // 16 Message data buffers allocate first; then each inventory allocates.
    // Test each Message/inventory allocation before any receive syscall.
    failNew=allocationIndex;bool failed=false;try{q.receiveMany(f.s[1]);}catch(const std::bad_alloc&){failed=true;}
    assert(failed&&recvCalls==0&&seenCount==0&&q.empty());failNew=-1;
    {assert(!q.receiveMany(f.s[1]));auto a=q.pop();assert(a&&a->descriptors().size()==1);}
    allClosed();assert(fdCount()==before);printf("pre_receive: allocation_index=%ld no_syscall_message_retained=pass\n",allocationIndex);
}
static void batchFailure(long failAt){
    resetEvidence();Pair f;int before=fdCount();size_t queued=0;
    {MessageQueue q;for(int i=0;i<4;i++)f.send();afterReceiveNew=failAt;bool failed=false;
     try{q.receiveMany(f.s[1]);}catch(const std::bad_alloc&){failed=true;}failNew=-1;
     assert(failed&&receivedMessages==4&&seenCount==4);
     for(auto a=q.pop();a;a=q.pop()) {++queued;assert(a->descriptors().size()==1);}
    }
    allClosed();f.senderAlive();assert(fdCount()==before);
    printf("post_receive: allocation_index=%ld actual_batch=4 queued_before_failure=%zu all_rights_closed_once=pass\n",failAt,queued);
}
static void truncation(bool payload){
    resetEvidence();Pair f;int before=fdCount();
    {MessageQueue q;f.send(payload?1:16,false,payload?300:1);f.send();bool refused=false;try{q.receiveMany(f.s[1]);}catch(const std::runtime_error&){refused=true;}
     assert(refused&&q.empty()&&receivedMessages==2&&seenCount>=2);if(!payload)assert(truncated==1&&seenCount<17);
    }
    allClosed();f.senderAlive();assert(fdCount()==before);
    printf("truncation: kind=%s actual_delivered_rights=%zu all_batch_results_owned=pass\n",payload?"payload":"control",seenCount);
}
static void synthetic(){
    resetEvidence();Pair f;int before=fdCount();
    alignas(cmsghdr) unsigned char bytes[CMSG_SPACE(sizeof(int))]{};
    auto h=reinterpret_cast<cmsghdr*>(bytes);h->cmsg_level=SOL_SOCKET;h->cmsg_type=SCM_RIGHTS;h->cmsg_len=CMSG_LEN(sizeof(int));memcpy(CMSG_DATA(h),&f.p[0],sizeof(int));
    assert(RawControlView(bytes,sizeof(bytes),sizeof(bytes)).valid());
    assert(!RawControlView(bytes,sizeof(bytes)+1,sizeof(bytes)).valid());
    assert(!RawControlView(bytes,sizeof(cmsghdr)-1,sizeof(bytes)).valid());
    h->cmsg_len=0;assert(!RawControlView(bytes,sizeof(bytes),sizeof(bytes)).valid());
    h->cmsg_len=CMSG_LEN(sizeof(int))-1;assert(!RawControlView(bytes,sizeof(bytes),sizeof(bytes)).valid());
    h->cmsg_len=~size_t(0);assert(!RawControlView(bytes,sizeof(bytes),sizeof(bytes)).valid());
    assert(RawControlView(nullptr,0,0).valid());assert(!RawControlView(nullptr,1,1).valid());
    assert(seenCount==0&&recvCalls==0);f.senderAlive();assert(fdCount()==before);puts("synthetic: bounded_nonowning_malformed_views_no_close=pass");
}
static void empty(){
    resetEvidence();Pair f;int before=fdCount();{MessageQueue q;assert(!q.receiveMany(f.s[1])&&q.empty());f.send(0);assert(!q.receiveMany(f.s[1]));auto a=q.pop();assert(a&&a->descriptors().empty());}
    allClosed();assert(fdCount()==before);puts("empty: no_rights_eagain=pass");
}
int main(){ordinary();moveAssignment();transfer();syncPipeOnlyTransfer();outboundSend();receivedSendRefusal();controlAllocationFailure();for(long i=0;i<32;i++)preReceiveFailure(i);batchFailure(0);batchFailure(1);truncation(false);truncation(true);synthetic();empty();puts("all_controls=pass runtime_apple_files_modified=false darling_executed=false");}
