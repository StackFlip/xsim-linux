/* Stand-in for logd's bootstrap name so an original Simulator process runs
 * libdispatch's firehose_buffer_create against our memory-entry backend.
 * It registers "com.apple.logd", receives the original firehose register
 * message (libdispatch firehose.defs: simpleroutine register, id 11600),
 * maps the carried memory entry exactly like firehose_server.c:1339-1341
 * and reads the client's buffer header. It is a component control: it is
 * not logd and does not claim any daemon readiness.
 */
#include <stdint.h>
#include <stddef.h>
extern uint32_t mach_task_self_,bootstrap_port;
extern int bootstrap_register(uint32_t,const char *,uint32_t);
extern int bootstrap_look_up(uint32_t,const char *,uint32_t *);
extern int bootstrap_look_up2(uint32_t,const char *,uint32_t *,int,unsigned long long);
extern int mach_port_allocate(uint32_t,int,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,int);
extern int mach_port_deallocate(uint32_t,uint32_t),mach_port_destroy(uint32_t,uint32_t),mach_port_type(uint32_t,uint32_t,uint32_t *);
extern int mach_msg(void *,int,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
extern int mach_vm_map(uint32_t,uint64_t *,uint64_t,uint64_t,int,uint32_t,uint64_t,int,int,int,int);
extern int mach_vm_deallocate(uint32_t,uint64_t,uint64_t);
extern int printf(const char *,...),fflush(void *),atoi(const char *),getpid(void);
extern long __linux_syscall(long,long,long,long,long,long,long);
struct header { uint32_t bits,size,remote,local,voucher,id; };
struct descriptor { uint32_t name,pad,disposition_type; };
int main(int argc,char **argv)
{
    int seconds=argc>1?atoi(argv[1]):60;
    uint32_t port=0;
    if(mach_port_allocate(mach_task_self_,1,&port)||mach_port_insert_right(mach_task_self_,port,port,20))return 1;
    int registered=bootstrap_register(bootstrap_port,"com.apple.logd",port);
    uint32_t plain=0,privileged=0;
    int lookup_plain=bootstrap_look_up(bootstrap_port,"com.apple.logd",&plain);
    int lookup_privileged=bootstrap_look_up2(bootstrap_port,"com.apple.logd",&privileged,0,8);
    printf("standin_ready pid=%d port=%u register=%d look_up=%d name=%u look_up2_flags8=%d name=%u seconds=%d\n",getpid(),port,registered,lookup_plain,plain,lookup_privileged,privileged,seconds);fflush(0);
    if(registered)return 2;
    int outcome=3;
    for(int received=0;;received++){
        _Alignas(8) unsigned char bytes[4096]={0};
        int result=mach_msg(bytes,2|0x100|(3U<<24),0,sizeof(bytes),port,(uint32_t)seconds*1000,0);
        if(result){printf("standin_receive_end result=%#x messages=%d\n",result,received);break;}
        struct header *header=(void *)bytes;
        uint32_t count=(header->bits&0x80000000U)?*(uint32_t *)(bytes+24):0;
        printf("standin_message id=%u size=%u complex=%d descriptors=%u remote=%u local=%u\n",header->id,header->size,(header->bits>>31)&1,count,header->remote,header->local);
        struct descriptor *descriptors=(void *)(bytes+28);
        uint32_t *trailer=(void *)(bytes+((header->size+3)&~3U));
        uint32_t sender_pid=trailer[2+2+5];/* type,size,seqno,[sender 2],[audit 8]: audit[5] is pid */
        if(header->id==11600&&count>=1){
            uint64_t *sizes=(void *)(bytes+28+count*sizeof(*descriptors)+8);
            uint32_t entry=descriptors[0].name,type=0;
            int typed=mach_port_type(mach_task_self_,entry,&type);
            uint64_t base=0;
            int mapped=mach_vm_map(mach_task_self_,&base,sizes[0],0,1,entry,0,0,1,1,2);
            const uint32_t *words=(void *)(uintptr_t)base;
            printf("standin_register sender_pid=%u mem_port=%u port_type=%#x mem_size=0x%llx map=%d base=0x%llx",sender_pid,entry,typed?0xffffffffU:type,(unsigned long long)sizes[0],mapped,(unsigned long long)base);
            if(!mapped){
                printf(" ring_tail_and_spi_version_words=");for(int i=64;i<72;i++)printf("%08x%s",words[i],i<71?",":"");printf(" spi_version=%u",words[66]);
                unsigned char resident=0;long present=__linux_syscall(27,(long)base,4096,(long)&resident,0,0,0);
                printf(" resident_probe=%ld",present);
                outcome=0;
            }
            printf("\n");fflush(0);
            if(!mapped&&mach_vm_deallocate(mach_task_self_,base,sizes[0]))printf("standin_unmap_failed\n");
        }
        for(uint32_t i=0;i<count;i++)printf("standin_descriptor index=%u name=%u disposition_type=%#x\n",i,descriptors[i].name,descriptors[i].disposition_type);
        fflush(0);
        if(outcome==0&&header->id!=11600)break;
    }
    int unregistered=bootstrap_register(bootstrap_port,"com.apple.logd",0);
    printf("standin_done outcome=%d unregister=%d destroy=%d\n",outcome,unregistered,mach_port_destroy(mach_task_self_,port));fflush(0);
    return outcome;
}
