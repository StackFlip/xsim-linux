#include <stdint.h>
#include <stddef.h>
extern long write(int,const void *,size_t);
static long linux_call(long number,long argument,long second,long third)
{
    long result;
    __asm__ volatile("syscall":"=a"(result):"a"(number),"D"(argument),"S"(second),"d"(third):"rcx","r11","memory");
    return result;
}
extern int printf(const char *,...);
extern int snprintf(char *,size_t,const char *,...);
extern char *mkdtemp(char *);
extern int mkdir(const char *,unsigned short);
extern int chmod(const char *,unsigned short);
extern int open(const char *,int,...);
extern int close(int);
extern int unlink(const char *);
extern int rmdir(const char *);
extern int fork(void);
extern void _exit(int);
extern int waitpid(int,int *,int);
extern int setuid(unsigned);
extern unsigned getuid(void);
extern int getattrlist(const char *,void *,void *,size_t,unsigned long);
extern int *__error(void);
struct attrs {uint16_t count,reserved;uint32_t common,volume,directory,file,fork;};
extern long xsim_sys_getattrlistat(int,const char *,const struct attrs *,void *,size_t,unsigned long);
int main(void)
{
    char dir[]="/tmp/xsim-fullpath-permissions.XXXXXX",file[512],blocked[512],hidden[512];
    if(!mkdtemp(dir)||chmod(dir,0755))return 1;
    snprintf(file,sizeof(file),"%s/unreadable",dir);snprintf(blocked,sizeof(blocked),"%s/blocked",dir);snprintf(hidden,sizeof(hidden),"%s/blocked/hidden",dir);
    int f=open(file,0x602,0000);if(f<0||close(f)||mkdir(blocked,0000))return 2;
    int child=fork();if(child<0)return 3;
    if(!child) {
        struct attrs a={5,0,0x08000000,0,0,0,0};char b[4120];
        /* Warm namespace before changing only this child's real Linux VFS
         * identity. Public BSD wrapper RPC uses a root-only transport path,
         * so this control calls the raw adapter and tests actual VFS errors. */
        if(getattrlist(file,&a,b,sizeof(b),0))_exit(4);
        int readable=open(file,0);if(readable<0)_exit(10);
        char procpath[64],hostpath[4096];snprintf(procpath,sizeof(procpath),"/proc/self/fd/%d",readable);
        long hostlength=linux_call(89,(long)procpath,(long)hostpath,sizeof(hostpath)-1);
        if(hostlength<0||hostlength>=4095||close(readable))_exit(11);
        hostpath[hostlength]=0;
        long before=linux_call(102,0,0,0), previous=linux_call(122,65534,0,0), after=linux_call(122,-1,0,0);
        long metadata=xsim_sys_getattrlistat(-2,file,&a,b,sizeof(b),0);
        long data=linux_call(2,(long)hostpath,0,0);
        long denial=xsim_sys_getattrlistat(-2,hidden,&a,b,sizeof(b),0);
        linux_call(122,0,0,0);
        if(linux_call(122,-1,0,0)!=0)linux_call(60,9,0,0);
        char report[240];int length=snprintf(report,sizeof(report),"raw_adapter actual_linux_uid=%ld previous_fsuid=%ld measured_fsuid=%ld metadata=%ld data_open=%ld hidden_lookup=%ld restored_fsuid=0\n",before,previous,after,metadata,data,denial);
        write(1,report,(size_t)length);
        if(previous||after!=65534||metadata||data!=-13||denial!=-13)_exit(5);
        _exit(0);
    }
    int status=-1,result=waitpid(child,&status,0);
    printf("permission_child=%d waited=%d status=%d metadata_without_data_read_and_search_denial=%d\n",child,result,status,result==child&&status==0);
    if(chmod(blocked,0700)||rmdir(blocked)||unlink(file)||rmdir(dir))return 8;
    return result!=child||status;
}
