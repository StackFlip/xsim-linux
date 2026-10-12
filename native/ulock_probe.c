/* Timeout/error contracts and a real contended futex wait/wake. */
#include <stdint.h>
#include <stdatomic.h>
extern int __ulock_wait(uint32_t,void *,uint64_t,uint32_t),__ulock_wake(uint32_t,void *,uint64_t);
extern int *__error(void),printf(const char *,...),usleep(unsigned int);
typedef struct _opaque_pthread_t *pthread_t;
extern int pthread_create(pthread_t *,const void *,void *(*)(void *),void *),pthread_join(pthread_t,void **);
static _Atomic uint32_t value,entered;
static int worker_result=99,worker_error=99;
static void *worker(void *unused)
{
    (void)unused;*__error()=123;atomic_store(&entered,1);
    worker_result=__ulock_wait(0x01000001,&value,0,1000000);
    worker_error=*__error();return 0;
}
int main(void)
{
    *__error()=123;int result=__ulock_wait(0x01000001,&value,0,5000),error=*__error();
    printf("no_errno_timeout=%d preserved_errno=%d\n",result,error);if(result!=-60 || error!=123)return 1;
    result=__ulock_wait(1,&value,0,5000);error=*__error();
    printf("normal_timeout=%d errno=%d\n",result,error);if(result!=-1 || error!=60)return 2;
    *__error()=321;result=__ulock_wait(0x01000001,&value,1,5000);error=*__error();
    printf("no_errno_mismatch=%d preserved_errno=%d\n",result,error);if(result || error!=321)return 3;
    pthread_t thread;if(pthread_create(&thread,0,worker,0))return 4;
    while(!atomic_load(&entered))usleep(1000);usleep(10000);
    atomic_store(&value,1);*__error()=456;
    result=__ulock_wake(0x01000001,&value,0);error=*__error();
    if(pthread_join(thread,0))return 5;
    printf("real_wake=%d preserved_errno=%d worker_result=%d worker_errno=%d\n",result,error,worker_result,worker_error);
    return result || error!=456 || worker_result || worker_error!=123;
}
