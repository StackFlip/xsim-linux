#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/uio.h>
#include <unistd.h>
#include <fcntl.h>
typedef void *vm_map_t;
typedef int kern_return_t;
#define KERN_SUCCESS 0
static kern_return_t copyinmap(vm_map_t map,uint64_t source,void *out,uint64_t length) {
    (void)map;
    struct iovec local={out,length},remote={(void *)(uintptr_t)source,length};
    return process_vm_readv(getpid(),&local,1,&remote,1,0)==(long)length?0:1;
}
#include "../native/darlingserver/named-copy.h"
enum { N=1048576 };
static int one(int file) {
    char path[]="/tmp/xsim-named-copy-XXXXXX";
    int backing=file?mkstemp(path):-1;
    if(file&&(backing<0||ftruncate(backing,N)||unlink(path)))return 1;
    unsigned char *source=mmap(NULL,N,PROT_READ|PROT_WRITE,MAP_PRIVATE|(file?0:MAP_ANONYMOUS),backing,0);
    if(source==MAP_FAILED)return 2;
    memset(source,0x33,N); /* Private dirty pages must be copied from the task. */
    if(file&&mprotect(source,N,PROT_READ))return 3;
    int snapshot=dtape_named_copy_fd(NULL,(uintptr_t)source,N);
    if(snapshot<0)return 4;
    if(!file)memset(source,0x55,N);
    int a=dtape_named_copy_clone(snapshot,0,N),b=dtape_named_copy_clone(snapshot,0,N);
    if(a<0||b<0)return 5;
    unsigned char *first=mmap(NULL,N,3,MAP_SHARED,a,0),*second=mmap(NULL,N,3,MAP_SHARED,b,0);
    if(first==MAP_FAILED||second==MAP_FAILED)return 6;
    close(snapshot);close(a);close(b);munmap(source,N);if(backing>=0)close(backing);
    for(int i=0;i<N;i++)if(first[i]!=0x33||second[i]!=0x33)return 7;
    memset(first,0x77,N);
    for(int i=0;i<N;i++)if(second[i]!=0x33)return 8;
    if(munmap(first,N)||munmap(second,N))return 9;
    return 0;
}
int main(void) {
    if(dtape_named_copy_fd(NULL,1,4096)!=-1)return 10;
    if(dtape_named_copy_clone(-1,0,4096)!=-1)return 11;
    for(int i=0;i<12;i++){
        int r=one(i%2);if(r){printf("failure=%d\n",r);return r;}
    }
    puts("named_copy anonymous_and_dirty_file=12 source_and_consumer_isolation=1 released_lifetimes=1 invalid_reads_refused=1");
    return 0;
}
