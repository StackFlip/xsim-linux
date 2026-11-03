/* InstalledContentLibrary's actual catalog enumeration request, 0x3fb4.
 * No SDK structures: independently decode the documented XNU packed layout.
 * File IDs/device/mtime are supplemental fstatat observations: this scanner
 * does not request them in its bulk records. */
#include <stddef.h>
#include <stdint.h>
extern int open(const char *,int,...), close(int), fstatat(int,const char *,void *,int);
extern int printf(const char *,...), putchar(int), *__error(void);
extern int getattrlistbulk(int,const void *,void *,size_t,uint64_t);
extern void *memcpy(void *,const void *,size_t);
struct attrs {uint16_t count,reserved;uint32_t common,vol,dir,file,fork;};
static uint32_t word(const unsigned char *p) {uint32_t v;memcpy(&v,p,4);return v;}
static uint64_t wide(const unsigned char *p) {uint64_t v;memcpy(&v,p,8);return v;}
static void string(const char *s)
{
    putchar('"');
    for(;*s;s++) {
        unsigned char c=(unsigned char)*s;
        if(c=='"' || c=='\\')putchar('\\');
        if(c<32)printf("\\u%04x",c);else putchar(c);
    }
    putchar('"');
}
static int scan(const char *path)
{
    struct attrs a={5,0,0xa0000009U,0,6,0,0};
    int fd=open(path,0x100000); /* Darwin O_DIRECTORY, read-only. */
    if(fd<0){printf("{\"kind\":\"open-error\",\"errno\":%d,\"path\":",*__error());string(path);printf("}\n");return 1;}
    unsigned total=0,errors=0,batches=0;int status=0;
    for(;;) {
        unsigned char buffer[16384];
        int n=getattrlistbulk(fd,&a,buffer,sizeof(buffer),0);
        if(n<0){printf("{\"kind\":\"bulk-error\",\"errno\":%d,\"entry\":%u}\n",*__error(),total);status=1;break;}
        if(!n)break;
        size_t pos=0;batches++;
        for(int i=0;i<n;i++) {
            if(pos+36>sizeof(buffer)){status=2;break;}
            const unsigned char *r=buffer+pos;uint32_t bytes=word(r),common=word(r+4),dirs=word(r+12);
            size_t off=24;uint32_t error=0,type=0,children=0,mount=0;
            if(bytes<36 || bytes>sizeof(buffer)-pos || common&~a.common || word(r+8) || dirs&~6U || word(r+16) || word(r+20)){status=2;break;}
            if(common&0x20000000){error=word(r+off);off+=4;}
            if(!(common&1) || off+8>bytes){status=2;break;}
            int32_t delta=(int32_t)word(r+off);uint32_t length=word(r+off+4);
            if(delta<8 || !length || (uint64_t)off+(uint32_t)delta+length>bytes){status=2;break;}
            const char *name=(const char *)r+off+delta;
            if(name[length-1]){status=2;break;}
            off+=8;
            if(common&8){if(off+4>bytes){status=2;break;}type=word(r+off);off+=4;}
            if(dirs&2){if(off+4>bytes){status=2;break;}children=word(r+off);off+=4;}
            if(dirs&4){if(off+4>bytes){status=2;break;}mount=word(r+off);off+=4;}
            unsigned char st[144];int sr=fstatat(fd,name,st,0x20);int se=sr?*__error():0;
            printf("{\"kind\":\"record\",\"path\":");string(path);printf(",\"name\":");string(name);
            printf(",\"returned\":[%u,0,%u,0,0],\"type\":%u,\"error\":%u,\"children\":%u,\"mount\":%u,\"stat_errno\":%d",common,dirs,type,error,children,mount,se);
            if(!sr)printf(",\"stat_fileid\":%llu,\"stat_device\":%u,\"stat_mode\":%u,\"stat_mtime\":[%lld,%lld]",(unsigned long long)wide(st+8),word(st),(unsigned)(st[4]|st[5]<<8),(long long)wide(st+48),(long long)wide(st+56));
            printf("}\n");total++;if(error || sr)errors++;pos+=bytes;
        }
        if(status)break;
    }
    printf("{\"kind\":\"summary\",\"path\":");string(path);
    printf(",\"records\":%u,\"errors\":%u,\"batches\":%u,\"status\":%d,\"eof\":%s}\n",total,errors,batches,status,status?"false":"true");
    if(close(fd))return 1;
    return status || errors;
}
int main(int argc,char **argv)
{
    if(argc<2)return 2;
    int status=0;
    for(int i=1;i<argc;i++)status|=scan(argv[i]);
    return status;
}
