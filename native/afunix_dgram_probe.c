/* AF_UNIX contract of original launchd_sim's system-logger socket: exact
 * BSD sockaddr 106 bind of a service-shaped guest path, canonical unlink and
 * rebind across holder lifetimes, and XNU datagram overflow (a full receiver
 * rejects the datagram with ENOBUFS; the sender never waits). Streams must keep
 * their waiting semantics. Our own diagnostic program; no Apple file is
 * read or modified. */
#include <stddef.h>
#include <stdint.h>
extern int printf(const char *,...),snprintf(char *,size_t,const char *,...),fflush(void *);
extern void *memset(void *,int,size_t),*memcpy(void *,const void *,size_t);
extern int memcmp(const void *,const void *,size_t),strcmp(const char *,const char *),atoi(const char *);
extern size_t strlen(const char *);
extern int socket(int,int,int),bind(int,const void *,unsigned),connect(int,const void *,unsigned);
extern int getsockname(int,void *,unsigned *),socketpair(int,int,int,int *);
extern long sendto(int,const void *,size_t,int,const void *,unsigned),send(int,const void *,size_t,int);
extern long recv(int,void *,size_t,int),sendmsg(int,const void *,int),read(int,void *,size_t),write(int,const void *,size_t);
extern int close(int),unlink(const char *),mkdir(const char *,unsigned),fcntl(int,int,...);
extern int fork(void),waitpid(int,int *,int),*__error(void);
extern unsigned alarm(unsigned),sleep(unsigned);
extern void _exit(int) __attribute__((noreturn));
struct timespec {long seconds,nanoseconds;};
extern int clock_gettime(int,struct timespec *);
struct addr {unsigned char length,family;char path[104];};
struct iovec {void *data;size_t size;};
struct msg {void *name;unsigned namelen;struct iovec *iov;int iovlen;void *control;unsigned controllen;int flags;};
#define CHECK(test,number) do {if(!(test)){printf("failure=%d line=%d errno=%d\n",number,__LINE__,*__error());fflush(0);return number;}}while(0)
#define F_GETFL 3
#define F_SETFL 4
#define O_NONBLOCK 4
#define MSG_DONTWAIT 0x80
static double now(void){struct timespec t;clock_gettime(6,&t);return t.seconds+t.nanoseconds/1e9;}
static const char *base="/private/var/tmp"; /* launchd_sim's directory */
static unsigned address(struct addr *a,const char *service,const char *leaf)
{
    memset(a,0,sizeof(*a));a->length=106;a->family=1;
    snprintf(a->path,sizeof(a->path),"%s/%s/%s",base,service,leaf);
    return (unsigned)strlen(a->path);
}
static void directory(const char *service)
{
    char path[192];snprintf(path,sizeof(path),"%s/%s",base,service);
    int made=mkdir(base,0755),error=made?*__error():0;
    printf("base=%s mkdir_base_result=%d errno=%d",base,made,error);
    made=mkdir(path,0755);printf(" mkdir_service_result=%d errno=%d\n",made,made?*__error():0);fflush(0);
}
/* bind SERVICE UNLINK HOLD: original launchd_sim's unlink-then-bind sequence. */
static int bind_case(const char *service,int unlink_first,unsigned hold)
{
    struct addr a;unsigned n=address(&a,service,"syslogsock");directory(service);
    if(unlink_first) {
        int result=unlink(a.path);
        printf("unlink_result=%d unlink_errno=%d\n",result,result?*__error():0);
    }
    int fd=socket(1,2,0);CHECK(fd>=0,1);
    int result=bind(fd,&a,106);
    printf("bind_result=%d bind_errno=%d guest_path_bytes=%u sockaddr_len=106\n",result,result?*__error():0,n);fflush(0);
    if(result)return 0;
    unsigned char out[110];memset(out,0xa5,sizeof(out));unsigned length=106;
    CHECK(!getsockname(fd,out,&length),2);
    printf("getsockname_length=%u getsockname_exact=%d\n",length,length==106 && !memcmp(out+2,a.path,n+1));
    int second=socket(1,2,0);CHECK(second>=0,3);
    int live=bind(second,&a,106);
    printf("live_second_bind_result=%d live_second_bind_errno=%d\n",live,live?*__error():0);fflush(0);
    close(second);
    if(hold)sleep(hold);
    return 0;
}
static int timed_failure(const char *label,long result,double elapsed,int expected)
{
    int error=result<0?*__error():0;
    printf("%s result=%ld errno=%d elapsed=%.3f\n",label,result,error,elapsed);fflush(0);
    CHECK(result==-1 && error==expected && elapsed<1.0,20);
    return 0;
}
/* overflow SERVICE: full receiver rejects without waiting, all variants. */
static int overflow_case(const char *service)
{
    struct addr a;address(&a,service,"syslogsock");directory(service);unlink(a.path);
    int receiver=socket(1,2,0),sender=socket(1,2,0),loose=socket(1,2,0);
    CHECK(receiver>=0 && sender>=0 && loose>=0,10);
    CHECK(!bind(receiver,&a,106) && !connect(sender,&a,106),11);
    int flags_before=fcntl(sender,F_GETFL);CHECK(flags_before>=0 && !(flags_before&O_NONBLOCK),12);
    unsigned char payload[96];unsigned accepted=0;double slowest=0,start;long result=0;
    for(;accepted<4096;accepted++) {
        memset(payload,(int)(accepted&0xff),sizeof(payload));memcpy(payload,&accepted,sizeof(accepted));
        struct iovec iov={payload,sizeof(payload)};struct msg message={0,0,&iov,1,0,0,0};
        start=now();result=sendmsg(sender,&message,0);double elapsed=now()-start;
        if(elapsed>slowest)slowest=elapsed;
        if(result!=(long)sizeof(payload))break;
    }
    int error=*__error();
    printf("connected_sendmsg accepted=%u result=%ld errno=%d slowest_call=%.3f\n",accepted,result,error,slowest);fflush(0);
    CHECK(result==-1 && error==55 && accepted>0 && slowest<1.0,13);
    int r;
    start=now();result=sendto(sender,payload,sizeof(payload),0,0,0);
    if((r=timed_failure("connected_sendto",result,now()-start,55)))return r;
    start=now();result=send(sender,payload,sizeof(payload),0);
    if((r=timed_failure("connected_send",result,now()-start,55)))return r;
    start=now();result=sendto(loose,payload,sizeof(payload),0,&a,106);
    if((r=timed_failure("unconnected_sendto",result,now()-start,55)))return r;
    struct iovec iov={payload,sizeof(payload)};struct msg named={&a,106,&iov,1,0,0,0};
    start=now();result=sendmsg(loose,&named,0);
    if((r=timed_failure("unconnected_sendmsg",result,now()-start,55)))return r;
    start=now();result=send(sender,payload,sizeof(payload),MSG_DONTWAIT);
    if((r=timed_failure("msg_dontwait_send",result,now()-start,55)))return r;
    CHECK(fcntl(sender,F_GETFL)==flags_before,14);
    CHECK(!fcntl(loose,F_SETFL,fcntl(loose,F_GETFL)|O_NONBLOCK),15);
    start=now();result=sendto(loose,payload,sizeof(payload),0,&a,106);
    if((r=timed_failure("nonblocking_descriptor_sendto",result,now()-start,55)))return r;
    CHECK(fcntl(loose,F_GETFL)&O_NONBLOCK,16);
    printf("blocking_flags_preserved=1 nonblocking_flag_preserved=1\n");fflush(0);
    /* Every accepted datagram arrives intact, in order; nothing else queued.
     * Drain through a non-blocking descriptor: the pinned Darling recvfrom
     * passes untranslated Darwin flags to Linux (recvfrom.c:34), so a recv
     * MSG_DONTWAIT reaches Linux as MSG_EOR and waits. */
    CHECK(!fcntl(receiver,F_SETFL,fcntl(receiver,F_GETFL)|O_NONBLOCK),17);
    for(unsigned i=0;i<accepted;i++) {
        unsigned char in[128];long got=recv(receiver,in,sizeof(in),0);
        if(!i){printf("first_drain_result=%ld\n",got);fflush(0);}
        unsigned sequence;memcpy(&sequence,in,sizeof(sequence));
        CHECK(got==(long)sizeof(payload) && sequence==i,17);
        for(unsigned j=sizeof(sequence);j<sizeof(payload);j++)CHECK(in[j]==(unsigned char)(i&0xff),17);
    }
    unsigned char extra[8];CHECK(recv(receiver,extra,sizeof(extra),0)==-1 && *__error()==35,18);
    CHECK(!fcntl(receiver,F_SETFL,fcntl(receiver,F_GETFL)&~O_NONBLOCK),18);
    printf("drain_complete=%u\n",accepted);fflush(0);
    unsigned marker=0xfeedfaceU;
    CHECK(send(sender,&marker,sizeof(marker),0)==(long)sizeof(marker),19);
    unsigned echoed=0;CHECK(recv(receiver,&echoed,sizeof(echoed),0)==(long)sizeof(echoed) && echoed==marker,19);
    printf("drained_payloads_exact=%u rejected_not_queued=1 resend_after_drain=1\n",accepted);
    close(loose);close(sender);close(receiver);CHECK(!unlink(a.path),21);
    printf("overflow_contract_passed=1\n");fflush(0);return 0;
}
/* stream: waiting semantics unchanged; nonblocking full stream keeps EAGAIN. */
static int stream_case(void)
{
    int pair[2];CHECK(!socketpair(1,1,0,pair),30);
    CHECK(!fcntl(pair[0],F_SETFL,fcntl(pair[0],F_GETFL)|O_NONBLOCK),31);
    static unsigned char block[65536];long total=0,result;
    while((result=send(pair[0],block,sizeof(block),0))>0)total+=result;
    printf("nonblocking_stream_full result=%ld errno=%d queued=%ld\n",result,*__error(),total);
    CHECK(result==-1 && *__error()==35 && total>0,32);
    close(pair[0]);close(pair[1]);
    CHECK(!socketpair(1,1,0,pair),33);
    int child=fork();CHECK(child>=0,34);
    if(!child) {
        close(pair[0]);sleep(1);long seen=0;unsigned char in[8192];
        for(;;){long got=read(pair[1],in,sizeof(in));if(got<=0)break;
            for(long i=0;i<got;i++)if(in[i]!=(unsigned char)((seen+i)*7))_exit(36);seen+=got;}
        _exit(seen==1048576?0:37);
    }
    close(pair[1]);
    static unsigned char big[1048576];for(long i=0;i<(long)sizeof(big);i++)big[i]=(unsigned char)(i*7);
    double start=now();long sent=0;
    while(sent<(long)sizeof(big)){result=send(pair[0],big+sent,sizeof(big)-sent,0);if(result<=0)break;sent+=result;}
    double elapsed=now()-start;close(pair[0]);int status=-1;CHECK(waitpid(child,&status,0)==child,35);
    printf("blocking_stream sent=%ld waited=%.3f child_status=%d\n",sent,elapsed,status);
    CHECK(sent==(long)sizeof(big) && elapsed>=0.8 && status==0,38);
    printf("stream_contract_passed=1\n");fflush(0);return 0;
}
int main(int argc,char **argv)
{
    alarm(40);
    if(argc>=4 && !strcmp(argv[argc-2],"--base")){base=argv[argc-1];argc-=2;}
    if(argc==5 && !strcmp(argv[1],"bind"))return bind_case(argv[2],atoi(argv[3]),(unsigned)atoi(argv[4]));
    if(argc==3 && !strcmp(argv[1],"overflow"))return overflow_case(argv[2]);
    if(argc==2 && !strcmp(argv[1],"stream"))return stream_case();
    printf("usage: bind SERVICE UNLINK HOLD | overflow SERVICE | stream [--base DIR]\n");return 64;
}
