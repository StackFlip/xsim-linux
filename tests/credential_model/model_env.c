/* Review model environment for the unchanged owned credential sources.
 *
 * Server side: the stand-in duct-tape task/thread records, an error-checking
 * task lock, a controllable mach_absolute_time, copyin/copyout over this
 * process's memory, and verbatim copies of the two v76 patch bodies the
 * routine depends on (dtape_task_sync_credentials and the fork branch of
 * dtape_task_create).
 *
 * Adapter side: a Mach transport stand-in. mach_msg decodes the adapter's
 * 60-byte thread request (id 716210) or 44-byte typed request (id 716209),
 * calls the owned MIG routine bodies for the model's current task and
 * thread, and writes the 44-byte reply the adapter validates. Every request
 * is logged so scenarios can tell which operations the adapter sent. */

#include <darlingserver/duct-tape.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include "model_env.h"

uint64_t model_now;
__thread task_t model_current_task;
__thread thread_t model_current_thread;
__thread long model_tid = 1000;
int model_transport_fail;
extern int model_claim_failure;
struct model_log_entry model_log[MODEL_LOG_MAX];
int model_log_count;
uint32_t mach_task_self_ = 0x103;
static uint64_t random_state = 0x9e3779b97f4a7c15ull;

dtape_task_t* dtape_task_for_xnu_task(task_t task)
{ return task ? (dtape_task_t*)((char*)task - offsetof(dtape_task_t, xnu_task)) : NULL; }
dtape_thread_t* dtape_thread_for_xnu_thread(thread_t thread)
{ return thread ? (dtape_thread_t*)((char*)thread - offsetof(dtape_thread_t, xnu_thread)) : NULL; }
task_t current_task(void) { return model_current_task; }
thread_t current_thread(void) { return model_current_thread; }
void task_lock(task_t task)
{
	int e = pthread_mutex_lock(&dtape_task_for_xnu_task(task)->model_lock);
	if (e) { fprintf(stderr, "model task_lock error %d\n", e); abort(); }
}
void task_unlock(task_t task)
{
	int e = pthread_mutex_unlock(&dtape_task_for_xnu_task(task)->model_lock);
	if (e) { fprintf(stderr, "model task_unlock error %d\n", e); abort(); }
}
int copyin(user_addr_t user, void* kernel, size_t size)
{ if (user < 0x10000) return 14; memcpy(kernel, (const void*)(uintptr_t)user, size); return 0; }
int copyout(const void* kernel, user_addr_t user, size_t size)
{ if (user < 0x10000) return 14; memcpy((void*)(uintptr_t)user, kernel, size); return 0; }
void read_frandom(void* buffer, unsigned int count)
{
	unsigned char* out = buffer;
	while (count) {
		uint64_t z = (random_state += 0x9e3779b97f4a7c15ull);
		z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ull; z = (z ^ (z >> 27)) * 0x94d049bb133111ebull; z ^= z >> 31;
		unsigned n = count < 8 ? count : 8; memcpy(out, &z, n); out += n; count -= n;
	}
}
uint64_t mach_absolute_time(void) { return model_now; }

/* Verbatim body from the v76 patch, duct-tape/src/task.c. */
void dtape_task_sync_credentials(dtape_task_t* task) {
	task->xnu_task.audit_token.val[1] = task->credentials.uid[XSIM_EFFECTIVE_ID];
	task->xnu_task.audit_token.val[2] = task->credentials.gid[XSIM_EFFECTIVE_ID];
	task->xnu_task.audit_token.val[3] = task->credentials.uid[XSIM_REAL_ID];
	task->xnu_task.audit_token.val[4] = task->credentials.gid[XSIM_REAL_ID];
	task->xnu_task.sec_token.val[0] = task->credentials.uid[XSIM_EFFECTIVE_ID];
	task->xnu_task.sec_token.val[1] = task->credentials.gid[XSIM_EFFECTIVE_ID];
	task->credential_state.version++;
}

static void init_lock(dtape_task_t* task)
{
	pthread_mutexattr_t attr;
	pthread_mutexattr_init(&attr);
	pthread_mutexattr_settype(&attr, PTHREAD_MUTEX_ERRORCHECK);
	pthread_mutexattr_setpshared(&attr, PTHREAD_PROCESS_SHARED);
	pthread_mutex_init(&task->model_lock, &attr);
	pthread_mutexattr_destroy(&attr);
}

/* A task without a registered Darwin parent: dtape_task_create's state init
 * followed by dtape_task_initialize_credentials (both from the patch). */
void model_task_init(dtape_task_t* task, int32_t pid, const struct xsim_credentials* initial)
{
	memset(task, 0, sizeof(*task));
	init_lock(task);
	task->saved_pid = pid; task->p_ident.eid = (uint64_t)pid;
	task->xnu_task.audit_token.val[7] = (uint32_t)pid * 2 + 1;
	dtape_task_credential_state_init(task);
	task->xnu_task.active = 1;
	task_lock(&task->xnu_task);
	task->credentials = *initial;
	dtape_task_sync_credentials(task);
	task_unlock(&task->xnu_task);
}

/* The parent branch of the patched dtape_task_create (duct-tape/src/task.c,
 * patched tree lines 182-189): fork children copy the parent credential and
 * its unexpired fork records under the parent's task lock. */
void model_task_create_child(dtape_task_t* task, int32_t nsid, dtape_task_t* parent_task)
{
	memset(task, 0, sizeof(*task));
	init_lock(task);
	task->saved_pid = nsid; task->p_ident.eid = (uint64_t)nsid;
	dtape_task_credential_state_init(task);
	task->xnu_task.active = 1;
	task_lock(&parent_task->xnu_task);
	task->credentials = parent_task->credentials;
	if (parent_task->saved_pid == nsid) xsim_credentials_exec(&task->credentials);
	else dtape_task_credential_state_fork(task, parent_task);
	task->xnu_task.sec_token = parent_task->xnu_task.sec_token;
	task->xnu_task.audit_token = parent_task->xnu_task.audit_token;
	task->xnu_task.audit_token.val[7] = (uint32_t)nsid * 2 + 1;
	task_unlock(&parent_task->xnu_task);
}

void model_thread_init(dtape_thread_t* thread, dtape_task_t* task, uint64_t id)
{
	memset(thread, 0, sizeof(*thread));
	thread->xnu_thread.task = &task->xnu_task;
	thread->xnu_thread.thread_id = id;
	dtape_thread_credential_init(thread);
}

void model_use(dtape_task_t* task, dtape_thread_t* thread, long tid)
{ model_current_task = &task->xnu_task; model_current_thread = &thread->xnu_thread; model_tid = tid; }

/* ---- Mach transport stand-in for native/credentials.c ---- */
#pragma pack(push, 4)
struct model_header { uint32_t bits, size, remote, local, voucher; int32_t id; };
struct model_typed_request { struct model_header header; unsigned char ndr[8]; uint32_t operation, first, second; };
struct model_thread_request { struct model_header header; unsigned char ndr[8]; uint32_t operation, first, second; uint64_t address, extra; };
struct model_reply { struct model_header header; unsigned char ndr[8]; int32_t code, result; uint32_t value; };
#pragma pack(pop)

int mach_msg(void* message, uint32_t option, uint32_t send_size, uint32_t rcv_size, uint32_t rcv_name, uint32_t timeout, uint32_t notify)
{
	(void)option; (void)rcv_size; (void)timeout; (void)notify;
	struct model_header header;
	memcpy(&header, message, sizeof(header));
	struct model_log_entry* entry = model_log_count < MODEL_LOG_MAX ? &model_log[model_log_count++] : NULL;
	if (entry) { memset(entry, 0, sizeof(*entry)); entry->id = header.id; entry->transport_failed = model_transport_fail; }
	if (model_transport_fail) return 0x10000003; /* MACH_SEND_INVALID_DEST */
	struct model_reply reply;
	memset(&reply, 0, sizeof(reply));
	int32_t result = 0; uint32_t value = 0; kern_return_t code;
	if (header.id == 716210 && send_size == 60) {
		struct model_thread_request q; memcpy(&q, message, sizeof(q));
		if(q.operation==XSIM_FORK_CLAIM && model_claim_failure){code=0;result=model_claim_failure;}
		else code = xsim_thread_credentials(model_current_task, q.operation, q.first, q.second, q.address, q.extra, &result, &value);
		if (entry) { entry->operation = q.operation; entry->address = q.address; }
		reply.header.id = 716310;
	} else if (header.id == 716209 && send_size == 44) {
		struct model_typed_request q; memcpy(&q, message, sizeof(q));
		code = xsim_task_credentials(model_current_task, q.operation, q.first, q.second, &result, &value);
		if (entry) entry->operation = q.operation;
		reply.header.id = 716309;
	} else {
		fprintf(stderr, "model mach_msg: unexpected id %d size %u\n", header.id, send_size); abort();
	}
	if (entry) { entry->code = code; entry->result = result; entry->value = value; }
	reply.header.size = 44; reply.header.local = rcv_name; reply.ndr[4] = 1;
	reply.code = code; reply.result = result; reply.value = value;
	memcpy(message, &reply, sizeof(reply));
	return 0;
}
uint32_t mig_get_reply_port(void) { return 0x203; }
void mig_put_reply_port(uint32_t port) { (void)port; }
void mig_dealloc_reply_port(uint32_t port) { (void)port; }
uint32_t task_self_trap(void) { return 0x103; }
uint32_t mach_reply_port(void) { return 0x303; }
int mach_port_mod_refs(uint32_t task, uint32_t name, uint32_t right, int32_t delta)
{ (void)task; (void)name; (void)right; (void)delta; return 0; }
void mach_msg_destroy(void* message) { (void)message; }
long __linux_syscall(long number, long a, long b, long c, long d, long e, long f)
{
    if(number==186)return model_tid;
    long result=syscall(number,a,b,c,d,e,f);
    return result==-1?-errno:result;
}
int xsim_registered_short_bsd_info(void* context, int32_t pid, uint64_t address, int32_t size)
{ (void)context; (void)pid; (void)address; (void)size; return -45; }

/* bsdthread_create stand-in reached through XSIM_BSDTHREAD_CREATE_POINTER_DELTA.
 * When model_publish_on_create is set it plays the new thread's first handle
 * publication (dtape_thread_set_handles -> claim) before returning. */
dtape_thread_t* model_created_thread;
int model_publish_on_create = 1;
long model_original_bsdthread_create(void* function, void* argument, void* stack, void* pthread, uint32_t flags)
{
	(void)function; (void)argument; (void)stack; (void)flags;
	if (model_publish_on_create && model_created_thread) {
		model_created_thread->pthread_handle = (uintptr_t)pthread;
		dtape_thread_credential_claim_creation(model_created_thread, (uintptr_t)pthread);
	}
	return (long)(uintptr_t)pthread;
}

/* Fork registration stand-in. The production boundary is Process's registry,
 * parent object, Linux lifetime and task generation checks. The contract
 * fixture checks the task helper independently, and live tests cover Process.
 */
extern int dtape_task_credential_fork_bind(dtape_task_t*,dtape_thread_t*,dtape_task_t*,uint64_t,uint64_t);
uint64_t model_birth=1;
struct model_child_run {
    dtape_task_t task;dtape_thread_t thread;
    int ready,continued;
    uint64_t birth;
};
static struct model_child_run* child_run;
int model_raw_forks,model_raw_failure,model_bind_failure,model_claim_failure,model_late_child;
uint64_t xsim_registered_credential_fork_birth(void* context) {(void)context;return model_birth;}
int xsim_registered_credential_fork_bind(void* context,dtape_thread_t* creator,uint32_t pid,uint64_t token)
{
    (void)context;
    if(model_bind_failure)return model_bind_failure;
    if(!child_run||!__atomic_load_n(&child_run->ready,__ATOMIC_ACQUIRE)||child_run->task.saved_pid!=(int32_t)pid)return -3;
    return dtape_task_credential_fork_bind(dtape_task_for_xnu_task(creator->xnu_thread.task),creator,&child_run->task,token,child_run->birth);
}
int model_child_continued(void) {return child_run?child_run->continued:0;}
void model_mark_child_continued(void) {if(child_run)child_run->continued=1;}
long xsim_sys_fork(void)
{
    model_raw_forks++;
    if(model_raw_failure)return model_raw_failure;
    if(child_run)munmap(child_run,sizeof(*child_run));
    child_run=mmap(NULL,sizeof(*child_run),PROT_READ|PROT_WRITE,MAP_SHARED|MAP_ANONYMOUS,-1,0);
    if(child_run==MAP_FAILED)abort();
    memset(child_run,0,sizeof(*child_run));child_run->birth=++model_birth;
    long pid=fork();
    if(pid<0)return -errno;
    if(!pid) {
        dtape_task_t* parent=dtape_task_for_xnu_task(model_current_task);
        if(model_late_child)model_now+=6000000000ull;
        model_task_create_child(&child_run->task,getpid(),parent);
        model_thread_init(&child_run->thread,&child_run->task,getpid());
        model_use(&child_run->task,&child_run->thread,getpid());
        __atomic_store_n(&child_run->ready,1,__ATOMIC_RELEASE);
    }
    return pid;
}
