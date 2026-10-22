/* Bind AF_UNIX sockets at names shaped like a per-user launchd socket:
 * mkdtemp under /tmp (a symlink to /private/tmp) and under /private/tmp,
 * then bind "<dir>/sock". Reports each result and errno and removes what
 * it created. Public BSD calls only.
 */
#include <stddef.h>
extern int printf(const char *,...),fflush(void *);
extern char *mkdtemp(char *);
extern int socket(int,int,int),bind(int,const void *,unsigned),close(int),unlink(const char *),rmdir(const char *);
extern int getsockname(int,void *,unsigned *),getpid(void),*__error(void);
extern size_t strlen(const char *);
extern void *memset(void *,int,size_t),*memcpy(void *,const void *,size_t);
extern int snprintf(char *,size_t,const char *,...);
struct addr { unsigned char length,family;char path[104]; };
static int attempt(const char *base)
{
    char dir[96];snprintf(dir,sizeof dir,"%s/launchd-%d.XXXXXX",base,getpid());
    if(!mkdtemp(dir)){printf("name base=%s mkdtemp_errno=%d\n",base,*__error());fflush(0);return 1;}
    char path[104];snprintf(path,sizeof path,"%s/sock",dir);
    struct addr a;memset(&a,0,sizeof a);a.family=1;
    size_t n=strlen(path);memcpy(a.path,path,n+1);a.length=(unsigned char)(2+n+1);
    int fd=socket(1,1,0);
    int result=bind(fd,&a,a.length),error=result?*__error():0;
    struct addr got;memset(&got,0,sizeof got);unsigned size=sizeof got;
    int name=result?-1:getsockname(fd,&got,&size);
    printf("name base=%s guest=%s guest_length=%zu bind=%d errno=%d getsockname=%d returned=%s\n",
           base,path,n,result,error,name,name?"-":got.path);fflush(0);
    close(fd);if(!result)unlink(path);rmdir(dir);
    return result?2:0;
}
int main(void)
{
    int a=attempt("/tmp"),b=attempt("/private/tmp");
    printf("afunix_launchd_name_probe tmp=%d private_tmp=%d\n",a,b);fflush(0);
    return 0;
}
