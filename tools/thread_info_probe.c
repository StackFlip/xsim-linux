/* Authored component probe: no Apple code or images are edited. */
typedef unsigned int port_t;
extern port_t mach_thread_self(void);
extern port_t mach_task_self_;
extern int mach_port_deallocate(port_t,port_t);
extern int thread_info(port_t,int,int*,unsigned int*);
extern int printf(const char*,...);
int main(void) {
    const int flavors[]={3,4,5,6,10,11,12,123456};
    const int counts[]={10,6,28,1,5,5,4,32};
    const int expected[]={0,0,46,46,46,46,28,4};
    port_t t=mach_thread_self();
    for(unsigned i=0;i<sizeof(flavors)/sizeof(*flavors);i++) {
        int out[64]={0};unsigned count=64;
        int kr=thread_info(t,flavors[i],out,&count);
        printf("flavor=%d result=%d count=%u\n",flavors[i],kr,count);
        if(kr!=expected[i])return 1;
        if(flavors[i]!=6 && flavors[i]!=123456) {
            count=0;kr=thread_info(t,flavors[i],out,&count);
            printf("flavor=%d short_result=%d count=%u\n",flavors[i],kr,count);
            if(kr!=4)return 2;
        }
    }
    int out[64];unsigned count=64;
    if(thread_info(t,4,out,&count))return 3;
    printf("survived_unknown=1\n");
    mach_port_deallocate(mach_task_self_,t);
    return 0;
}
