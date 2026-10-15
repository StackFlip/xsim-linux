#include "policy_admission_stubs.hpp"
#include <darlingserver/policy-target.hpp>
#include <cassert>
#include <limits>
#include <poll.h>
using namespace DarlingServer;
using Result=PolicyAdmission::Result;
using State=PolicyAdmission::State;
bool inKernel=false, alive=true;
std::vector<std::function<void()>> Thread::cleanup;
void dtape_task_retain(dtape_task_t* p){++p->refs;}
void dtape_thread_retain(dtape_thread_t* p){++p->refs;}
void dtape_task_release(dtape_task_t* p){assert(inKernel);--p->refs;}
void dtape_thread_release(dtape_thread_t* p){assert(inKernel);--p->refs;}
uint64_t dtape_task_policy_generation(dtape_task_t* p){return p->generation;}
void dtape_thread_policy_invalidate(dtape_thread_t* p){++p->epoch;p->cache=false;}
extern "C" int poll(pollfd* fd,nfds_t count,int timeout) {
    assert(count==1 && fd->fd==55 && fd->events==POLLIN && timeout==0);
    return alive?0:1;
}
std::shared_ptr<RetainedPolicyTarget> Process::capture(std::shared_ptr<Process> p,
        std::shared_ptr<Thread> t,std::shared_ptr<PolicyAdmission> domain) {
    return RetainedPolicyTarget::capture(std::move(p),std::move(t),std::move(domain));
}
namespace DarlingServer {
struct PolicyAdmissionFixture { static void exhaust(PolicyAdmission& a){a._last=std::numeric_limits<uint64_t>::max();} };
}
void drain(){inKernel=true;for(auto& f:Thread::cleanup)f();Thread::cleanup.clear();inKernel=false;}
int main(){
    dtape_task task, replacement;dtape_thread thread, replacementThread;
    auto process=std::make_shared<Process>();process->_dtapeTask=&task;
    auto owner=std::make_shared<Thread>();owner->_process=process;owner->_dtapeThread=&thread;
    auto domain=std::make_shared<PolicyAdmission>();auto foreign=std::make_shared<PolicyAdmission>();
    owner->_tid=101;assert(!Process::capture(process,owner,domain));owner->_tid=100;
    auto fd=process->_policyLifetime;process->_policyLifetime.reset();assert(!Process::capture(process,owner,domain));process->_policyLifetime=fd;
    process->_eid=EternalIDInvalid;assert(!Process::capture(process,owner,domain));
    assert(task.refs==1 && thread.refs==1 && Thread::cleanup.empty());process->_eid=1;
    owner->_eid=EternalIDInvalid;assert(!Process::capture(process,owner,domain));
    assert(task.refs==1 && thread.refs==1 && Thread::cleanup.empty());owner->_eid=2;
    auto target=Process::capture(process,owner,domain);assert(target && task.refs==2 && thread.refs==2);
    ++task.generation;assert(!target->current());--task.generation;
    ++owner->_eid;assert(!target->current());--owner->_eid;
    process->_eid=EternalIDInvalid;assert(!target->current());process->_eid=1;
    owner->_eid=EternalIDInvalid;assert(!target->current());owner->_eid=2;
    assert(task.refs==2 && thread.refs==2 && Thread::cleanup.empty());
    process->_pendingReplacement=true;assert(!target->current());process->_pendingReplacement=false;
    std::unique_ptr<PolicyAdmission::Observation> a,b;
    assert(foreign->observe(target,a)==Result::Invalid && !a);
    assert(domain->observe(target,a)==Result::Success);
    assert(domain->observe(target,b)==Result::Busy && !b);
    assert(domain->finish(*a)==Result::Busy);
    assert(foreign->end(*a)==Result::Invalid);
    assert(domain->end(*a)==Result::Success);
    assert(domain->end(*a)==Result::Invalid);
    target.reset();assert(task.refs==2 && thread.refs==2 && a->target());
    uint64_t attempt=thread.epoch;thread.cache=true; // publication wins first
    std::unique_ptr<PolicyAdmission::Mutation> mutation,other;
    assert(domain->mutate({},mutation)==Result::Success && a->cancelled() && !thread.cache);
    assert(thread.epoch!=attempt && domain->state()==State::Mutating);
    assert(domain->mutate({},other)==Result::Busy && !other);
    assert(domain->observe(a->target(),b)==Result::Busy && !b);
    assert(domain->end(*a)==Result::Invalid); // already ended; cannot release mutation
    assert(foreign->complete(*mutation)==Result::Invalid);
    assert(domain->complete(*mutation)==Result::Success);
    assert(domain->complete(*mutation)==Result::Stale);
    // Mutation wins first: old post-end publication must see its old epoch fail.
    assert(attempt!=thread.epoch);
    assert(domain->observe(a->target(),b)==Result::Success && b->cookie()>a->cookie());
    assert(domain->end(*b)==Result::Success);thread.cache=true;
    assert(domain->finish(*a)==Result::Success && !a->target());
    assert(domain->finish(*a)==Result::Invalid && thread.cache); // old cleanup cannot clear B
    assert(task.refs==2 && thread.refs==2);
    // Simulate Process replacement while B still retains exact old dtape objects.
    assert(domain->mutate({},other)==Result::Success && b->cancelled() && !thread.cache);
    process->_dtapeTask=&replacement;owner->_dtapeThread=&replacementThread;
    assert(!b->target()->current() && task.refs==2 && thread.refs==2);
    assert(domain->finish(*b)==Result::Success);
    assert(task.refs==2); // mutator still retains old binding until complete
    assert(domain->complete(*other)==Result::Success);
    assert(task.refs==2 && Thread::cleanup.size()==1);drain();assert(task.refs==1 && thread.refs==1);
    auto fresh=Process::capture(process,owner,domain);assert(fresh);
    alive=false;std::unique_ptr<PolicyAdmission::Observation> c;assert(domain->observe(fresh,c)==Result::Stale && !c);alive=true;
    assert(domain->observe(fresh,c)==Result::Success);
    assert(domain->mutate({},other)==Result::Success && c->cancelled());
    other.reset();assert(domain->state()==State::Retired);
    assert(domain->end(*c)==Result::Stale);assert(domain->finish(*c)==Result::Success);
    fresh.reset();drain();assert(replacement.refs==1 && replacementThread.refs==1);
    auto exhausted=std::make_shared<PolicyAdmission>();PolicyAdmissionFixture::exhaust(*exhausted);
    auto exhaustedTarget=Process::capture(process,owner,exhausted);assert(exhaustedTarget);
    auto previous=c.get();assert(exhausted->observe(exhaustedTarget,c)==Result::Exhausted && c.get()==previous);
    assert(exhausted->mutate({},other)==Result::Exhausted);
    exhaustedTarget.reset();drain();assert(replacement.refs==1 && replacementThread.refs==1);
    // Mutation during the final current() check must prevent an observation
    // result from escaping, even though it already reserved a cookie.
    struct Interleaved final : PolicyTarget {
        std::shared_ptr<PolicyAdmission> owner;
        mutable unsigned checks=0;
        mutable std::unique_ptr<PolicyAdmission::Mutation> mutation;
        bool invalidated=false;
        explicit Interleaved(std::shared_ptr<PolicyAdmission> d):owner(std::move(d)){}
        const PolicyAdmission* domain()const noexcept override{return owner.get();}
        bool current()const override {
            if(++checks==2)assert(owner->mutate({},mutation)==Result::Success);
            return true;
        }
        void invalidate()noexcept override{invalidated=true;}
    };
    auto interleavedDomain=std::make_shared<PolicyAdmission>();
    auto interleaved=std::make_shared<Interleaved>(interleavedDomain);
    std::unique_ptr<PolicyAdmission::Observation> refused;
    assert(interleavedDomain->observe(interleaved,refused)==Result::Stale && !refused);
    assert(interleaved->invalidated && interleavedDomain->state()==State::Mutating);
    assert(interleavedDomain->complete(*interleaved->mutation)==Result::Success);
    interleaved->mutation.reset();
    assert(!task.effects && !replacement.effects);
}
