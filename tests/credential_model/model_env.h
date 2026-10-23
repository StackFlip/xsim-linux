#ifndef REVIEW_MODEL_ENV_H
#define REVIEW_MODEL_ENV_H
#include <stdint.h>
#define MODEL_LOG_MAX 4096
struct model_log_entry { int32_t id; uint32_t operation; uint64_t address; int code, result; uint32_t value; int transport_failed; };
extern uint64_t model_now;
extern __thread long model_tid;
extern int model_transport_fail;
extern struct model_log_entry model_log[MODEL_LOG_MAX];
extern int model_log_count;
struct dtape_task;
struct dtape_thread;
struct xsim_credentials;
void model_task_init(struct dtape_task* task, int32_t pid, const struct xsim_credentials* initial);
void model_task_create_child(struct dtape_task* task, int32_t nsid, struct dtape_task* parent_task);
void model_thread_init(struct dtape_thread* thread, struct dtape_task* task, uint64_t id);
void model_use(struct dtape_task* task, struct dtape_thread* thread, long tid);
extern struct dtape_thread* model_created_thread;
extern int model_publish_on_create;
long model_original_bsdthread_create(void* function, void* argument, void* stack, void* pthread, uint32_t flags);
extern uint64_t model_birth;
extern int model_raw_forks,model_raw_failure,model_bind_failure,model_claim_failure,model_late_child;
int model_child_continued(void);
void model_mark_child_continued(void);
#endif
