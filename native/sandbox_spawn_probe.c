/* Original public spawn must carry actual no-profile state through both
 * the legacy backend and the role/apptype compatibility backend. */
#include <stdint.h>
extern int printf(const char *,...),fflush(void *),getpid(void),*__error(void);
extern int posix_spawn(int *,const char *,const void *,const void *,char *const *,char *const *);
extern int posix_spawnattr_init(void *),posix_spawnattr_destroy(void *);
extern int posix_spawnattr_setprocesstype_np(void *,int);
extern int posix_spawnattr_set_darwin_role_np(const void *,uint64_t);
extern int waitpid(int,int *,int);
extern void *dlopen(const char *,int),*dlsym(void *,const char *);
extern char **environ;
typedef int (*check_fn)(int,const char *,int,...);
int main(int argc,char **argv)
{
    if(argc!=2)return 90;
    void *library=dlopen("/usr/lib/system/libsystem_sandbox.dylib",2);
    check_fn check=library?(check_fn)dlsym(library,"sandbox_check"):0;
    if(!check)return 91;
    for(int mode=0;mode<2;mode++) {
        void *attr=0;
        if(mode && (posix_spawnattr_init(&attr) ||
                    posix_spawnattr_setprocesstype_np(&attr,0x100) ||
                    posix_spawnattr_set_darwin_role_np(&attr,2)))return 92;
        char *arguments[]={argv[1],"--spawn-child",0};
        int child=-1,status=-1;
        int result=posix_spawn(&child,argv[1],0,mode?&attr:0,arguments,environ);
        if(mode && posix_spawnattr_destroy(&attr))return 93;
        printf("sandbox_public_spawn mode=%d result=%d actual_child_pid=%d\n",mode,result,child);fflush(0);
        if(result || child<=0)return 94;
        int waited=waitpid(child,&status,0);
        printf("sandbox_public_spawn_reaped mode=%d actual_child_pid=%d waited=%d status=%d\n",mode,child,waited,status);fflush(0);
        if(waited!=child || status)return 95;
    }
    *__error()=0;
    int lookup=check(getpid(),"mach-lookup",0x40000002,"com.apple.runningboard"),lookup_errno=*__error();
    *__error()=0;int confinement=check(getpid(),0,0),confinement_errno=*__error();
    printf("actual_public_posix_spawn_none_children=2 parent_lookup=%d errno=%d parent_confinement=%d errno=%d\n",lookup,lookup_errno,confinement,confinement_errno);fflush(0);
    return lookup || lookup_errno || confinement || confinement_errno;
}
