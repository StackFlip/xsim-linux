/* Authored Mach component probe. No Apple images modified. */
typedef unsigned int port_t;
extern port_t mach_thread_self(void), mach_task_self_;
extern int thread_policy_get(port_t,int,int*,unsigned*,int*);
extern int thread_info(port_t,int,int*,unsigned*);
extern int mach_port_deallocate(port_t,port_t);
extern int printf(const char*,...);
int main(void) {
    /* XNU's extended-policy short count succeeds without writing. */
    const int flavors[]={1,2,3,4,5,6,7,8,9,10,11,123456};
    const int defaults[]={0,46,0,46,4,46,0,0,0,46,46,4};
    const unsigned counts[]={1,4,1,1,1,16,1,1,2,5,7,16};
    port_t t=mach_thread_self();
    for(unsigned i=0;i<sizeof(flavors)/sizeof(*flavors);i++) {
        for(int def=0;def<=1;def++) for(int short_count=0;short_count<=1;short_count++) {
            int out[64];for(int j=0;j<64;j++)out[j]=0x55555555;
            unsigned n=short_count?0:counts[i];int d=def;
            int expected=defaults[i];
            if(!def && expected==0)expected=46;
            if(short_count && flavors[i]!=4)expected=(flavors[i]==1)?(def?0:46):4;
            int kr=thread_policy_get(t,flavors[i],out,&n,&d);
            printf("flavor=%d default=%d short=%d result=%d count=%u out0=%d out1=%d\n",flavors[i],def,short_count,kr,n,out[0],out[1]);
            if(kr!=expected || n!=(short_count?0:counts[i]) || d!=def)return 1;
            if(kr || short_count) {for(int j=0;j<64;j++)if(out[j]!=0x55555555)return 2;}
            else {if(out[0]!=(flavors[i]==1?1:0))return 3;
                  if(flavors[i]==9 && out[1]!=0)return 4;}
        }
    }
    int out[64];unsigned n=64;
    if(thread_info(t,4,out,&n))return 5;
    printf("survived_unknown=1\n");
    mach_port_deallocate(mach_task_self_,t);
    return 0;
}
