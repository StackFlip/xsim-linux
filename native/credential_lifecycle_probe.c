/* Public credential, fork/exec and target-metadata regression. */
#include <stdint.h>
extern int fflush(void *),snprintf(char *,unsigned long,const char *,...),open(const char *,int,...);
extern char *strrchr(const char *,int);
extern long strtol(const char *,char **,int);
extern int printf(const char *,...),getpid(void),getppid(void),fork(void),pipe(int *),close(int),waitpid(int,int *,int),execv(const char *,char *const *),strcmp(const char *,const char *);
extern unsigned getuid(void),geteuid(void),getgid(void),getegid(void);
extern int setuid(unsigned),seteuid(unsigned),setgid(unsigned),setegid(unsigned),setreuid(unsigned,unsigned),setregid(unsigned,unsigned),proc_pidinfo(int,int,uint64_t,void *,int),*__error(void);
extern long syscall(long,...);
extern long read(int,void *,unsigned long),write(int,const void *,unsigned long);
extern void _exit(int),pthread_exit(void *);
extern int pthread_create(void **,const void *,void *(*)(void *),void *),usleep(unsigned);
struct info {uint32_t pid,ppid,pgid,status;char command[16];uint32_t flags,uid,gid,ruid,rgid,suid,sgid,reserved;};
static int failed;
#define CHECK(x) do{if(!(x)){printf("FAIL line=%d expression=%s errno=%d\n",__LINE__,#x,*__error());fflush(0);failed++;}}while(0)
static struct info observe(int pid){struct info b={0};int r=proc_pidinfo(pid,13,1,&b,sizeof(b));CHECK(r==64);CHECK(b.pid==(unsigned)pid);return b;}
static int control[2];
/* End the real Linux leader only. Darling host pthread_exit may park it.
 * The surviving real pthread and public proc_pidinfo query test the backend. */
static void exit_linux_leader(void)
{__asm__ volatile("syscall" : : "a"(60L),"D"(0L) : "rcx","r11","memory");__builtin_unreachable();}
static void *survivor(void *unused){(void)unused;char stat[1024]={0};int fd=open("/proc/self/stat",0);long n=read(fd,stat,sizeof(stat)-1);close(fd);int native_pid=n>0?(int)strtol(stat,0,10):0;write(control[1],&native_pid,sizeof(native_pid));usleep(3000000);_exit(0);return 0;}
int main(int argc,char **argv)
{
 if(argc==2&&!strcmp(argv[1],"exec")){
  struct info b=observe(getpid());CHECK(getuid()==1001&&geteuid()==1002);CHECK(b.ruid==1001&&b.uid==1002&&b.suid==1002);CHECK(!(b.flags&0x100));CHECK(seteuid(0)==-1&&*__error()==1);return failed?1:0;
 }
 CHECK(getuid()==0&&geteuid()==0);struct info initial=observe(getpid());CHECK(initial.uid==0&&initial.suid==0);
 int child=fork();CHECK(child>=0);
 if(child==0){
  CHECK(setgid(10)==0);CHECK(setegid(20)==0);CHECK(seteuid(1000)==0);
  struct info b=observe(getpid());CHECK(b.ruid==0&&b.uid==1000&&b.suid==0&&b.rgid==10&&b.gid==20&&b.sgid==10);CHECK(b.flags&0x100);
  CHECK(setuid(2000)==-1&&*__error()==1);CHECK(setegid(30)==-1&&*__error()==1);
  CHECK(setegid(10)==0);CHECK(seteuid(0)==0);CHECK(syscall(126,1001U,0U)==0);CHECK(seteuid(1002)==0);
  b=observe(getpid());CHECK(b.ruid==1001&&b.uid==1002&&b.suid==0);
  int grand=fork();CHECK(grand>=0);if(!grand){struct info c=observe(getpid());CHECK(c.ruid==1001&&c.uid==1002&&c.suid==0);_exit(failed?1:0);}int st=0;CHECK(waitpid(grand,&st,0)==grand&&st==0);
  if(failed)_exit(1);char *args[]={argv[0],"exec",0};execv(argv[0],args);_exit(2);
 }
 int st=0;CHECK(waitpid(child,&st,0)==child&&st==0);CHECK(getuid()==0&&geteuid()==0&&getgid()==initial.gid);
 child=fork();if(!child){CHECK(setuid(1000)==0);CHECK(seteuid(0)==-1&&*__error()==1);CHECK(setuid(0)==-1&&*__error()==1);_exit(failed?1:0);}CHECK(waitpid(child,&st,0)==child&&st==0);
 CHECK(pipe(control)==0);child=fork();CHECK(child>=0);if(!child){close(control[0]);void *thread=0;CHECK(pthread_create(&thread,0,survivor,0)==0);exit_linux_leader();}
 close(control[1]);int native_pid=0;CHECK(read(control[0],&native_pid,sizeof(native_pid))==sizeof(native_pid)&&native_pid>0);usleep(200000);char path[80],stat[1024]={0};snprintf(path,sizeof(path),"/proc/%d/stat",native_pid);int fd=open(path,0);CHECK(fd>=0);long bytes=read(fd,stat,sizeof(stat)-1);CHECK(bytes>0);close(fd);char *end=strrchr(stat,')');CHECK(end&&end[1]==' '&&end[2]=='Z');struct info live=observe(child);CHECK(live.status!=5);CHECK(live.ppid==(unsigned)getpid());CHECK(waitpid(child,&st,0)==child&&st==0);close(control[0]);
 printf("credential_lifecycle failures=%d real=%u effective=%u leader_linux_state=%c surviving_process_status=%u\n",failed,getuid(),geteuid(),end?end[2]:'?',live.status);return failed?1:0;
}
