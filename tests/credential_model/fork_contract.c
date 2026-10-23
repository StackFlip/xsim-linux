/* Host model, not live-container evidence. Uses the production adapter and
 * task helpers with IPC, Process registration and raw fork stand-ins. */
#include <darlingserver/duct-tape.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <sys/wait.h>
#include "model_env.h"
extern long xsim_sys_settid(uint32_t,uint32_t),xsim_sys_getuid(void);
extern int dtape_task_credential_fork_bind(dtape_task_t*,dtape_thread_t*,dtape_task_t*,uint64_t,uint64_t);
static int checks,failures;
/* Reproduce the checked Darling dispatcher's displaced syscall stack. */
__asm__(".text\n.globl model_unaligned_fork\nmodel_unaligned_fork:\ncall xsim_credential_sys_fork\nret\n");
extern long model_unaligned_fork(void);
#define CHECK(name,condition) do {int ok=!!(condition);checks++;failures+=!ok;printf("fork_contract name=%s pass=%d\n",name,ok);} while(0)
static long op(dtape_task_t* task,dtape_thread_t* thread,unsigned operation,uint64_t address) {
    model_use(task,thread,thread->xnu_thread.thread_id);
    int32_t result=0;uint32_t value=0;
    int kr=xsim_thread_credentials(&task->xnu_task,operation,0,0,address,0,&result,&value);
    return kr?-5:result;
}
static unsigned used(dtape_task_t* task) {
    unsigned n=0;for(unsigned i=0;i<XSIM_CREDENTIAL_SLOTS;i++)n+=task->credential_state.forks[i].used!=0;return n;
}
static void child(dtape_task_t* out,dtape_thread_t* thread,int pid,dtape_task_t* parent) {
    model_task_create_child(out,pid,parent);model_thread_init(thread,out,pid);
}
int main(void) {
    struct xsim_credentials root={0};root.gmuid=0xffffff9bu;
    dtape_task_t parent;dtape_thread_t caller,sibling;
    model_task_init(&parent,100,&root);model_thread_init(&caller,&parent,100);model_thread_init(&sibling,&parent,101);
    model_use(&parent,&caller,100);model_now=1000000000ull;
    CHECK("override_setup",xsim_sys_settid(1001,1002)==0);
    uint64_t tokens[XSIM_CREDENTIAL_SLOTS];
    for(unsigned i=0;i<XSIM_CREDENTIAL_SLOTS;i++)CHECK("prepare_slot",op(&parent,&caller,XSIM_FORK_PREPARE,(uintptr_t)&tokens[i])==0&&tokens[i]);
    uint64_t extra=0;
    CHECK("actual_capacity_eagain",op(&parent,&caller,XSIM_FORK_PREPARE,(uintptr_t)&extra)==-35);
    int raw_before=model_raw_forks;
    CHECK("adapter_pressure_no_raw_fork",xsim_credential_sys_fork()==-35&&model_raw_forks==raw_before&&xsim_sys_getuid()==1001);
    for(unsigned i=0;i<XSIM_CREDENTIAL_SLOTS;i++)CHECK("retire_slot",op(&parent,&caller,XSIM_FORK_RETIRE,tokens[i])==0);
    CHECK("retire_releases_all",used(&parent)==0);
    model_transport_fail=1;
    CHECK("prepare_transport_no_raw_fork",xsim_credential_sys_fork()==-5&&model_raw_forks==raw_before);
    model_transport_fail=0;
    CHECK("transport_parent_identity",xsim_sys_getuid()==1001);
    model_raw_failure=-12;
    CHECK("raw_failure_retired",xsim_credential_sys_fork()==-12&&used(&parent)==0);
    model_raw_failure=0;
    long aligned_child=model_unaligned_fork();
    if(!aligned_child){model_mark_child_continued();_exit(xsim_sys_getuid()==1001?0:91);}
    int aligned_status=-1;
    CHECK("darling_displaced_stack",aligned_child>0&&waitpid(aligned_child,&aligned_status,0)==aligned_child&&aligned_status==0&&used(&parent)==0);
    /* Consume more than twice the actual slot count, without advancing model
     * time. A real Linux child must see the caller credential before returning. */
    for(unsigned i=0;i<XSIM_CREDENTIAL_SLOTS*2+1;i++) {
        long pid=xsim_credential_sys_fork();
        if(!pid){model_mark_child_continued();_exit(xsim_sys_getuid()==1001?0:90);}
        int status=-1;int waited=pid>0?waitpid(pid,&status,0):-1;
        CHECK("successful_fork_consumes",pid>0&&waited==pid&&status==0&&used(&parent)==0&&model_child_continued());
    }
    model_bind_failure=-1;
    CHECK("refused_bind_no_child_continuation",xsim_credential_sys_fork()==-1&&!model_child_continued()&&used(&parent)==0);
    model_bind_failure=0;model_claim_failure=-1;
    CHECK("refused_claim_no_child_continuation",xsim_credential_sys_fork()<0&&!model_child_continued()&&used(&parent)==0);
    model_claim_failure=0;model_late_child=1;
    CHECK("expired_claim_no_child_continuation",xsim_credential_sys_fork()<0&&!model_child_continued()&&used(&parent)==0);
    model_late_child=0;

    uint64_t token=0;
    CHECK("fresh_record",op(&parent,&caller,XSIM_FORK_PREPARE,(uintptr_t)&token)==0);
    CHECK("parent_cannot_claim",op(&parent,&caller,XSIM_FORK_CLAIM,token)==-1&&parent.credentials.uid[1]==0);
    CHECK("sibling_cannot_claim",op(&parent,&sibling,XSIM_FORK_CLAIM,token)==-1);
    dtape_task_t a,b;dtape_thread_t main_a,main_b,worker_a;
    child(&a,&main_a,201,&parent);child(&b,&main_b,202,&parent);model_thread_init(&worker_a,&a,203);
    uint64_t birth=model_birth+1;
    CHECK("sibling_cannot_bind",dtape_task_credential_fork_bind(&parent,&sibling,&a,token,birth)==-1);
    CHECK("preexisting_child_refused",dtape_task_credential_fork_bind(&parent,&caller,&a,token,model_birth)==-1);
    a.credential_state.parent_generation++;
    CHECK("wrong_parent_generation",dtape_task_credential_fork_bind(&parent,&caller,&a,token,birth)==-1);
    a.credential_state.parent_generation--;
    a.credential_state.parent_eid++;
    CHECK("wrong_process_refused",dtape_task_credential_fork_bind(&parent,&caller,&a,token,birth)==-1);
    a.credential_state.parent_eid--;
    CHECK("bind_exact_child",dtape_task_credential_fork_bind(&parent,&caller,&a,token,birth)==-35);
    CHECK("one_record_one_child",dtape_task_credential_fork_bind(&parent,&caller,&b,token,birth+1)==-1);
    CHECK("child_worker_cannot_claim",op(&a,&worker_a,XSIM_FORK_CLAIM,token)==-1);
    a.xnu_task.audit_token.val[7]++;
    CHECK("wrong_child_generation",op(&a,&main_a,XSIM_FORK_CLAIM,token)==-1);
    a.xnu_task.audit_token.val[7]--;
    CHECK("wrong_token_refused",op(&a,&main_a,XSIM_FORK_CLAIM,token+1)==-1);
    CHECK("exact_claim",op(&a,&main_a,XSIM_FORK_CLAIM,token)==0&&a.credentials.uid[1]==1001&&!main_a.thread_credential.present);
    CHECK("claim_replay_refused",op(&a,&main_a,XSIM_FORK_CLAIM,token)==-1);
    CHECK("ack_consumes_parent",dtape_task_credential_fork_bind(&parent,&caller,&a,token,birth)==0&&used(&parent)==0);
    CHECK("bind_replay_refused",dtape_task_credential_fork_bind(&parent,&caller,&a,token,birth)==-1);
    CHECK("sibling_stays_unresolved",op(&b,&main_b,XSIM_GETTID,0)==-45);
    uint32_t value=0;
    CHECK("unresolved_getter_refuses",xsim_thread_credential_typed(&b,&main_b,XSIM_GETUID,0,0,&value)==-45);
    CHECK("unresolved_setuid_refuses",xsim_thread_credential_typed(&b,&main_b,XSIM_SETUID,0,0,&value)==-45);
    CHECK("unresolved_settid_refuses",op(&b,&main_b,XSIM_SETTID,0)==-45);
    CHECK("prepare_for_expiry",op(&parent,&caller,XSIM_FORK_PREPARE,(uintptr_t)&token)==0);
    model_now+=6000000000ull;
    CHECK("registration_after_expiry",dtape_task_credential_fork_bind(&parent,&caller,&b,token,birth+2)==-1&&used(&parent)==0);
    model_use(&parent,&caller,100);
    CHECK("caller_keeps_override",xsim_sys_getuid()==1001);
    /* Review F3's permanent-drop scenario, without granting parent authority. */
    CHECK("privileged_override_revert",xsim_sys_settid(0xffffff9bu,0xffffff9bu)==0);
    CHECK("root_override",xsim_sys_settid(0,0)==0);
    CHECK("retained_root_record",op(&parent,&caller,XSIM_FORK_PREPARE,(uintptr_t)&token)==0);
    CHECK("permanent_drop",xsim_thread_credential_typed(&parent,&sibling,XSIM_SETUID,501,0,&value)==0);
    CHECK("pre_drop_claim_refused",op(&parent,&sibling,XSIM_FORK_CLAIM,token)==-1&&parent.credentials.uid[1]==501);
    CHECK("regain_refused",xsim_thread_credential_typed(&parent,&sibling,XSIM_SETUID,0,0,&value)==-1);
    printf("fork_contract checks=%d failures=%d\n",checks,failures);return failures?1:0;
}
