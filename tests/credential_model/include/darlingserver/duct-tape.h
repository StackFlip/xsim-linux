#ifndef REVIEW_MODEL_DUCT_TAPE_H
#define REVIEW_MODEL_DUCT_TAPE_H
/* Review model stand-ins for the duct-tape names that the unchanged owned
 * sources native/darlingserver/thread-credentials.c and proc-short-bsd.c use.
 * This is not darlingserver code: tasks and threads are plain records, the
 * task lock is an error-checking mutex, and user memory is this process's. */
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <pthread.h>
#include <xsim-credentials.h>

typedef int kern_return_t;
#define KERN_SUCCESS 0
#define KERN_INVALID_ARGUMENT 4
typedef uint64_t user_addr_t;

struct model_token { uint32_t val[8]; };
struct task { int active; struct model_token audit_token, sec_token; };
typedef struct task* task_t;
#define TASK_NULL ((task_t)0)
struct thread { task_t task; uint64_t thread_id; };
typedef struct thread* thread_t;
struct proc_ident { uint64_t eid; };

typedef struct dtape_task {
	pthread_mutex_t model_lock;
	void* context;
	struct proc_ident p_ident;
	int32_t saved_pid;
	struct xsim_credentials credentials;
	struct xsim_task_credential_state credential_state;
	struct task xnu_task;
} dtape_task_t;

typedef struct dtape_thread {
	uintptr_t pthread_handle;
	struct xsim_thread_credential thread_credential;
	struct thread xnu_thread;
} dtape_thread_t;

dtape_task_t* dtape_task_for_xnu_task(task_t task);
dtape_thread_t* dtape_thread_for_xnu_thread(thread_t thread);
task_t current_task(void);
thread_t current_thread(void);
void task_lock(task_t task);
void task_unlock(task_t task);
int copyin(user_addr_t user, void* kernel, size_t size);
int copyout(const void* kernel, user_addr_t user, size_t size);

/* Prototypes exactly as native/patches/darlingserver-thread-credentials-v76.patch
 * adds them to duct-tape.h, task.h and thread.h. */
bool dtape_thread_credential_override(dtape_thread_t* thread, struct xsim_credentials* out);
void dtape_task_exec_credentials(dtape_task_t* task, const struct xsim_credentials* exec);
int xsim_thread_credential_groups(dtape_task_t* task, dtape_thread_t* thread, uint32_t groups[16], uint32_t* count);
int xsim_thread_credential_setgroups(dtape_task_t* task, dtape_thread_t* thread, uint32_t count, const uint32_t* groups, uint32_t gmuid, uint32_t origin);
int xsim_credential_subject_capture(dtape_task_t* task, dtape_thread_t* thread, struct xsim_credential_subject* out);
void dtape_task_sync_credentials(dtape_task_t* task);
void dtape_task_credential_state_init(dtape_task_t* task);
void dtape_task_credential_state_fork(dtape_task_t* task, dtape_task_t* parent);
void dtape_thread_credential_init(dtape_thread_t* thread);
void dtape_thread_credential_claim_creation(dtape_thread_t* thread, uintptr_t pthread_handle);
int xsim_thread_credential_typed(dtape_task_t* task, dtape_thread_t* thread, uint32_t operation,
	uint32_t first, uint32_t second, uint32_t* value);

/* The MIG routine bodies under review. */
kern_return_t xsim_thread_credentials(task_t task, uint32_t operation, uint32_t first, uint32_t second,
	uint64_t address, uint64_t extra, int32_t* result, uint32_t* value);
kern_return_t xsim_task_credentials(task_t task, uint32_t operation, uint32_t first, uint32_t second,
	int32_t* result, uint32_t* value);
#endif
