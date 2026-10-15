/* Public AF_UNIX contract: filesystem identity, exact returned sockaddr bytes,
 * short buffers, actual cross-process traffic, descriptor transfer and unlink. */
#include <stddef.h>
#include <stdint.h>
extern int printf(const char *,...),snprintf(char *,size_t,const char *,...),fflush(void *);
extern void *memset(void *,int,size_t),*memcpy(void *,const void *,size_t);
extern int memcmp(const void *,const void *,size_t),strcmp(const char *,const char *),atoi(const char *);
extern size_t strlen(const char *);
extern int socket(int,int,int),bind(int,const void *,unsigned),connect(int,const void *,unsigned);
extern int getsockname(int,void *,unsigned *),getpeername(int,void *,unsigned *),listen(int,int),accept(int,void *,unsigned *);
extern long sendto(int,const void *,size_t,int,const void *,unsigned),recvfrom(int,void *,size_t,int,void *,unsigned *);
extern long sendmsg(int,const void *,int),recvmsg(int,void *,int),read(int,void *,size_t),write(int,const void *,size_t);
extern int close(int),unlink(const char *),fork(void),getpid(void),waitpid(int,int *,int),dup(int),socketpair(int,int,int,int *);
extern int execve(const char *,char *const *,char *const *),*__error(void);
extern unsigned alarm(unsigned);
extern void _exit(int) __attribute__((noreturn));
extern char **environ;
struct addr {unsigned char length,family;char path[104];};
struct iovec {void *data;size_t size;};
struct msg {void *name;unsigned namelen;struct iovec *iov;int iovlen;void *control;unsigned controllen;int flags;};
struct image_info {const char *path;const void *base;const char *symbol;const void *address;};
extern int dladdr(const void *,struct image_info *);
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
#define CHECK(test,number) do {if(!(test)){printf("failure=%d line=%d errno=%d\n",number,__LINE__,*__error());fflush(0);return number;}}while(0)
static void address(struct addr *a,char *path,unsigned n,unsigned length,int serial)
{
    memset(a,0,sizeof(*a));a->family=1;a->length=(unsigned char)length;
    int used=snprintf(path,105,"/private/tmp/xsim-af-%d-%d-",getpid(),serial);
    while((unsigned)used<n)path[used++]='a'+serial%20;
    path[n]=0;memcpy(a->path,path,n);
}
static int returned(int fd,const struct addr *expected,unsigned wanted,int peer)
{
    unsigned char out[110];memset(out,0xa5,sizeof(out));unsigned length=106;
    int result=peer?getpeername(fd,out,&length):getsockname(fd,out,&length);
    CHECK(!result && length==wanted && !memcmp(out,expected,wanted) && out[wanted]==0xa5,10);
    length=0;CHECK(!(peer?getpeername(fd,0,&length):getsockname(fd,0,&length)) && length==wanted,11);
    memset(out,0xa5,sizeof(out));length=3;
    CHECK(!(peer?getpeername(fd,out,&length):getsockname(fd,out,&length)) && length==wanted && !memcmp(out,expected,3) && out[3]==0xa5,12);
    length=106;CHECK(getsockname(fd,(void *)8,&length)==-1 && *__error()==14,13);
    return 0;
}
static int datagram(int serial,unsigned n,unsigned length)
{
    struct addr a,b;char path[105],other[105];address(&a,path,n,length,serial*2);address(&b,other,n,length,serial*2+1);
    unlink(path);unlink(other);int server=socket(1,2,0),client=socket(1,2,0);CHECK(server>=0 && client>=0,20);
    CHECK(!bind(server,&a,length) && !bind(client,&b,length),21);
    int result=returned(server,&a,length,0);if(result)return result;
    CHECK(!connect(client,&a,length),22);if((result=returned(client,&a,length,1)))return result;
    char byte='x',received=0;struct addr from;unsigned fromlen=sizeof(from);
    CHECK(sendto(client,&byte,1,0,&a,length)==1,23);
    CHECK(recvfrom(server,&received,1,0,&from,&fromlen)==1 && received==byte && fromlen==length && !memcmp(&from,&b,length),24);
    struct iovec iov={&byte,1};struct msg outgoing={&b,length,&iov,1,0,0,0};
    CHECK(sendmsg(server,&outgoing,0)==1,25);
    struct iovec in={&received,1};struct msg incoming={&from,sizeof(from),&in,1,0,0,0};
    CHECK(recvmsg(client,&incoming,0)==1 && incoming.namelen==length && !memcmp(&from,&a,length),26);
    CHECK(sendmsg(server,&outgoing,0)==1,27);
    unsigned char short_name[4]={0,0,0,0xa5};incoming.name=short_name;incoming.namelen=3;
    CHECK(recvmsg(client,&incoming,0)==1 && incoming.namelen==length && !memcmp(short_name,&a,3) && short_name[3]==0xa5,27);
    int duplicate=dup(server);CHECK(duplicate>=0,27);if((result=returned(duplicate,&a,length,0)))return result;
    /* Full canonical unlink must remove the actual bound inode. A new socket
     * must bind the same name while the old socket and duplicate remain live. */
    CHECK(!unlink(path),28);int replacement=socket(1,2,0);CHECK(replacement>=0 && !bind(replacement,&a,length),29);
    if((result=returned(server,&a,length,0)))return result;
    CHECK(!unlink(path) && !unlink(other),30);close(replacement);close(duplicate);close(server);close(client);
    printf("datagram_case=%d sockaddr_len=%u path_bytes=%u exact_name_padding=1 canonical_unlink_rebind=1\n",serial,length,n);fflush(0);return 0;
}
static int stream(void)
{
    struct addr a,b;char path[105],other[105];address(&a,path,100,106,30);address(&b,other,100,106,31);
    unlink(path);unlink(other);int server=socket(1,1,0),client=socket(1,1,0);CHECK(server>=0 && client>=0,40);
    CHECK(!bind(server,&a,106) && !listen(server,1) && !bind(client,&b,106) && !connect(client,&a,106),41);
    struct addr peer;unsigned length=106;int accepted=accept(server,&peer,&length);
    CHECK(accepted>=0 && length==106 && !memcmp(&peer,&b,106),42);
    int result=returned(accepted,&a,106,0);if(result)return result;
    if((result=returned(accepted,&b,106,1)))return result;
    CHECK(!unlink(path) && !unlink(other),43);close(accepted);close(client);close(server);
    printf("stream_accept_local_peer_exact=1\n");fflush(0);return 0;
}
static int descriptor(void)
{
    struct addr a;char path[105];address(&a,path,104,106,40);unlink(path);
    int fd=socket(1,2,0),pair[2];CHECK(fd>=0 && !bind(fd,&a,106) && !socketpair(1,1,0,pair),50);
    char byte='r';struct iovec iov={&byte,1};struct {unsigned size;int level,type,fd;} control={16,0xffff,1,fd};
    struct msg message={0,0,&iov,1,&control,sizeof(control),0};
    CHECK(sendmsg(pair[0],&message,0)==1,51);
    unsigned char stream_name[16];memset(stream_name,0xa5,sizeof(stream_name));
    message.name=stream_name;message.namelen=sizeof(stream_name);
    control.fd=-1;CHECK(recvmsg(pair[1],&message,0)==1 && message.controllen==16 && control.fd>=0 && message.namelen==0,52);
    for(unsigned i=0;i<sizeof(stream_name);i++)CHECK(stream_name[i]==0xa5,52);
    close(pair[0]);close(pair[1]);
    struct addr sender,receiver;char sender_path[105],receiver_path[105];
    address(&sender,sender_path,100,106,41);address(&receiver,receiver_path,100,106,42);
    unlink(sender_path);unlink(receiver_path);
    pair[0]=socket(1,2,0);pair[1]=socket(1,2,0);
    CHECK(pair[0]>=0 && pair[1]>=0 && !bind(pair[0],&sender,106) && !bind(pair[1],&receiver,106) && !connect(pair[0],&receiver,106),54);
    message.name=0;message.namelen=0;
    int received=control.fd;
    int available=dup(fd);CHECK(available>=0,54);close(available);
    control.fd=fd;message.controllen=16;CHECK(sendmsg(pair[0],&message,0)==1,55);
    message.name=(void *)8;message.namelen=106;
    CHECK(recvmsg(pair[1],&message,0)==-1 && *__error()==14,56);
    int after=dup(fd);CHECK(after==available,57);close(after);
    struct {unsigned size;int level,type,fds[2];} two={20,0xffff,1,{fd,fd}};
    message.name=0;message.namelen=0;message.control=&two;message.controllen=20;
    CHECK(sendmsg(pair[0],&message,0)==1,58);
    unsigned char bounded[24];memset(bounded,0xa5,sizeof(bounded));
    message.name=stream_name;message.namelen=sizeof(stream_name);message.control=bounded;message.controllen=16;
    CHECK(recvmsg(pair[1],&message,0)==-1 && *__error()==45,59);
    for(unsigned i=0;i<sizeof(bounded);i++)CHECK(bounded[i]==0xa5,59);
    after=dup(fd);CHECK(after==available,59);close(after);
    CHECK(!unlink(sender_path) && !unlink(receiver_path),59);
    close(fd);int result=returned(received,&a,106,0);if(result)return result;
    CHECK(!unlink(path),53);close(received);close(pair[0]);close(pair[1]);
    printf("actual_SCM_RIGHTS_original_closed_name_preserved=1 failed_name_output_received_fd_closed=1\n");fflush(0);return 0;
}
static int process(const char *program)
{
    struct addr a;char path[105];address(&a,path,104,106,50);unlink(path);int fd=socket(1,2,0);
    CHECK(fd>=0 && !bind(fd,&a,106),60);
    int child=fork();CHECK(child>=0,61);
    if(!child) {char descriptor[24];snprintf(descriptor,sizeof(descriptor),"%d",fd);char *args[]={(char *)program,"child",descriptor,path,0};execve(program,args,environ);_exit(62);}
    char byte=0;CHECK(read(fd,&byte,1)==1 && byte=='e',63);int status=-1;CHECK(waitpid(child,&status,0)==child && !status,64);
    CHECK(!unlink(path),65);close(fd);printf("actual_fork_exec_client=%d status=%d cross_process_connect=1\n",child,status);fflush(0);return 0;
}
static int refused(void)
{
    struct addr a;char path[105];address(&a,path,100,106,60);int fd=socket(1,2,0);CHECK(fd>=0,70);
    a.path[101]='x';CHECK(bind(fd,&a,106)==-1 && *__error()==45,71);
    a.path[101]=0;a.path[1]='/';CHECK(bind(fd,&a,106)==-1 && *__error()==45,72);
    struct addr name;unsigned length=106;CHECK(!getsockname(fd,&name,&length) && length==16 && name.family==1,73);
    close(fd);printf("unsupported_long_forms_rejected_before_bind=1\n");fflush(0);return 0;
}
int main(int argc,char **argv)
{
#ifdef XSIM_SIMULATOR
    CHECK(original_libc(),90);
#endif
    alarm(30);
    if(argc==4 && !strcmp(argv[1],"child")) {
        int inherited=atoi(argv[2]);struct addr a={.length=106,.family=1};memcpy(a.path,argv[3],104);
        int result=returned(inherited,&a,106,0);if(result)return result;
        close(inherited);int fd=socket(1,2,0);CHECK(fd>=0 && !connect(fd,&a,106) && write(fd,"e",1)==1,91);close(fd);return 0;
    }
    CHECK(argc==1,92);int result;
    const unsigned n[]={103,104,102,103,96,97},length[]={105,106,105,106,105,106};
    for(int i=0;i<6;i++)if((result=datagram(i,n[i],length[i])))return result;
    if((result=stream()) || (result=descriptor()) || (result=process(argv[0])) || (result=refused()))return result;
    printf("afunix_public_contract_passed=1\n");fflush(0);return 0;
}
