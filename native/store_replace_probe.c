/* Original CSI preflight tuple, followed by real Darwin atomic replacement.
 * The host fixture compiles this same probe against the production producers. */
#include <stdint.h>
#include <stddef.h>
extern int open(const char *,int,...),close(int),unlink(const char *);
extern long write(int,const void *,size_t);
extern int printf(const char *,...),snprintf(char *,size_t,const char *,...),*__error(void);
extern void *memcpy(void *,const void *,size_t),*memset(void *,int,size_t);
extern int getattrlist(const char *,const void *,void *,size_t,unsigned long);
extern int renamex_np(const char *,const char *,unsigned);
extern int fstatat(int,const char *,void *,int);
struct store_attrs {uint16_t count,reserved;uint32_t common,vol,dir,file,fork;};
static uint64_t inode(const char *path)
{
    unsigned char st[144];uint64_t value=0;
    if(fstatat(-2,path,st,0x20))return 0;
    memcpy(&value,st+8,8);return value;
}
static int create(const char *path,const char *bytes,size_t size)
{
    int fd=open(path,0xa02,0600); /* O_RDWR|O_CREAT|O_EXCL */
    if(fd<0)return -1;
    int rc=write(fd,bytes,size)==(long)size?0:-1;
    if(close(fd))rc=-1;
    return rc;
}
int main(int argc,char **argv)
{
    if(argc!=2)return 2;
    char a[4096],b[4096];
    if(snprintf(a,sizeof(a),"%s/store",argv[1])>=(int)sizeof(a) ||
       snprintf(b,sizeof(b),"%s/temporary",argv[1])>=(int)sizeof(b))return 2;
    if(create(a,"existing data",13))return 3;
    if(create(b,"replacement data with payload",29)){unlink(a);return 3;}
    struct store_attrs attrs={5,0,0xd7dfde0dU,0,5,0x3601,0x350};
    unsigned char record[1310];memset(record,0xa5,sizeof(record));
    int rc=getattrlist(a,&attrs,record,sizeof(record),0x25),error=rc?*__error():0;
    printf("PREFLIGHT result=%d errno=%d capacity=1310 options=0x25 record=",rc,error);
    for(size_t i=0;i<sizeof(record);i++)printf("%02x",record[i]);
    printf("\n");
    uint64_t before_a=inode(a),before_b=inode(b);
    int swap=renamex_np(b,a,2),swap_error=swap?*__error():0;
    uint64_t after_a=inode(a),after_b=inode(b);
    int pass=!swap && before_a && before_b && before_a!=before_b &&
             before_a==after_b && before_b==after_a;
    printf("SWAP result=%d errno=%d before=%llu,%llu after=%llu,%llu pass=%d\n",
           swap,swap_error,(unsigned long long)before_a,(unsigned long long)before_b,
           (unsigned long long)after_a,(unsigned long long)after_b,pass);
    int cleanup=unlink(a)|unlink(b);
    printf("SUMMARY component_only=1 cleanup=%d pass=%d\n",cleanup,!rc && pass && !cleanup);
    return rc || !pass || cleanup;
}
