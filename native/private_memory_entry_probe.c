/* Private-source public Mach gate for QuartzCore's six-byte state allocation.
 * No Apple code is replaced. The peer must acquire and map the real entry.
 */
#include <stdint.h>
#include <stddef.h>
extern uint32_t mach_task_self_;
extern int vm_allocate(uint32_t,uint64_t *,uint64_t,int);
extern int mach_vm_map(uint32_t,uint64_t *,uint64_t,uint64_t,int,uint32_t,uint64_t,int,int,int,int);
extern int mach_vm_deallocate(uint32_t,uint64_t,uint64_t);
extern int mach_vm_protect(uint32_t,uint64_t,uint64_t,int,int);
extern int mach_make_memory_entry_64(uint32_t,uint64_t *,uint64_t,int,uint32_t *,uint32_t);
extern int mach_port_deallocate(uint32_t,uint32_t),mach_port_type(uint32_t,uint32_t,uint32_t *);
extern int mach_port_extract_right(uint32_t,uint32_t,int,uint32_t *,uint32_t *);
extern int task_for_pid(uint32_t,int,uint32_t *);
extern int printf(const char *,...),fflush(void *),strcmp(const char *,const char *);
extern int fork(void),waitpid(int,int *,int),getpid(void),pipe(int *),close(int);
extern long read(int,void *,size_t),write(int,const void *,size_t);
extern void _exit(int);
extern long __linux_syscall(long,long,long,long,long,long,long);
enum { PAGE=4096, ALLOCATION=8192, SHARE=0x400000, DATA=0x100000 };
static int absent(uint64_t p)
{
    unsigned char state=0;
    return __linux_syscall(27,(long)p,PAGE,(long)&state,0,0,0)==-12;
}
static int map(uint32_t port,uint64_t *p,uint64_t size,int prot)
{
    return mach_vm_map(mach_task_self_,p,size,0,1,port,0,0,prot,prot,2);
}
static int refuse(uint64_t address,uint64_t bytes,int permission,uint32_t parent,int expected)
{
    uint64_t size=bytes;uint32_t object=0;
    int result=mach_make_memory_entry_64(mach_task_self_,&size,address,permission,&object,parent);
    printf("refusal address=%#llx size_in=%llu permission=%#x parent=%u result=%d size_out=%llu object=%u\n",
           (unsigned long long)address,(unsigned long long)bytes,permission,parent,result,(unsigned long long)size,object);fflush(0);
    return result==expected&&size==bytes&&!object;
}
int main(int argc,char **argv)
{
    int before=argc>1&&!strcmp(argv[1],"--before");
    uint64_t delta=argc>1&&!strcmp(argv[1],"--unaligned")?PAGE-3:0;
    uint64_t source=0;
    if(vm_allocate(mach_task_self_,&source,ALLOCATION,0x33000003))return 1;
    volatile unsigned char *p=(void *)(uintptr_t)source;
    p[0]=0x10;p[delta]=0x41;p[delta+5]=0x96;
    uint64_t size=6,control_size=6;uint32_t entry=0,control=0;
    int prior=mach_make_memory_entry_64(mach_task_self_,&control_size,source+delta,SHARE|3,&control,0);
    int result=mach_make_memory_entry_64(mach_task_self_,&size,source+delta,SHARE|DATA|3,&entry,0);
    printf("six_byte_call pid=%d task=%u source=%#llx delta=%llu permission=0x500003 parent=0 result=%d size=%llu entry=%u control_permission=0x400003 control_result=%d control_size=%llu control_entry=%u\n",
           getpid(),mach_task_self_,(unsigned long long)source,(unsigned long long)delta,result,(unsigned long long)size,entry,prior,(unsigned long long)control_size,control);fflush(0);
    if(control)mach_port_deallocate(mach_task_self_,control);
    if(before){if(entry)mach_port_deallocate(mach_task_self_,entry);mach_vm_deallocate(mach_task_self_,source,ALLOCATION);return result?10:0;}
    prior=mach_make_memory_entry_64(mach_task_self_,&control_size,source+delta,SHARE|3,&control,0);
    printf("post_conversion_control result=%d size=%llu entry=%u\n",prior,(unsigned long long)control_size,control);fflush(0);
    if(control)mach_port_deallocate(mach_task_self_,control);
    uint64_t extent=(delta+6+PAGE-1)&~(uint64_t)(PAGE-1);
    if(result||prior||!entry||size!=extent-delta||control_size!=extent)return 2;
    uint32_t type=0;if(mach_port_type(mach_task_self_,entry,&type)||type!=0x10000)return 3;
    /* With no VM_FLAGS_RETURN_DATA_ADDR, XNU maps the page base. The caller
     * adds the known data offset. The reported data size excludes it.
     */
    uint64_t alias=0;if(map(entry,&alias,extent,3)||alias==source)return 4;
    volatile unsigned char *q=(void *)(uintptr_t)alias;
    p[delta+3]=0x54;if(q[delta+3]!=0x54)return 5;
    q[delta+4]=0x65;if(p[delta+4]!=0x65)return 6;
    printf("local_shared page_base=%#llx data_offset=%llu extent=%llu size_excludes_offset=1 both_directions=1\n",(unsigned long long)alias,(unsigned long long)delta,(unsigned long long)extent);fflush(0);
    uint64_t ro_size=6;uint32_t ro=0;
    if(mach_make_memory_entry_64(mach_task_self_,&ro_size,source+delta,SHARE|DATA|1,&ro,0))return 7;
    uint64_t reader=0,bad=0;if(map(ro,&reader,extent,1))return 8;
    int denied=map(ro,&bad,extent,3);
    int ceiling=mach_vm_protect(mach_task_self_,reader,extent,0,3);
    long raw_write=__linux_syscall(10,(long)reader,(long)extent,3,0,0,0);
    long raw_exec=__linux_syscall(10,(long)reader,(long)extent,5,0,0,0);
    p[delta+5]=0xa7;
    printf("readonly map_write=%d protect_write=%d raw_write=%ld raw_exec=%ld live=%d\n",denied,ceiling,raw_write,raw_exec,((volatile unsigned char *)(uintptr_t)reader)[delta+5]==0xa7);fflush(0);
    if(denied!=17||ceiling!=2||raw_write!=-13||(raw_exec!=-13&&raw_exec!=0)||bad)return 9;
    if(mach_vm_deallocate(mach_task_self_,reader,extent)||mach_port_deallocate(mach_task_self_,ro))return 11;
    if(!refuse(source,0,SHARE|DATA|3,0,4)||!refuse(UINT64_MAX-2,6,SHARE|DATA|3,0,4)||
       !refuse(1,6,SHARE|DATA|3,0,1)||!refuse(source,6,SHARE|DATA|0x200000|3,0,46)||
       !refuse(source,6,SHARE|DATA|3,entry,46))return 12;
    uint64_t excess=0;int oversized=map(entry,&excess,extent+PAGE,3);
    if(oversized!=4||excess)return 13;
    uint64_t data_address=0;
    int data_map=mach_vm_map(mach_task_self_,&data_address,6,0,0x100001,entry,0,0,3,3,2);
    printf("return_data_addr result=%d address=%#llx delta=%llu\n",data_map,(unsigned long long)data_address,(unsigned long long)delta);fflush(0);
    if(data_map||(data_address&4095)!=delta||((volatile unsigned char *)(uintptr_t)data_address)[5]!=0xa7)return 23;
    if(mach_vm_deallocate(mach_task_self_,data_address,6))return 24;
    for(int i=0;i<4;i++){
        uint64_t rejected=0;
        int refused=mach_vm_map(mach_task_self_,&rejected,6,i==0?0x1fff:0xfff,i==1?0x800001:0x100001,entry,0,i==2?1:0,1,1,i==3?1:2);
        printf("unsupported_map control=%d result=%d output=%#llx\n",i,refused,(unsigned long long)rejected);
        if(refused!=46||rejected)return 25;
    }
    long private=__linux_syscall(9,0,PAGE,3,0x22,-1,0);
    if(private<0||!refuse((uint64_t)private,6,SHARE|DATA|0x200000|3,0,46)||__linux_syscall(11,private,PAGE,0,0,0,0))return 14;
    if(__linux_syscall(10,(long)source,ALLOCATION,1,0,0,0)||!refuse(source+delta,6,SHARE|DATA|3,0,2)||
       __linux_syscall(10,(long)source,ALLOCATION,3,0,0,0))return 15;
    /* A distinct process gets a COPY_SEND through the public Mach API. No
     * registered-port stub or inherited Linux mapping counts as a peer map.
     */
    int to_child[2],to_parent[2];if(pipe(to_child)||pipe(to_parent))return 16;
    int parent=getpid(),child=fork();if(child<0)return 17;
    if(!child){
        close(to_child[1]);close(to_parent[0]);
        int source_copy_named_absent=!absent(source)&&absent(alias)&&p[delta]==0x41;
        p[delta]=0xb4;
        uint32_t task=0,remote=0,kind=0;
        int lookup=task_for_pid(mach_task_self_,parent,&task);
        int extract=lookup?-1:mach_port_extract_right(task,entry,19,&remote,&kind);
        uint64_t mine=0;int mapped=extract?-1:map(remote,&mine,extent,3);
        volatile unsigned char *r=(void *)(uintptr_t)mine;
        printf("peer pid=%d parent=%d lookup=%d extract=%d kind=%u port=%u map=%d address=%#llx source_copy_named_absent=%d\n",getpid(),parent,lookup,extract,kind,remote,mapped,(unsigned long long)mine,source_copy_named_absent);fflush(0);
        if(lookup||extract||mapped||!source_copy_named_absent||r[delta]!=0x41)_exit(31);
        if(mach_port_deallocate(mach_task_self_,remote)||mach_port_deallocate(mach_task_self_,task))_exit(32);
        char token=1;if(write(to_parent[1],&token,1)!=1||read(to_child[0],&token,1)!=1)_exit(33);
        if(r[delta+1]!=0x62)_exit(34);
        r[delta+2]=0x73;
        if(write(to_parent[1],&token,1)!=1||read(to_child[0],&token,1)!=1)_exit(35);
        int survives=r[delta+1]==0x62&&r[delta+2]==0x73&&r[delta+5]==0xa7;
        int unmapped=mach_vm_deallocate(mach_task_self_,mine,extent);
        printf("peer_mutations forward=1 reverse=1 source_and_rights_released_before_read=%d unmap=%d absent=%d\n",survives,unmapped,absent(mine));fflush(0);
        _exit(survives&&!unmapped&&absent(mine)?0:36);
    }
    close(to_child[0]);close(to_parent[1]);char token=0;
    if(read(to_parent[0],&token,1)!=1||p[delta]!=0x41)return 18;
    p[delta+1]=0x62;
    if(write(to_child[1],&token,1)!=1||read(to_parent[0],&token,1)!=1||p[delta+2]!=0x73)return 19;
    if(mach_vm_deallocate(mach_task_self_,alias,extent)||mach_vm_deallocate(mach_task_self_,source,ALLOCATION)||
       mach_port_deallocate(mach_task_self_,entry)||!absent(alias)||!absent(source))return 20;
    if(write(to_child[1],&token,1)!=1)return 21;
    int status=-1;if(waitpid(child,&status,0)!=child||status)return 22;
    close(to_child[1]);close(to_parent[0]);
    printf("private_six_byte_gate=pass peer_status=%d delta=%llu readonly_enforced=1 rights_released=1 mappings_removed=1\n",status,(unsigned long long)delta);fflush(0);
    return 0;
}
