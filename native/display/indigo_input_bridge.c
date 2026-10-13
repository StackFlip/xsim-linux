/* Qt input packets become actual Indigo Mach events sent to the guest's
 * registered receive port. Application dispatch remains the guest's job. */
#include "indigo_wire.h"
#include "input_protocol.h"
#include "iosurface_export.h"
#include "bootstrap_legacy.h"
#include "frame_sha256.h"
extern uint32_t mach_task_self_, bootstrap_port;
extern int mach_port_allocate(uint32_t,int,uint32_t *), mach_port_insert_right(uint32_t,uint32_t,uint32_t,int);
extern int mach_port_deallocate(uint32_t,uint32_t), mach_port_destroy(uint32_t,uint32_t);
extern int bootstrap_register(uint32_t,const char *,uint32_t);
extern int mach_msg(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
extern void mach_msg_destroy(void *);
extern uint64_t mach_absolute_time(void);
extern int printf(const char *,...), fflush(void *), close(int);
extern long read(int,void *,unsigned long), strtol(const char *,char **,int);
extern int *__error(void);
extern char *getenv(const char *);
extern int getpid(void);

static int trace_origin;
static int audit_available;
static uint32_t guest_audit[8];

static void observe_registration(const unsigned char *message, unsigned capacity)
{
    uint32_t size=xsim_read_u32(message+4);
    if(size<=capacity && size<=UINT32_MAX-3) {
        uint32_t offset=(size+3)&~3u;
        if(offset<=capacity && capacity-offset>=52 && !xsim_read_u32(message+offset) &&
           xsim_read_u32(message+offset+4)>=52 && xsim_read_u32(message+offset+4)<=capacity-offset) {
            for(unsigned i=0;i<8;++i) guest_audit[i]=xsim_read_u32(message+offset+20+i*4);
            audit_available=1;
        }
    }
    printf("Indigo registration provenance: host_pid=%d destination_port=%u audit_available=%d",
           getpid(),xsim_read_u32(message+8),audit_available);
    if(audit_available) printf(" audit_pid=%u audit_generation=%u audit=%u,%u,%u,%u,%u,%u,%u,%u",
        guest_audit[5],guest_audit[7],guest_audit[0],guest_audit[1],guest_audit[2],guest_audit[3],
        guest_audit[4],guest_audit[5],guest_audit[6],guest_audit[7]);
    else printf(" audit_pid=unavailable");
    printf("\n");fflush(0);
}

static int send(uint32_t port,uint64_t sequence,int cleanup,uint32_t type,double x,double y,uint32_t code,uint32_t state)
{
    unsigned char message[XSIM_INDIGO_TOUCH_SIZE];
    uint64_t time=mach_absolute_time();
    if(type==XSIM_INPUT_KEYBOARD) xsim_indigo_keyboard(message,port,time,7,code,state==XSIM_INPUT_DOWN);
    else xsim_indigo_touch(message,port,time,x,y,state!=XSIM_INPUT_UP,state==XSIM_INPUT_MOVE);
    uint32_t size=type==XSIM_INPUT_KEYBOARD?XSIM_INDIGO_KEYBOARD_SIZE:XSIM_INDIGO_TOUCH_SIZE;
    char hash[65],payload_hash[65];
    if(trace_origin) {
        unsigned char digest[32];const char *hex="0123456789abcdef";
        xsim_frame_sha256(message,size,digest);
        for(unsigned i=0;i<32;++i){hash[2*i]=hex[digest[i]>>4];hash[2*i+1]=hex[digest[i]&15];}
        hash[64]=0;
        xsim_frame_sha256(message+24,size-24,digest);
        for(unsigned i=0;i<32;++i){payload_hash[2*i]=hex[digest[i]>>4];payload_hash[2*i+1]=hex[digest[i]&15];}
        payload_hash[64]=0;
    }
    int result=mach_msg(message,1|0x10,size,0,0,5000,0);
    if(trace_origin) {
        printf("Indigo input provenance: host_pid=%d input_sequence=%llu cleanup_release=%d destination_port=%u timestamp=%llu type=%u state=%u code=%u target=%u message_bytes=%u message_sha256=%s payload_bytes=%u payload_sha256=%s send_result=%d registration_audit_available=%d",
            getpid(),(unsigned long long)sequence,cleanup,port,(unsigned long long)time,type,state,code,
            type==XSIM_INPUT_KEYBOARD?100u:50u,size,hash,size-24,payload_hash,result,audit_available);
        if(audit_available) printf(" registration_audit_pid=%u registration_audit_generation=%u",guest_audit[5],guest_audit[7]);
        else printf(" registration_audit_pid=unavailable");
        printf("\n");fflush(0);
    }
    return result;
}

int main(int argc,char **argv)
{
    if(argc<2 || argc>3) { printf("Usage: indigo-input-bridge <Darwin-Qt-input-socket> [event-limit]\n"); return 2; }
    long limit=argc==3?strtol(argv[2],0,10):0;
    if(limit<0 || limit>1000000) return 2;
    const char *trace=getenv("XSIM_INDIGO_TRACE_ORIGIN");
    trace_origin=trace && trace[0]=='1' && !trace[1];
    uint32_t listener=0,port=0;
    if(mach_port_allocate(mach_task_self_,1,&listener) || mach_port_insert_right(mach_task_self_,listener,listener,20)) return 3;
    uint32_t context=0;
    int registration=xsim_bootstrap_host_context(bootstrap_port,&context);
    if(!registration) registration=bootstrap_register(context,"IndigoHIDRegistrationPort",listener);
    if(context) mach_port_deallocate(mach_task_self_,context);
    if(registration) return 3;
    printf("Continuous Indigo registration listener ready\n"); fflush(0);
    unsigned char handshake[512] __attribute__((aligned(8)))={0};
    int result=mach_msg(handshake,2|(trace_origin?0x03000000:0),0,sizeof(handshake),listener,0,0);
    if(result) { printf("Indigo handshake receive failed: result=0x%x\n",result); fflush(0); return 4; }
    port=xsim_read_u32(handshake+8);
    if(xsim_read_u32(handshake+4)!=24 || !port || xsim_read_u32(handshake+20) ||
       (xsim_read_u32(handshake)&0xff)!=17 || xsim_read_u32(handshake)&0x80000000u) {
        printf("Indigo rejected handshake: bits=0x%x size=%u remote=%u local=%u id=0x%x\n",
               xsim_read_u32(handshake),xsim_read_u32(handshake+4),port,xsim_read_u32(handshake+12),xsim_read_u32(handshake+20)); fflush(0);
        mach_msg_destroy(handshake); return 4;
    }
    if(trace_origin) observe_registration(handshake,sizeof(handshake));
    int fd=xsim_display_connect(argv[1]);
    if(fd<0) return 5;
    printf("Qt input socket connected after actual Indigo guest send-right registration: %u\n",port); fflush(0);
    unsigned char keys[256]={0}; int touching=0; double lastX=0,lastY=0;
    uint64_t previous=0; long delivered=0; int failure=0;
    for(;;) {
        unsigned char packet[XSIM_INPUT_SIZE]; unsigned length=0;
        while(length<sizeof(packet)) {
            long count=read(fd,packet+length,sizeof(packet)-length);
            if(count<0 && *__error()==4) continue;
            if(count<=0) { if(count<0 || length) failure=6; break; }
            length+=(unsigned)count;
        }
        if(length!=sizeof(packet)) break;
        uint32_t type=xsim_read_u32(packet+12), code=xsim_read_u32(packet+40),state=xsim_read_u32(packet+44);
        uint64_t sequence=xsim_read_u64(packet+16);
        double x=xsim_input_double(packet+24),y=xsim_input_double(packet+32);
        int valid=xsim_read_u32(packet)==XSIM_INPUT_MAGIC && xsim_read_u32(packet+4)==XSIM_INPUT_VERSION &&
                  xsim_read_u32(packet+8)==XSIM_INPUT_SIZE && sequence>previous;
        if(type==XSIM_INPUT_KEYBOARD) valid=valid && code>0 && code<256 && x==0 && y==0 &&
            ((state==XSIM_INPUT_DOWN && !keys[code]) || (state==XSIM_INPUT_UP && keys[code]));
        else if(type==XSIM_INPUT_TOUCH) valid=valid && !code && x>=0 && x<=1 && y>=0 && y<=1 &&
            ((state==XSIM_INPUT_DOWN && !touching) || ((state==XSIM_INPUT_UP || state==XSIM_INPUT_MOVE) && touching));
        else valid=0;
        if(!valid) { printf("Rejected malformed or out-of-order Qt input\n"); failure=7; break; }
        result=send(port,sequence,0,type,x,y,code,state);
        if(result) { printf("Actual Indigo Mach input send failed: %x\n",result); failure=8; break; }
        previous=sequence;
        if(type==XSIM_INPUT_KEYBOARD) keys[code]=state==XSIM_INPUT_DOWN;
        else { touching=state!=XSIM_INPUT_UP; lastX=x;lastY=y; }
        ++delivered;
        printf("Qt input delivered as actual Indigo Mach event: sequence=%llu type=%u state=%u code=%u x=%f y=%f\n",
               (unsigned long long)sequence,type,state,code,x,y); fflush(0);
        if(limit && delivered>=limit) break;
    }
    /* Release any held input when the Qt channel closes, using real events. */
    if(touching && send(port,previous,1,XSIM_INPUT_TOUCH,lastX,lastY,0,XSIM_INPUT_UP) && !failure) failure=8;
    for(unsigned code=1;code<256;++code)
        if(keys[code] && send(port,previous,1,XSIM_INPUT_KEYBOARD,0,0,code,XSIM_INPUT_UP) && !failure) failure=8;
    close(fd); mach_port_deallocate(mach_task_self_,port); mach_port_destroy(mach_task_self_,listener);
    printf("Continuous Indigo sender cleanup completed: delivered=%ld application input verification=false\n",delivered); fflush(0);
    return failure;
}
