// Map the original file's segments before relocation, just as the load join expects.
#include "springboard_load_validity.hpp"
#include <sys/mman.h>
#include <cassert>
#include <iostream>
int main(int argc, char** argv) {
    using namespace Xsim;
    if (argc != 2) return 2;
    int fd=open(argv[1],O_RDONLY|O_CLOEXEC); assert(fd>=0);
    const auto& pin=approvedSpringBoardLoadMain;
    uint32_t header[8]; assert(!joinRead(fd,header,sizeof(header),pin.offset));
    std::vector<unsigned char> cmds(header[5]); assert(!joinRead(fd,cmds.data(),cmds.size(),pin.offset+32));
    void* region=mmap(nullptr,2*1024*1024,PROT_NONE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0); assert(region!=MAP_FAILED);
    auto base=reinterpret_cast<uint64_t>(region);
    size_t at=0;
    for(unsigned i=0;i<header[4];i++) {
        uint32_t* c=reinterpret_cast<uint32_t*>(cmds.data()+at);
        if(c[0]==0x19) {
            JoinSegment s; memcpy(&s,c,sizeof(s));
            if(s.fileSize) {
                void* p=mmap(reinterpret_cast<void*>(base+s.vmAddress-0x100000000ULL),s.fileSize,s.initialProtection,MAP_FIXED|MAP_PRIVATE,fd,pin.offset+s.fileOffset);
                assert(p!=MAP_FAILED);
            }
        }
        at+=c[1];
    }
    auto result=inspectMainImage(fd,getpid(),pin.offset,pin.size,base,pin);
    assert(!result.error && result.verdictMatched && result.mountReadonly);
    auto wrong=pin; wrong.imageHash="bad";
    assert(inspectMainImage(fd,getpid(),pin.offset,pin.size,base,wrong).error);
    std::string output;
    assert(!verifySpringBoardLoad(fd,getpid(),1,output));
    SignedMainValidity state; state.commit({{base,base+90368}});
    std::vector<unsigned char> bytes;
    assert(!identityBytes(state.valid(),springboardIdentifier,1032,bytes));
    assert(bytes.size()==30 && bytes[7]==30);
    std::cout << "identity=" << reinterpret_cast<const char*>(bytes.data()+8) << " status=0x20000001 cdhash=";
    assert(!springboardCdhashBytes(state.valid(),20,bytes));
    for(auto c:bytes) printf("%02x",c);
    puts("");
    assert(springboardCdhashBytes(true,19,bytes)==22);
    assert(identityBytes(true,nullptr,1032,bytes)==2);
    assert(identityBytes(true,springboardIdentifier,8,bytes)==34 && bytes.size()==8);
    assert(!state.prepareWritable(getpid(),base+86016,4096)); // data was already writable
    assert(state.invalidate(base,1));
    assert(identityBytes(state.valid(),springboardIdentifier,1032,bytes)==22);
    assert(springboardCdhashBytes(state.valid(),20,bytes)==45);
    state.commit({{base,base+90368}});
    state.reset(); // Same primitive used by exec and exit hooks.
    assert(identityBytes(state.valid(),springboardIdentifier,1032,bytes)==22);
    assert(mmap(region,4096,PROT_READ,MAP_FIXED|MAP_PRIVATE|MAP_ANONYMOUS,-1,0)==region);
    assert(inspectMainImage(fd,getpid(),pin.offset,pin.size,base,pin).error==ESTALE);
    munmap(region,2*1024*1024);close(fd);
}
