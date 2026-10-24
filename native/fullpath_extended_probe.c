/* The original ContainerManagerCommon request at VM 0x3007 uses these
 * attributes, capacity 0x40f and FSOPT_ATTR_CMN_EXTENDED. */
#include <stddef.h>
#include <stdint.h>
extern int getattrlist(const char *,void *,void *,size_t,unsigned long);
extern int getattrlistat(int,const char *,void *,void *,size_t,unsigned long);
extern int printf(const char *,...);
extern int *__error(void);
extern int strcmp(const char *,const char *);
extern int memcmp(const void *,const void *,size_t);
extern void *dlopen(const char *,int);
extern void *dlsym(void *,const char *);
extern char *dlerror(void);
struct attrs {uint16_t count,reserved;uint32_t common,volume,directory,file,fork;};
int main(int argc,char **argv)
{
    if(argc!=3)return 2;
    int baseline=!strcmp(argv[1],"baseline"), checks=0;
    const char *path=argv[2];
    struct attrs a={5,0,0x08000000,0,0,0,0};
    union {uint32_t words[260];unsigned char bytes[1040];} plain={0},extended={0};
    int result=getattrlist(path,&a,plain.bytes,0x40f,0);
    printf("request count=5 common=08000000 volume=0 directory=0 file=0 fork=0 capacity=1039 path=%s\n",path);
    printf("plain result=%d errno=%d path=%s\n",result,*__error(),result?"":(char *)plain.bytes+12);
    if(result)return 3;
    unsigned total=plain.words[0];
    if(total>0x40f||plain.words[1]!=8)return 4;
    for(unsigned long option=0x20;option<=0x25;option++) {
        if(option&2)continue;
        *__error()=0;
        result=getattrlist(path,&a,extended.bytes,0x40f,option);
        int error=*__error();
        int equal=!result&&!memcmp(plain.bytes,extended.bytes,total);
        printf("extended options=0x%lx result=%d errno=%d byte_equal=%d path=%s\n",option,result,error,equal,result?"":(char *)extended.bytes+12);
        if(baseline?(result!=-1||error!=45):(!equal))return 5;
        checks++;
    }
    void *handle=dlopen("/usr/lib/system/libsystem_containermanager.dylib",2);
    int (*original)(const char *,char *,size_t)=handle?dlsym(handle,"container_realpath"):0;
    if(!original) {
        handle=dlopen("/System/Library/PrivateFrameworks/ContainerManagerCommon.framework/ContainerManagerCommon",2);
        original=handle?dlsym(handle,"container_realpath"):0;
    }
    if(original) {
        char output[1040]={0};*__error()=0;
        result=original(path,output,sizeof(output));
        int error=*__error();
        printf("original container_realpath reachable=1 result=%d errno=%d path=%s\n",result,error,output);
        if(baseline?(result!=-1||error!=45):(result||strcmp(output,(char *)plain.bytes+12)))return 6;
        checks++;
    } else printf("original container_realpath reachable=0 dlerror=%s\n",dlerror());
    if(!baseline) {
        result=getattrlistat(-2,path,&a,extended.bytes,0x40f,0x20);
        if(result||memcmp(plain.bytes,extended.bytes,total))return 7;
        checks++;
        for(unsigned bit=0;bit<32;bit++) {
            unsigned long option=1UL<<bit;
            if(option&0x25)continue;
            result=getattrlist(path,&a,extended.bytes,0x40f,0x20|option);
            printf("refused options=0x%lx result=%d errno=%d\n",0x20|option,result,*__error());
            if(result!=-1||*__error()!=45)return 8;
            checks++;
        }
        for(unsigned bit=0;bit<32;bit++) {
            a.fork=1U<<bit;
            result=getattrlist(path,&a,extended.bytes,0x40f,0x20);
            if(result!=-1||*__error()!=45)return 9;
            checks++;
        }
        a.fork=0;
        result=getattrlist("/xsim-missing-extended-fullpath",&a,extended.bytes,0x40f,0x20);
        if(result!=-1||*__error()!=2)return 10;
        checks++;
        result=getattrlist(path,&a,(void *)1,0x40f,0x20);
        if(result!=-1||*__error()!=14)return 11;
        checks++;
    }
    printf("fullpath_extended checks=%d failures=0 mode=%s\n",checks,argv[1]);
    return 0;
}
