/* Actual public proc_terminate ABI and process lifecycle, using original
 * simulator libraries. Children enter separate sessions to contain the
 * accepted client's legacy default-fatal signal redelivery behavior. */
#include <stdint.h>
#include <stddef.h>
extern int printf(const char*,...),fflush(void*),strcmp(const char*,const char*);
extern int getpid(void),setsid(void),kill(int,int),waitpid(int,int*,int),usleep(unsigned);
extern int pipe(int*),close(int),proc_terminate(int,int*),seteuid(unsigned),setuid(unsigned);
extern long read(int,void*,unsigned long),write(int,const void*,unsigned long);
extern int posix_spawn(int*,const char*,const void*,const void*,char*const*,char*const*);
extern char **environ;
extern int *__error(void);
extern void _exit(int) __attribute__((noreturn));
struct action {void(*handler)(int);unsigned mask;int flags;};
extern int sigaction(int,const struct action*,struct action*);
static volatile int received;
static void term(int s){received=s;}
static int expect(const char* name,int pid,int error,int output) {
    int selected=1234;*__error()=0;int r=proc_terminate(pid,&selected);
    printf("%s pid=%d return=%d selected=%d errno=%d\n",name,pid,r,selected,*__error());fflush(0);
    return r!=error||selected!=output;
}
int main(int argc,char** argv) {
    if(argc>1&&(!strcmp(argv[1],"child")||!strcmp(argv[1],"default"))) {
        if(setsid()<0)return 31;
        struct action a={.handler=!strcmp(argv[1],"child")?term:0};
        if(sigaction(15,&a,0))return 32;
        unsigned mask=1U<<14;extern int sigprocmask(int,const unsigned*,unsigned*);
        if(sigprocmask(2,&mask,0))return 33;
        int pid=getpid();printf("child_ready pid=%d\n",pid);fflush(0);
        /* fd 1 is shared evidence; readiness has its own inherited fd. */
        int fd=argv[2][0]-'0';if(write(fd,"R",1)!=1)return 34;close(fd);
        while(!received)usleep(10000);
        printf("child_received pid=%d signal=%d\n",pid,received);fflush(0);return 42;
    }
    if(argc<2)return 2;
    int failures=0;
    failures+=expect("invalid-zero",0,22,1234);
    failures+=expect("invalid-negative",-1,22,1234);
    failures+=expect("absent",2000000000,3,1234);
    failures+=expect("self",getpid(),1,1234);
    failures+=expect("init",1,1,1234);
    failures+=proc_terminate(getpid(),0)!=22;
    int ready[2];if(pipe(ready)||ready[1]>9)return 3;
    char fd[2]={(char)('0'+ready[1]),0};int child=0,peer=0;
    char* args[]={argv[1],"child",fd,0};
    if(posix_spawn(&child,argv[1],0,0,args,environ))return 4;
    char b;if(read(ready[0],&b,1)!=1)return 5;
    if(posix_spawn(&peer,argv[1],0,0,args,environ))return 6;
    if(read(ready[0],&b,1)!=1)return 7;
    failures+=expect("success",child,0,15);
    int status=-1;int waited=waitpid(child,&status,0);
    printf("child_wait pid=%d result=%d status=%d exit=%d\n",child,waited,status,status>>8);fflush(0);
    failures+=waited!=child||status!=(42<<8);
    failures+=expect("stale",child,3,1234);
    failures+=kill(peer,0)!=0;
    failures+=kill(getpid(),0)!=0;
    int fatal=0;args[1]="default";
    if(posix_spawn(&fatal,argv[1],0,0,args,environ))return 11;
    if(read(ready[0],&b,1)!=1)return 12;
    failures+=expect("default-success",fatal,0,15);
    status=-1;waited=waitpid(fatal,&status,0);
    printf("default_wait pid=%d result=%d status=%d\n",fatal,waited,status);fflush(0);
    failures+=waited!=fatal||status!=15;
    /* The Darwin caller is privileged here; drop only its emulated effective
     * UID to exercise denial while its real UID still grants XNU permission.
     * Then change all its IDs to exercise an actual mismatch. */
    if(setuid(501))return 8;
    failures+=expect("permission-denied",peer,1,1234);
    failures+=kill(peer,0)!=0;
    printf("caller_and_peer_survive caller=%d peer=%d failures=%d\n",getpid(),peer,failures);fflush(0);
    /* Explicit authored cleanup, separate from the successful termination. */
    if(kill(peer,15))return 9;
    status=-1;waited=waitpid(peer,&status,0);
    printf("peer_cleanup_wait result=%d status=%d\n",waited,status);fflush(0);
    return failures?10:0;
}
