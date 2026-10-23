#include "darlingserver/sandbox-subject-trace.hpp"
#include <thread>
#include <vector>
#include <sys/syscall.h>
using namespace XsimSandboxTrace;

int main(int argc, char** argv) {
    int count=argc>1?atoi(argv[1]):1;
    std::vector<std::thread> workers;
    for (int i=0;i<8;++i) workers.emplace_back([=]{
        for(int n=0;n<count;++n) {
            auto pid=getpid();
            auto tid=syscall(SYS_gettid);
            Transaction tx(0,12,1,2,pid,tid,pid,tid);
            if(tx.active()) {
                // A failed subject capture cannot turn the zeroed IDs into a subject.
                tx.data.subject_status=-45;
                tx.data.failures|=Subject;
                tx.data.payload_status=14;
                tx.data.failures|=Payload;
            }
            tx.replied(-78,0);
        }
    });
    for(auto& t:workers)t.join();
    if (int error=storage().takeError())
        fprintf(stderr,"XSIM_SANDBOX_SUBJECT_TRACE initialization failed: Linux errno %d; diagnostic unavailable\n",error);
    printf("header_size=%zu record_size=%zu\n",sizeof(Header),sizeof(Record));
}
