/* Original libc/raw/numeric boot UUID contract against an externally recorded
 * Linux kernel boot_id. No fixture-generated or adapter-supplied expected ID. */
#include <stddef.h>
#include <stdint.h>
extern int printf(const char *,...),snprintf(char *,size_t,const char *,...),fflush(void *);
extern int strcmp(const char *,const char *),atoi(const char *),getpid(void),fork(void),waitpid(int,int *,int);
extern int execve(const char *,char *const *,char *const *),*__error(void);
extern void _exit(int) __attribute__((noreturn));
extern int sysctlbyname(const char *,void *,size_t *,void *,size_t),__sysctlbyname(const char *,size_t,void *,size_t *,void *,size_t);
extern int sysctlnametomib(const char *,int *,size_t *),sysctl(const int *,unsigned int,void *,size_t *,void *,size_t);
extern int __sysctl(const int *,unsigned int,void *,size_t *,void *,size_t);
extern char **environ;
struct image_info {const char *path;const void *base;const char *symbol;const void *address;};
extern int dladdr(const void *,struct image_info *);
static const char property[]="kern.bootsessionuuid";
static int mib[2];
#ifdef XSIM_SIMULATOR
static int original_libc(void) {
    struct image_info image={0};static const unsigned char expected[16]={XSIM_APPLE_LIBC_UUID};
    if(!dladdr((const void *)printf,&image))return 0;
    const unsigned char *header=image.base,*cursor=header+32;
    if(*(const uint32_t *)header!=0xfeedfacfU)return 0;
    uint32_t commands=*(const uint32_t *)(header+16);
    for(uint32_t i=0;i<commands;i++) {
        uint32_t kind=*(const uint32_t *)cursor,size=*(const uint32_t *)(cursor+4);
        if(size<8)return 0;
        if(kind==0x1b){for(int j=0;j<16;j++)if(cursor[8+j]!=expected[j])return 0;return 1;}
        cursor+=size;
    }
    return 0;
}
#endif
static int equal_uuid(const char *a,const char *b) {
    for(int i=0;i<36;i++) {
        char x=a[i],y=b[i];if(x>='A'&&x<='F')x+='a'-'A';if(y>='A'&&y<='F')y+='a'-'A';
        if(x!=y||!x)return 0;
        if(i==8||i==13||i==18||i==23){if(x!='-')return 0;}
        else if(!((x>='0'&&x<='9')||(x>='a'&&x<='f')))return 0;
    }
    return !a[36]&&!b[36];
}
static int fetch(int route,void *value,size_t *size,void *replacement,size_t replacement_size) {
    if(route==0)return sysctlbyname(property,value,size,replacement,replacement_size);
    if(route==1)return sysctl(mib,2,value,size,replacement,replacement_size);
    return __sysctlbyname(property,sizeof(property)-1,value,size,replacement,replacement_size);
}
static int values(const char *expected) {
    size_t count=2;if(sysctlnametomib(property,mib,&count)||count!=2||mib[0]!=1)return 2;
    char baseline[37]={0};
    for(int route=0;route<3;route++) {
        size_t size=0;char value[38];for(int i=0;i<38;i++)value[i]='Z';
        if(fetch(route,0,&size,0,0)||size!=37)return 3;
        if(fetch(route,value,&size,0,0)||size!=37||value[36]||value[37]!='Z'||!equal_uuid(value,expected))return 4;
        if(!route){for(int i=0;i<37;i++)baseline[i]=value[i];}
        else if(strcmp(value,baseline))return 5;
        printf("actual_boot_uuid pid=%d route=%d mib=%d,%d size=%lu value=%s external_match=1\n",getpid(),route,mib[0],mib[1],(unsigned long)size,value);fflush(0);
    }
    return 0;
}
static int errors(void) {
    for(int route=0;route<3;route++) {
        char short_value[37];for(int i=0;i<37;i++)short_value[i]='S';size_t size=36;*__error()=0;
        int result=fetch(route,short_value,&size,0,0),error=*__error();
        if(result!=-1||error!=12||size)return 10;
        for(int i=0;i<37;i++)if(short_value[i]!='S')return 11;
        size=37;*__error()=0;if(fetch(route,(void *)8,&size,0,0)!=-1||*__error()!=14)return 12;
        * __error()=0;if(fetch(route,0,(size_t *)8,0,0)!=-1||*__error()!=14)return 13;
        size=37;*__error()=0;if(fetch(route,short_value,&size,"x",1)!=-1||*__error()!=1)return 14;
        printf("actual_error_contract route=%d short_ENOMEM12_length0_unchanged=1 pointer_EFAULT14=1 readonly_EPERM1=1\n",route);fflush(0);
    }
    size_t size=37;*__error()=0;
    if(__sysctlbyname((const char *)8,sizeof(property)-1,0,&size,0,0)!=-1||*__error()!=14)return 15;
    * __error()=0;if(__sysctl((const int *)8,2,0,&size,0,0)!=-1||*__error()!=14)return 16;
    return 0;
}
int main(int argc,char **argv) {
#ifdef XSIM_SIMULATOR
    if(!original_libc())return 90;
#endif
    if(argc==4&&!strcmp(argv[1],"child")) {
        if(getpid()!=atoi(argv[3]))return 91;
        int result=values(argv[2]);printf("actual_exec_child pid=%d result=%d\n",getpid(),result);fflush(0);return result;
    }
    if(argc!=2||!equal_uuid(argv[1],argv[1]))return 92;
    int result=values(argv[1]);if(result)return result;
    if((result=errors()))return result;
    int child=fork(),status=-1;if(child<0)return 20;
    if(!child)_exit(values(argv[1]));
    if(waitpid(child,&status,0)!=child||status)return 21;
    printf("actual_fork_child=%d reaped_status=%d\n",child,status);fflush(0);
    child=fork();if(child<0)return 22;
    if(!child) {
        char pid[24];snprintf(pid,sizeof(pid),"%d",getpid());char *args[]={argv[0],"child",argv[1],pid,0};
        execve(argv[0],args,environ);_exit(23);
    }
    status=-1;if(waitpid(child,&status,0)!=child||status)return 24;
    printf("actual_exec_child=%d reaped_status=%d boot_uuid_contract_passed=1\n",child,status);fflush(0);
    return values(argv[1]);
}
