/* Compile the actual dormant patch functions against a narrow unit boundary.
 * Real XNU type/ABI compilation is checked separately in the source bundle. */
#include "xsim-task-policy.h"
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
enum {KERN_SUCCESS=0,KERN_INVALID_ARGUMENT=4,KERN_TERMINATED=37,KERN_NOT_SUPPORTED=46,
 TASK_APPTYPE_DAEMON_ADAPTIVE=3,TASK_UNSPECIFIED=0,TASK_DEFAULT_APPLICATION=7,TASK_CATEGORY_POLICY=1,TASK_CATEGORY_POLICY_COUNT=1};
typedef int kern_return_t,boolean_t,task_policy_flavor_t;
typedef unsigned mach_msg_type_number_t;
typedef int* task_policy_t;
#include "task_policy_xnu_types.h"
struct importance {bool donor,live,receiver,denap;int references;};
struct task {bool active;int locks,references;struct task_requested_policy requested_policy;struct task_effective_policy effective_policy;struct importance* task_imp_base;};
typedef struct task* task_t;
typedef task_t task_policy_get_t;
typedef struct dtape_task {struct task xnu_task;struct xsim_task_policy_provenance policy_provenance;bool exec_copy;} dtape_task_t;
struct category {int role;};
typedef struct category* task_category_policy_t;
static task_t kernel_task;
static uint64_t dtape_next_policy_generation;
static dtape_task_t* dtape_task_for_xnu_task(task_t t) {return (dtape_task_t*)((char*)t - offsetof(dtape_task_t,xnu_task));}
static void task_lock(task_t t) {assert(t->locks==0);t->locks++;}
static void task_unlock(task_t t) {assert(t->locks==1);t->locks--;}
static void task_deallocate(task_t t) {assert(t->references>0);t->references--;}
#include "task_policy_functions.inc"
#define IMPORTANCE_INHERITANCE 1
#define IIT_NULL NULL
#define TRUE true
#define FALSE false
typedef struct importance* ipc_importance_task_t;
static struct importance importance_pool[8];static unsigned importance_used;
static bool task_is_marked_importance_donor(task_t t){return t->task_imp_base&&t->task_imp_base->donor;}
static bool task_is_marked_live_importance_donor(task_t t){return t->task_imp_base&&t->task_imp_base->live;}
static bool task_is_marked_importance_receiver(task_t t){return t->task_imp_base&&t->task_imp_base->receiver;}
static bool task_is_marked_importance_denap_receiver(task_t t){return t->task_imp_base&&t->task_imp_base->denap;}
static ipc_importance_task_t ipc_importance_for_task(task_t t,bool ignored){
 (void)ignored;if(!t->task_imp_base){assert(importance_used<8);t->task_imp_base=&importance_pool[importance_used++];t->task_imp_base->references=1;}
 t->task_imp_base->references++;return t->task_imp_base;
}
static void ipc_importance_task_mark_donor(ipc_importance_task_t p,bool v){p->donor=v;}
static void ipc_importance_task_mark_live_donor(ipc_importance_task_t p,bool v){p->live=v;}
static void ipc_importance_task_mark_receiver(ipc_importance_task_t p,bool v){p->receiver=v;}
static void ipc_importance_task_mark_denap_receiver(ipc_importance_task_t p,bool v){p->denap=v;}
static void ipc_importance_task_release(ipc_importance_task_t p){assert(p->references>1);p->references--;}
#include "task_policy_importance_fixture.inc"
static void initialize(dtape_task_t* t,dtape_task_t* parent,enum dtape_task_creation_reason why) {
 memset(t,0,sizeof(*t));t->xnu_task.active=true;t->xnu_task.references=1;
 dtape_task_policy_initialize(t,parent,why,dtape_allocate_policy_generation());
}
int main(void) {
 dtape_task_t root,external,forked,executed,kernel;initialize(&kernel,NULL,DTAPE_TASK_CREATE_KERNEL);kernel_task=&kernel.xnu_task;
 initialize(&root,NULL,DTAPE_TASK_CREATE_ROOT);initialize(&external,NULL,DTAPE_TASK_CREATE_EXTERNAL);
 assert(root.xnu_task.requested_policy.trp_bg_iotier==2);
 assert(root.policy_provenance.known_fields&XSIM_TASK_POLICY_KNOWN_ROLE);
 assert(!external.policy_provenance.known_fields);
 root.xnu_task.requested_policy.trp_role=7;root.xnu_task.effective_policy.tep_role=7;
 root.xnu_task.requested_policy.trp_int_darwinbg=1;root.xnu_task.requested_policy.trp_ext_iotier=2;
 root.xnu_task.requested_policy.trp_int_iopassive=1;root.xnu_task.requested_policy.trp_qos_clamp=5;
 root.xnu_task.requested_policy.trp_sup_active=1;root.xnu_task.requested_policy.trp_sup_cpu=1;
 root.xnu_task.requested_policy.trp_base_latency_qos=3;root.xnu_task.requested_policy.trp_boosted=1;
 root.xnu_task.effective_policy.tep_qos_ceiling=6;root.xnu_task.effective_policy.tep_sup_active=1;
 struct importance parent_importance={.donor=true,.receiver=true,.references=1};root.xnu_task.task_imp_base=&parent_importance;
 root.policy_provenance.known_fields|=XSIM_TASK_POLICY_KNOWN_SCHEDULER|XSIM_TASK_POLICY_KNOWN_IMPORTANCE;
 root.policy_provenance.implemented_effects=XSIM_TASK_POLICY_EFFECT_LEGACY_CEILING;
 initialize(&forked,&root,DTAPE_TASK_CREATE_FORK);initialize(&executed,&root,DTAPE_TASK_CREATE_EXEC);
 assert(forked.xnu_task.requested_policy.trp_role==0&&forked.xnu_task.effective_policy.tep_role==0);
 assert(executed.xnu_task.requested_policy.trp_role==7&&executed.xnu_task.effective_policy.tep_role==7);
 assert(root.xnu_task.requested_policy.trp_role==7);
 assert(executed.xnu_task.requested_policy.trp_qos_clamp==5&&forked.xnu_task.requested_policy.trp_qos_clamp==5);
 assert(forked.xnu_task.requested_policy.trp_int_darwinbg==1&&forked.xnu_task.requested_policy.trp_ext_iotier==2);
 assert(executed.xnu_task.requested_policy.trp_int_iopassive==1);
 assert(!forked.xnu_task.requested_policy.trp_sup_active&&!executed.xnu_task.requested_policy.trp_sup_cpu);
 assert(!forked.xnu_task.requested_policy.trp_base_latency_qos&&!executed.xnu_task.requested_policy.trp_boosted);
 assert(!forked.xnu_task.effective_policy.tep_qos_ceiling&&!executed.xnu_task.effective_policy.tep_sup_active);
 assert(!(forked.policy_provenance.known_fields&XSIM_TASK_POLICY_KNOWN_SUPPRESSION));
 assert(forked.policy_provenance.known_effective_fields==XSIM_TASK_POLICY_KNOWN_ROLE);
 assert(executed.policy_provenance.known_effective_fields==XSIM_TASK_POLICY_KNOWN_ROLE);
 assert(task_is_exec_copy(&executed.xnu_task)&&!task_is_exec_copy(&forked.xnu_task));
 task_importance_init_from_parent(&executed.xnu_task,&root.xnu_task);
 task_importance_init_from_parent(&forked.xnu_task,&root.xnu_task);
 assert(executed.xnu_task.task_imp_base->receiver&&!forked.xnu_task.task_imp_base->receiver);
 assert(executed.xnu_task.task_imp_base->references==1&&forked.xnu_task.task_imp_base->references==1);
 dtape_task_publish(&executed);assert(!task_is_exec_copy(&executed.xnu_task));
 assert(executed.policy_provenance.creation_reason==DTAPE_TASK_CREATE_EXEC);
 assert(executed.xnu_task.task_imp_base->receiver);
 dtape_task_t later_fork;initialize(&later_fork,&executed,DTAPE_TASK_CREATE_FORK);
 task_importance_init_from_parent(&later_fork.xnu_task,&executed.xnu_task);
 assert(!later_fork.xnu_task.task_imp_base->receiver);
 dtape_task_t adaptive;root.xnu_task.requested_policy.trp_apptype=TASK_APPTYPE_DAEMON_ADAPTIVE;
 initialize(&adaptive,&root,DTAPE_TASK_CREATE_FORK);
 assert(!(adaptive.policy_provenance.known_fields&XSIM_TASK_POLICY_KNOWN_APPTYPE));
 root.xnu_task.requested_policy.trp_apptype=0;
 assert(!(executed.policy_provenance.known_fields&(XSIM_TASK_POLICY_KNOWN_SCHEDULER|XSIM_TASK_POLICY_KNOWN_IMPORTANCE)));
 assert(!executed.policy_provenance.implemented_effects);
 assert(forked.policy_provenance.generation!=executed.policy_provenance.generation);
 int output[2]={-9,0x12345678};mach_msg_type_number_t count=2;boolean_t defaults=0;
 assert(task_policy_get(&executed.xnu_task,1,output,&count,&defaults)==0);
 assert(output[0]==7&&output[1]==0x12345678&&count==1&&!defaults);
 output[0]=-9;count=2;
 assert(task_policy_get(&external.xnu_task,1,output,&count,&defaults)==46);
 assert(output[0]==-9&&count==2);
 defaults=1;assert(task_policy_get(&external.xnu_task,1,output,&count,&defaults)==0);
 assert(output[0]==0&&count==1&&defaults==1);
 count=0;output[0]=-9;assert(task_policy_get(&executed.xnu_task,1,output,&count,&defaults)==4);
 assert(output[0]==-9&&count==0);
 count=2;assert(task_policy_get(NULL,1,output,&count,&defaults)==4);
 assert(task_policy_get(kernel_task,1,output,&count,&defaults)==4);
 assert(task_policy_get(&executed.xnu_task,99,output,&count,&defaults)==46);
 assert(output[0]==-9&&count==2);
 executed.xnu_task.active=false;assert(task_policy_get(&executed.xnu_task,1,output,&count,&defaults)==37);
 assert(output[0]==-9&&count==2&&dtape_task_policy_generation(&executed)==0);executed.xnu_task.active=true;
 struct task_requested_policy before=executed.xnu_task.requested_policy;
 assert(task_policy_set(&executed.xnu_task,1,output,1)==46);
 assert(!memcmp(&before,&executed.xnu_task.requested_policy,sizeof(before)));
 assert(task_policy_set(&executed.xnu_task,1,output,0)==4);
 for(int i=0;i<1000;i++){executed.xnu_task.references++;task_policy_get_deallocate(&executed.xnu_task);}
 assert(executed.xnu_task.references==1);task_policy_get_deallocate(NULL);
 struct dtape_task_policy_thread_snapshot snap,saved;memset(&snap,0xa5,sizeof(snap));saved=snap;
 assert(dtape_task_policy_thread_snapshot(&external,&snap)==46&&!memcmp(&snap,&saved,sizeof(snap)));
 assert(dtape_task_policy_thread_snapshot(&root,&snap)==46&&!memcmp(&snap,&saved,sizeof(snap)));
 uint64_t cookie=0xabcdef;assert(dtape_task_policy_thread_lease_begin(&root,root.policy_provenance.generation,&cookie)==46&&cookie==0xabcdef);
 assert(dtape_task_policy_thread_lease_end(&root,cookie)==46);
 assert(!root.xnu_task.locks&&!external.xnu_task.locks&&!executed.xnu_task.locks);
 dtape_next_policy_generation=UINT64_MAX-1;assert(dtape_allocate_policy_generation()==UINT64_MAX);assert(dtape_allocate_policy_generation()==0);
 puts("category_default_actual_errors=1 creation_inheritance=1 references_balanced=1 unknown_fails_closed=1 generation_no_reuse=1");
}
