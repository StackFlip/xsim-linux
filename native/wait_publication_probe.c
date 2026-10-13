/* Scheduler-boundary fixture: tools/verify_wait_publication.py supplies the
 * actual pinned block/unblock functions. Hooks force a wake after the wait
 * check but before suspension publication; this is not a live-server test. */
#include <pthread.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <sched.h>
#include <libsimple/lock.h>
#define TH_WAIT 1
#define TH_RUN 4
#define TH_UNINT 128
#define TH_WAIT_REPORT 256
#define TRUE 1
typedef int wait_result_t;
typedef int boolean_t;
typedef void (*thread_continue_t)(void*, int);
struct thread {int state,wait_result;thread_continue_t continuation;void *parameter;bool wait_timer_is_set;int wait_timer_active,wait_timer;};
typedef struct thread *thread_t;
typedef struct dtape_thread {struct thread xnu_thread;void *context;libsimple_lock_t wait_publication_lock;} dtape_thread_t;
static dtape_thread_t subject;
static pthread_mutex_t thread_mutex=PTHREAD_MUTEX_INITIALIZER, signal_mutex=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t signal_cv=PTHREAD_COND_INITIALIZER;
static pthread_t waking;
static atomic_int arm, attempt, complete, suspended, resumed;
static pthread_t main_tid;
static boolean_t thread_unblock(thread_t,int);
static void *wake(void *unused) { (void)unused; pthread_mutex_lock(&thread_mutex); atomic_store(&attempt,1); thread_unblock(&subject.xnu_thread,0); pthread_mutex_unlock(&thread_mutex); atomic_store(&complete,1); return 0; }
static void thread_lock(thread_t t){(void)t;pthread_mutex_lock(&thread_mutex);}
static void thread_unlock(thread_t t){(void)t;pthread_mutex_unlock(&thread_mutex);if(pthread_equal(pthread_self(),main_tid)&&atomic_exchange(&arm,0)){pthread_create(&waking,0,wake,0);while(!atomic_load(&attempt))sched_yield();if(libsimple_lock_try_lock(&subject.wait_publication_lock)){libsimple_lock_unlock(&subject.wait_publication_lock);while(!atomic_load(&complete))sched_yield();}}}
static dtape_thread_t *current(void){return &subject;}
static dtape_thread_t *dtape_thread_for_xnu_thread(thread_t t){(void)t;return &subject;}
static bool timer_call_cancel(void *p){(void)p;abort();}
static void thread_continuation_callback(void *p){(void)p;abort();}
static void suspend_hook(void *context,void(*cont)(void*),void *parameter,libsimple_lock_t *unlock_me){(void)context;(void)cont;(void)parameter;pthread_mutex_lock(&signal_mutex);atomic_store(&suspended,1);if(unlock_me)libsimple_lock_unlock(unlock_me);struct timespec until;clock_gettime(CLOCK_REALTIME,&until);until.tv_nsec+=100000000;if(until.tv_nsec>=1000000000){until.tv_sec++;until.tv_nsec-=1000000000;}while(!atomic_load(&resumed)){if(pthread_cond_timedwait(&signal_cv,&signal_mutex,&until))break;}pthread_mutex_unlock(&signal_mutex);}
static void resume_hook(void *context){(void)context;pthread_mutex_lock(&signal_mutex);if(atomic_load(&suspended)){atomic_store(&resumed,1);pthread_cond_signal(&signal_cv);}pthread_mutex_unlock(&signal_mutex);}
static struct {dtape_thread_t*(*current_thread)(void);void(*thread_suspend)(void*,void(*)(void*),void*,libsimple_lock_t*);void(*thread_resume)(void*);} hooks={current,suspend_hook,resume_hook},*dtape_hooks=&hooks;
#include "production.inc"
int main(void){main_tid=pthread_self();subject.xnu_thread.state=TH_WAIT;subject.xnu_thread.wait_result=-1;libsimple_lock_init(&subject.wait_publication_lock);atomic_store(&arm,1);int result=thread_block_parameter(0,0);pthread_join(waking,0);printf("awakened=%d suspended=%d resumed=%d wait_result=%d\n",atomic_load(&complete),atomic_load(&suspended),atomic_load(&resumed),result);return atomic_load(&resumed)&&result==0?0:5;}
