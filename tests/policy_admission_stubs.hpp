#ifndef POLICY_ADMISSION_STUBS_HPP
#define POLICY_ADMISSION_STUBS_HPP
#include <cstdint>
#include <functional>
#include <memory>
#include <shared_mutex>
#include <vector>
struct dtape_task { int refs=1; uint64_t generation=7; unsigned effects=0; };
struct dtape_thread { int refs=1; uint64_t epoch=0; bool cache=false; };
using dtape_task_t=dtape_task;
using dtape_thread_t=dtape_thread;
void dtape_task_retain(dtape_task_t*);
void dtape_task_release(dtape_task_t*);
void dtape_thread_retain(dtape_thread_t*);
void dtape_thread_release(dtape_thread_t*);
uint64_t dtape_task_policy_generation(dtape_task_t*);
void dtape_thread_policy_invalidate(dtape_thread_t*);
namespace DarlingServer {
static constexpr uint64_t EternalIDInvalid=UINT64_MAX;
class PolicyAdmission;
class RetainedPolicyTarget;
class Thread;
class FD { int _value; public: explicit FD(int value):_value(value){} int fd()const{return _value;} };
class Process {
public:
    mutable std::shared_mutex _rwlock;
    bool _dead=false, _pendingReplacement=false;
    int _pid=100;
    uint64_t _eid=1;
    std::shared_ptr<FD> _policyLifetime=std::make_shared<FD>(55);
    dtape_task_t* _dtapeTask=nullptr;
    static std::shared_ptr<RetainedPolicyTarget> capture(std::shared_ptr<Process>,std::shared_ptr<Thread>,std::shared_ptr<PolicyAdmission>);
};
class Thread {
public:
    mutable std::shared_mutex _rwlock;
    bool _dead=false;
    int _tid=100;
    uint64_t _eid=2;
    std::shared_ptr<Process> _process;
    dtape_thread_t* _dtapeThread=nullptr;
    static std::vector<std::function<void()>> cleanup;
    static void kernelAsync(std::function<void()> callback) { cleanup.push_back(std::move(callback)); }
};
}
#endif
