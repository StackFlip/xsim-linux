/* Authored public Darwin signal/fork fixture. No Apple image is modified. */
extern int printf(const char *, ...), fflush(void *), getpid(void), kill(int,int);
extern int fork(void), waitpid(int,int *,int);
extern void _exit(int);
extern long read(int,void *,unsigned long);
extern int __linux_syscall(int,long,long,long,long,long,long);
int main(void)
{
    int tgid=__linux_syscall(39,0,0,0,0,0,0);
    int tid=__linux_syscall(186,0,0,0,0,0,0);
    printf("{\"ready\":true,\"darwin_pid\":%d,\"linux_tgid\":%d,\"linux_tid\":%d,\"linux_pgid\":%d,\"linux_sid\":%d}\n",
        getpid(),tgid,tid,__linux_syscall(111,0,0,0,0,0,0),__linux_syscall(124,0,0,0,0,0,0));
    fflush(0);
    char action=0;if(read(0,&action,1)!=1)return 91;
    if(action=='T'){int r=kill(getpid(),15);printf("{\"kill_return\":%d}\n",r);fflush(0);read(0,&action,1);return 92;}
    if(action=='L'){
        /* Direct per-task Linux control bypasses the Darwin handler explicitly.
         * Linux rt_sigaction layout, default disposition; no alternate handler. */
        struct {unsigned long handler,flags,restorer,mask;} sa={0,0,0,0};
        int r=__linux_syscall(13,15,(long)&sa,0,8,0,0);
        if(r)return 93;
        __linux_syscall(234,tgid,tid,15,0,0,0);return 94;
    }
    if(action=='S'){kill(getpid(),18);if(read(0,&action,1)!=1||action!='Q')return 95;return 0;}
    if(action=='F'){
        int child=fork();if(child<0)return 96;if(!child)_exit(37);
        int status=-1;int waited=waitpid(child,&status,0);
        printf("{\"darwin_child\":%d,\"darwin_waited\":%d,\"raw_wait_status\":%d}\n",child,waited,status);fflush(0);
        return waited==child&&status==(37<<8)?0:97;
    }
    return 98;
}
