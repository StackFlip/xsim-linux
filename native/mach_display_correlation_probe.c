/* Owned synthetic transport controls. Every reply is a component control. */
#include <stdint.h>
#include <stddef.h>
extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t,int,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,int);
extern int mach_port_destroy(uint32_t,uint32_t),mach_port_deallocate(uint32_t,uint32_t);
extern int mach_port_extract_right(uint32_t,uint32_t,int,uint32_t *,uint32_t *);
extern int task_for_pid(uint32_t,int,uint32_t *);
extern int mach_port_set_attributes(uint32_t,uint32_t,int,void *,uint32_t);
extern int mach_msg(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
extern int getpid(void),printf(const char *,...),fflush(void *),strcmp(const char *,const char *);
extern long strtol(const char *,char **,int);
struct header { uint32_t bits,size,remote,local,voucher; int32_t id; };
struct message { struct header h; uint32_t bytes[3]; };
union buffer { struct message m; unsigned char bytes[128]; };
_Static_assert(sizeof(struct message)==36,"owned message is 36 bytes");
static int make_port(uint32_t *p) {
    printf("phase=allocate_begin task=%u\n",mach_task_self_);fflush(0);
    int r=mach_port_allocate(mach_task_self_,1,p);
    printf("phase=allocate_end result=%#x port=%u\n",r,*p);fflush(0);
    if(r)return r;
    printf("phase=insert_begin port=%u\n",*p);fflush(0);
    r=mach_port_insert_right(mach_task_self_,*p,*p,20);
    printf("phase=insert_end result=%#x\n",r);fflush(0);return r;
}
static int payload(const struct message *m,unsigned i) {
    return m->bytes[0]==0x10203040 && m->bytes[1]==0xa5b6c7d8 && m->bytes[2]==i;
}
static struct message request(uint32_t destination,uint32_t reply,unsigned i) {
    struct message m={.h={19|(21U<<8),0,destination,reply,0,i==8?40232:40231},
                      .bytes={0x10203040,0xa5b6c7d8,i}};
    return m;
}
static int listen_control(void) {
    uint32_t inbox=0;
    if(make_port(&inbox))return 10;
    printf("READY component_listener_pid=%d inbox=%u messages=9\n",getpid(),inbox);fflush(0);
    for(unsigned i=0;i<9;i++) {
        union buffer b={0};
        /* A separately launched sender must finish the real simulator loader. */
        int r=mach_msg(&b,2|0x100,0,sizeof(b),inbox,120000,0);
        printf("phase=listener_receive_end index=%u result=%#x size=%u id=%d\n",i,r,b.m.h.size,b.m.h.id);fflush(0);
        if(r||b.m.h.size!=36||b.m.h.id!=(i==8?40232:40231)||!payload(&b.m,i))return 11;
        printf("component_receive index=%u id=%d size=%u reply_right=%u bytes=%08x,%08x,%08x\n",
               i,b.m.h.id,b.m.h.size,b.m.h.remote,b.m.bytes[0],b.m.bytes[1],b.m.bytes[2]);fflush(0);
        b.m.h=(struct header){18,36,b.m.h.remote,0,0,i==8?40332:40331};
        r=mach_msg(&b,1|0x10,36,0,0,1000,0);if(r)return 12;
    }
    if(mach_port_destroy(mach_task_self_,inbox))return 13;
    printf("component_listener_pass=1 unchanged_payloads=9 synthetic_replies=9\n");return 0;
}
static int send_control(int pid,uint32_t inbox) {
    uint32_t task=0,destination=0,kind=0,reply=0;
    int r=task_for_pid(mach_task_self_,pid,&task);
    printf("phase=listener_task_result result=%#x task=%u\n",r,task);fflush(0);
    if(r)return 20;
    r=mach_port_extract_right(task,inbox,19,&destination,&kind);
    printf("phase=extract_send_result result=%#x destination=%u kind=%u\n",r,destination,kind);fflush(0);
    if(r||kind!=17||!destination||make_port(&reply))return 20;
    for(unsigned i=0;i<9;i++) {
        union buffer b={.m=request(destination,reply,i)};
        int r=mach_msg(&b,3|0x100,36,64,reply,10000,0);
        printf("phase=sender_roundtrip_end index=%u result=%#x size=%u id=%d\n",i,r,b.m.h.size,b.m.h.id);fflush(0);
        if(r||b.m.h.id!=(i==8?40332:40331)||b.m.h.size!=36||!payload(&b.m,i))return 21;
        printf("component_roundtrip index=%u mach=%d id=%d size=%u bytes=%08x,%08x,%08x\n",
               i,r,b.m.h.id,b.m.h.size,b.m.bytes[0],b.m.bytes[1],b.m.bytes[2]);fflush(0);
    }
    if(mach_port_deallocate(mach_task_self_,destination)||
       mach_port_deallocate(mach_task_self_,task)||mach_port_destroy(mach_task_self_,reply))return 22;
    printf("component_sender_pass=1 reused_user_buffer=1 unchanged_payloads=9 synthetic_replies=9\n");return 0;
}
static int local_control(void) {
    uint32_t inbox=0,reply=0;
    if(make_port(&inbox)||make_port(&reply))return 30;
    union buffer b={.m=request(inbox,reply,0)};
    printf("phase=local_combined_begin options=%#x send=36 receive=64 timeout=5 inbox=%u reply=%u\n",3|0x100,inbox,reply);fflush(0);
    int r=mach_msg(&b,3|0x100,36,64,reply,5,0);
    printf("component_receive_timeout=%#x\n",r);fflush(0);if(r!=0x10004003)return 31;
    b=(union buffer){0};r=mach_msg(&b,2|0x100,0,sizeof(b),inbox,1000,0);
    if(r||b.m.h.id!=40231||!payload(&b.m,0))return 32;
    b.m.h=(struct header){18,36,b.m.h.remote,0,0,40331};
    if(mach_msg(&b,1,36,0,0,0,0))return 33;
    b=(union buffer){0};r=mach_msg(&b,2|0x100,0,sizeof(b),reply,1000,0);
    if(r||b.m.h.id!=40331||!payload(&b.m,0))return 34;
    b=(union buffer){.m=request(0x7fff1234,reply,1)};
    r=mach_msg(&b,1|0x10,36,0,0,0,0);
    printf("component_invalid_destination=%#x\n",r);if(r!=0x10000003)return 35;
    uint32_t limit=1;
    if(mach_port_set_attributes(mach_task_self_,inbox,1,&limit,1))return 36;
    b=(union buffer){.m=request(inbox,reply,2)};
    if(mach_msg(&b,1|0x10,36,0,0,0,0))return 37;
    b=(union buffer){.m=request(inbox,reply,3)};
    r=mach_msg(&b,1|0x10,36,0,0,0,0);
    printf("component_send_timeout=%#x\n",r);if(r!=0x10000004)return 38;
    b=(union buffer){0};r=mach_msg(&b,2|0x100,0,sizeof(b),inbox,1000,0);
    if(r||!payload(&b.m,2))return 39;
    if(mach_port_deallocate(mach_task_self_,b.m.h.remote)||mach_port_destroy(mach_task_self_,inbox)||mach_port_destroy(mach_task_self_,reply))return 40;
    printf("component_local_pass=1 message_bytes_unchanged=1 synthetic_replies=1\n");return 0;
}
static int flood_control(void) {
    uint32_t inbox=0;if(make_port(&inbox))return 50;
    for(unsigned i=0;i<1000;i++) {
        union buffer b={.m=request(inbox,0,i)};
        b.m.h.bits=19;b.m.h.id=40231;
        if(mach_msg(&b,1|0x10,36,0,0,1000,0))return 51;
        b=(union buffer){0};
        if(mach_msg(&b,2|0x100,0,sizeof(b),inbox,1000,0)||b.m.h.size!=36||
           b.m.h.id!=40231||!payload(&b.m,i))return 52;
    }
    if(mach_port_destroy(mach_task_self_,inbox))return 53;
    printf("component_bound_control_pass=1 unchanged_payloads=1000\n");return 0;
}
int main(int argc,char **argv) {
    printf("phase=main_enter argc=%d\n",argc);fflush(0);
    if(argc<2)return 2;
    if(!strcmp(argv[1],"local"))return local_control();
    if(!strcmp(argv[1],"listen"))return listen_control();
    if(!strcmp(argv[1],"flood"))return flood_control();
    if(argc==4&&!strcmp(argv[1],"send"))return send_control((int)strtol(argv[2],0,10),(uint32_t)strtol(argv[3],0,10));
    return 2;
}
