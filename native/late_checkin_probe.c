/* The server observer pauses the genuine child's Checkin call after Call
 * registration. The controller kills its genuine parent before resuming it. */
extern int printf(const char *,...),fflush(void *),fork(void),getpid(void),waitpid(int,int *,int);
extern long __linux_syscall(long,long,long,long,long,long,long);
extern void _exit(int);
struct timespec {long sec,nsec;};
int main(void)
{
    long linux_pid=__linux_syscall(39,0,0,0,0,0,0);
    printf("late_checkin_parent_linux_pid=%ld darwin_pid=%d\n",linux_pid,getpid());fflush(0);
    struct timespec interval={4,0};
    __linux_syscall(35,(long)&interval,0,0,0,0,0);
    int child=fork();
    if(child<0)return 1;
    if(!child) {
        int actual=getpid();
        printf("actual_child_checkin_completed=1 child_darwin_pid=%d\n",actual);fflush(0);
        _exit(0);
    }
    int status=0;
    if(waitpid(child,&status,0)!=child||status)return 2;
    printf("ordinary_live_parent_checkin_and_wait_cleanup=1\n");fflush(0);
    return 0;
}
