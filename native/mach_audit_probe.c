/* Compare opaque public task audit tokens with actual cross-task Mach trailers.
 * Registered rights belong only to this diagnostic listener, not bootstrap. */
#include <stdint.h>
#include <stddef.h>
extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t,int,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,int);
extern int mach_port_deallocate(uint32_t,uint32_t),mach_port_destroy(uint32_t,uint32_t);
extern int mach_ports_register(uint32_t,const uint32_t *,uint32_t),mach_ports_lookup(uint32_t,uint32_t **,uint32_t *);
extern int mach_vm_deallocate(uint32_t,uint64_t,uint64_t),task_for_pid(uint32_t,int,uint32_t *),task_info(uint32_t,int,void *,uint32_t *);
extern int mach_msg(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
extern int getpid(void),printf(const char *,...),fflush(void *),strcmp(const char *,const char *);
extern unsigned getuid(void),geteuid(void),getgid(void),getegid(void);
extern long strtol(const char *,char **,int);
struct image {const char *path;void *base;const char *symbol;void *address;};
extern int dladdr(const void *,struct image *);
struct header {uint32_t bits,size,remote,local,voucher;int32_t id;};
struct trailer {uint32_t type,size,sequence,security[2],audit[8];};
struct message {struct header header;uint32_t magic;int32_t sender;uint32_t audit[8],credentials[4],variant,accepted;};
_Static_assert(sizeof(struct header)==24,"public Mach header ABI");
_Static_assert(sizeof(struct trailer)==52,"public audit trailer ABI");
static int tokens_equal(const uint32_t *left,const uint32_t *right)
{for(unsigned i=0;i<8;i++)if(left[i]!=right[i])return 0;return 1;}
static int audit(uint32_t task,uint32_t *token)
{uint32_t count=8;int result=task_info(task,15,token,&count);return result?result:count==8?0:4;}
static void print_token(const char *label,const uint32_t *token)
{printf("%s=%u,%u,%u,%u,%u,%u,%u,%u ",label,token[0],token[1],token[2],token[3],token[4],token[5],token[6],token[7]);}
static int make_port(uint32_t *port)
{return mach_port_allocate(mach_task_self_,1,port)||mach_port_insert_right(mach_task_self_,*port,*port,20);}
static void identity(struct message *message)
{
    message->magic=0x41554431;message->sender=getpid();
    message->credentials[0]=getuid();message->credentials[1]=geteuid();
    message->credentials[2]=getgid();message->credentials[3]=getegid();
#ifdef XSIM_AUDIT_SIMULATOR
    message->variant=7;
#else
    message->variant=1;
#endif
}
static int listener(int expected)
{
    uint32_t inbox=0,own[8]={0},*previous=0,previous_count=0;
    if(mach_ports_lookup(mach_task_self_,&previous,&previous_count)||make_port(&inbox)||
       audit(mach_task_self_,own)||mach_ports_register(mach_task_self_,&inbox,1))return 10;
    printf("READY audit_listener_pid=%d registered_right=%u messages=%d\n",getpid(),inbox,expected);fflush(0);
    int all=1;
    for(int i=0;i<expected;i++) {
        _Alignas(8) unsigned char bytes[256]={0};
        int result=mach_msg(bytes,2|0x100|(3U<<24),0,sizeof(bytes),inbox,60000,0);
        if(result){printf("actual_listener_receive=%#x\n",result);return 11;}
        struct message *message=(void *)bytes;
        if(message->header.size!=sizeof(*message)||message->magic!=0x41554431)return 12;
        struct trailer *trailer=(void *)(bytes+((message->header.size+3)&~3U));
        uint32_t sender_task=0,queried[8]={0};
        int target=task_for_pid(mach_task_self_,message->sender,&sender_task);
        if(!target)target=audit(sender_task,queried);
        int same=!target&&trailer->type==0&&trailer->size==sizeof(*trailer)&&
            tokens_equal(message->audit,queried)&&tokens_equal(trailer->audit,queried);
        printf("received_variant=%u actual_sender_pid=%d uid=%u euid=%u gid=%u egid=%u target_task_result=%d trailer_size=%u sequence=%u security=%u,%u ",
            message->variant,message->sender,message->credentials[0],message->credentials[1],message->credentials[2],message->credentials[3],target,
            trailer->size,trailer->sequence,trailer->security[0],trailer->security[1]);
        print_token("supplied_task_token",message->audit);print_token("queried_task_token",queried);print_token("received_audit",trailer->audit);
        printf("opaque_audit_matches_actual_task=%d\n",same);fflush(0);all&=same;
        struct message reply={.header={18,sizeof(reply),message->header.remote,0,0,0x41554432},.accepted=(uint32_t)same};
        identity(&reply);for(unsigned j=0;j<8;j++)reply.audit[j]=own[j];
        if(mach_msg(&reply,1|0x10,sizeof(reply),0,0,1000,0)||mach_port_deallocate(mach_task_self_,sender_task))return 13;
    }
    int restored=mach_ports_register(mach_task_self_,previous,previous_count);
    int destroyed=mach_port_destroy(mach_task_self_,inbox);
    printf("actual_listener_restore=%d destroy=%d previous_count=%u\n",restored,destroyed,previous_count);
    for(unsigned j=0;j<previous_count;j++)if(previous[j]&&mach_port_deallocate(mach_task_self_,previous[j]))return 14;
    if(mach_vm_deallocate(mach_task_self_,(uintptr_t)previous,previous_count*sizeof(*previous))||restored||destroyed)return 14;
    printf("actual_listener_cleanup=1 messages=%d all_sender_audits_match=%d\n",expected,all);
    return all?0:15;
}
static int sender(int pid)
{
    uint32_t task=0,*registered=0,count=0,own[8]={0},host[8]={0},reply_port=0;
    int result=task_for_pid(mach_task_self_,pid,&task);if(!result)result=mach_ports_lookup(task,&registered,&count);
    printf("actual_listener_task=%d public_right_lookup=%d count=%u\n",pid,result,count);fflush(0);
    if(result||!count||!registered[0]||audit(mach_task_self_,own)||audit(task,host)||make_port(&reply_port))return 20;
    struct message message={.header={19|(21U<<8),sizeof(message),registered[0],reply_port,0,0x41554431}};
    identity(&message);for(unsigned j=0;j<8;j++)message.audit[j]=own[j];
    struct image image={0};if(dladdr((void *)printf,&image))printf("actual_sender_libc=%s variant=%u\n",image.path,message.variant);
    if(mach_msg(&message,1|0x10,sizeof(message),0,0,1000,0))return 21;
    _Alignas(8) unsigned char bytes[256]={0};
    result=mach_msg(bytes,2|0x100|(3U<<24),0,sizeof(bytes),reply_port,10000,0);
    if(result){printf("actual_sender_receive=%#x\n",result);return 22;}
    struct message *reply=(void *)bytes;struct trailer *trailer=(void *)(bytes+((reply->header.size+3)&~3U));
    int same=reply->header.size==sizeof(*reply)&&reply->header.id==0x41554432&&reply->sender==pid&&reply->accepted&&
        trailer->type==0&&trailer->size==sizeof(*trailer)&&tokens_equal(host,reply->audit)&&tokens_equal(host,trailer->audit);
    for(unsigned j=0;j<count;j++)if(registered[j]&&mach_port_deallocate(mach_task_self_,registered[j]))return 23;
    if(mach_vm_deallocate(mach_task_self_,(uintptr_t)registered,count*sizeof(*registered))||
       mach_port_deallocate(mach_task_self_,task)||mach_port_destroy(mach_task_self_,reply_port))return 24;
    printf("actual_sender_roundtrip=1 opaque_reply_audit_matches_live_listener=%d rights_and_memory_cleanup=1\n",same);
    return same?0:25;
}
int main(int argc,char **argv)
{
    if(argc!=3)return 2;char *end=0;long value=strtol(argv[2],&end,10);if(!end||*end||value<=0||value>0x7fffffff)return 2;
    return !strcmp(argv[1],"listen")?listener((int)value):!strcmp(argv[1],"send")?sender((int)value):2;
}
