"""Apply bounded reply ownership diagnostics to the pinned server source."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def instrument(root):
 root=Path(root)
 def edit(name, old, new):
  p=root/name;s=p.read_text();assert old in s,(name,old);p.write_text(s.replace(old,new))
 (root/'internal-include/darlingserver/saved_reply_ring.hpp').write_bytes((ROOT/'tools/saved_reply_ring.hpp').read_bytes())
 edit('internal-include/darlingserver/thread.hpp','#include <memory>','#include <memory>\n#include <darlingserver/saved_reply_ring.hpp>')
 edit('internal-include/darlingserver/thread.hpp','\t\tpid_t _tid;', '''\t\tSavedReplyCapture::Ring _replyEvents;
        void _recordReply(const char* kind, const Message* message = nullptr);
        void _dumpReplyCollision(const Message& incoming);
\t\tpid_t _tid;''')
 edit('src/thread.cpp','#include <fstream>','#include <fstream>\n#include <unistd.h>')
 p=root/'src/thread.cpp'
 p.write_text(p.read_text()+'''
// Called only while this thread's _rwlock is held.
void DarlingServer::Thread::_recordReply(const char* kind, const Message* message) {
 SavedReplyCapture::Event e;
 e.kind=kind; e.lifetime=_eid; e.pid=_process->id(); e.darwinPid=_process->nsid();
 e.tid=_tid; e.darwinTid=_nstid; e.depth=_interrupts.size(); e.pending=_pendingInterrupts.size();
 e.active=_activeCall?int(_activeCall->number()):-1;
 e.call=_pendingCall?int(_pendingCall->number()):-1;
 e.interrupted=(!_interrupts.empty() && _interrupts.top().interruptedCall)?int(_interrupts.top().interruptedCall->number()):-1;
 if(message) {
  e.length=message->data().size(); e.descriptors=message->descriptors().size();
  if(e.length>=8) {e.header=true; memcpy(&e.number,message->data().data(),4); memcpy(&e.code,message->data().data()+4,4);}
  auto address=message->address(); e.addressSize=address.rawSize();
  memcpy(e.address.data(),&address.raw(),std::min(e.addressSize,e.address.size()));
 }
 _replyEvents.record(e);
}
void DarlingServer::Thread::_dumpReplyCollision(const Message& incoming) {
 static Log captureLog("saved-reply-capture");
 _recordReply("collision-existing", &*_interrupts.top().savedReply);
 _recordReply("collision-incoming", &incoming);
 if(_pendingSavedReply) _recordReply("collision-pending", &*_pendingSavedReply);
 _replyEvents.dump([&](const std::string& line){captureLog.warning()<<line<<captureLog.endLog;});
 SavedReplyCapture::dumpUnowned([&](const std::string& line){captureLog.warning()<<line<<captureLog.endLog;});
 // Resolve address to inode and sender FD only on collision, never on the hot path.
 auto address=incoming.address();
 auto size=address.rawSize();
 std::string path;
 if(size>offsetof(sockaddr_un,sun_path)) {
  auto n=std::min(size- offsetof(sockaddr_un,sun_path),sizeof(address.raw().sun_path));
  path.assign(address.raw().sun_path,n);
  if(!path.empty() && path[0]=='\\0')path[0]='@';
  while(!path.empty() && path.back()=='\\0')path.pop_back();
 }
 bool found=false;
 std::ifstream unixTable("/proc/"+std::to_string(_process->id())+"/net/unix");
 std::string line;
 while(std::getline(unixTable,line)) {
  std::istringstream row(line);std::string f,inode,socketPath;
  for(int i=0;i<6;++i)row>>f;
  row>>inode;std::getline(row,socketPath);
  auto first=socketPath.find_first_not_of(' ');
  if(first==std::string::npos || socketPath.substr(first)!=path)continue;
  found=true;
  captureLog.warning()<<"sender_socket inode="<<inode<<" path="<<path<<captureLog.endLog;
  std::error_code ec;
  auto directory="/proc/"+std::to_string(_process->id())+"/fd";
  for(auto it=std::filesystem::directory_iterator(directory,ec);!ec && it!=std::filesystem::directory_iterator();it.increment(ec)) {
   auto target=std::filesystem::read_symlink(it->path(),ec);
   if(!ec && target.string()=="socket:["+inode+"]")captureLog.warning()<<"sender_socket fd="<<it->path().filename().string()<<" inode="<<inode<<captureLog.endLog;
   ec.clear();
  }
 }
 if(!found)captureLog.warning()<<"sender_socket unresolved (no matching live /proc socket)"<<captureLog.endLog;
}
''')
 edit('src/thread.cpp','\t\t\t_activeCall = nullptr;','\t\t\t_activeCall = nullptr;\n            _recordReply("interrupt-push");')
 edit('src/thread.cpp','\t\t_interrupts.top().savedReply = std::move(reply);','\t\t_recordReply("save-normal", &reply);\n\t\t_interrupts.top().savedReply = std::move(reply);')
 edit('src/thread.cpp','\t\tServer::sharedInstance().sendMessage(std::move(reply));','\t\t_recordReply("send", &reply);\n\t\tServer::sharedInstance().sendMessage(std::move(reply));')
 edit('src/thread.cpp','\t\t\t\tServer::sharedInstance().sendMessage(std::move(*_deferredReply));','\t\t\t\t_recordReply("send-deferred", &*_deferredReply);\n\t\t\t\tServer::sharedInstance().sendMessage(std::move(*_deferredReply));')
 edit('src/thread.cpp','\t\t\tcurrentThreadVar->_interrupts.top().savedReply =', '\t\t\tcurrentThreadVar->_recordReply("pending-transfer", &*currentThreadVar->_pendingSavedReply);\n\t\t\tcurrentThreadVar->_interrupts.top().savedReply =')
 edit('src/call.cpp','\t\t\t\tthread->_pendingSavedReply = std::move(replyToSave);','\t\t\t\tthread->_recordReply("save-pending", &replyToSave);\n\t\t\t\tthread->_pendingSavedReply = std::move(replyToSave);')
 edit('src/call.cpp','\t\t\t\t\tthrow std::runtime_error("Client-pushed reply overwriting existing saved reply");','\t\t\t\t\tthread->_dumpReplyCollision(replyToSave);\n\t\t\t\t\tthrow std::runtime_error("Client-pushed reply overwriting existing saved reply");')
 edit('src/call.cpp','\t\t\t\tthread->_interrupts.top().savedReply = std::move(replyToSave);','\t\t\t\tthread->_recordReply("save-client", &replyToSave);\n\t\t\t\tthread->_interrupts.top().savedReply = std::move(replyToSave);')
 edit('src/call.cpp','\t\tthread->_interrupts.pop();','\t\tthread->_recordReply("interrupt-pop");\n\t\tthread->_interrupts.pop();')
 edit('src/call.cpp','\t\t\tServer::sharedInstance().sendMessage(std::move(*tmp.savedReply));','\t\t\tthread->_recordReply("send-saved", &*tmp.savedReply);\n\t\t\tServer::sharedInstance().sendMessage(std::move(*tmp.savedReply));')
 edit('src/call.cpp','void DarlingServer::Call::sendReply(Message&& reply) {','void DarlingServer::Call::sendReply(Message&& reply) {\n    SavedReplyCapture::recordUnowned(reply);')
