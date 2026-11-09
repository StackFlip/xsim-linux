"""Offline warning-only mk_timer diagnostic build on the pinned trap-95 parent."""
import difflib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tools.build_mk_timer_leeway import WORK as BASE, ROOT, sha, verify_snapshot, inventory

WORK = Path('/mnt/DATA/xsim-linux-cache/kernel-startup-timer-delay-20261109-r1')
PARENT = BASE / 'provider-final'
PIN = '0faf6d9264d0b5e531be8c61d842a3932189fcb5309eef500268dee5d9d1fe6b'
EVIDENCE = ROOT / '.cache/evidence/kernel-startup-timer-delay-20261109-r1'
MK = 'darlingserver/duct-tape/xnu/osfmk/kern/mk_timer.c'
MQ = 'darlingserver/duct-tape/xnu/osfmk/ipc/ipc_mqueue.c'

def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError('patch anchor is not unique: '+old[:80])
    return text.replace(old, new)

def diagnostic_sources(root):
    result = {}
    for name in (MK, MQ):
        text = (root/name).read_text()
        text = once(text, '#include <mach/mach_types.h>' if name == MK else '#include <mach/port.h>',
                    '#include <darlingserver/duct-tape/log.h>\n' + ('#include <mach/mach_types.h>' if name == MK else '#include <mach/port.h>'))
        if name == MK:
            text = once(text, '\t\ttimer->is_armed = FALSE;\n\t\tsimple_unlock(&timer->lock);', '''\t\tdtape_log_warning("XSIM_TIMER expire port=%p now=%llu deadline=%llu", timer->port,
            (unsigned long long)mach_absolute_time(),
            (unsigned long long)timer->mkt_thread_call.tc_soft_deadline);
\t\ttimer->is_armed = FALSE;
\t\tsimple_unlock(&timer->lock);''')
            text = once(text, '\t\t(void) mach_msg_send_from_kernel_proper(&msg.header, sizeof(msg));', '''\t\tmach_msg_return_t xsim_send_result = mach_msg_send_from_kernel_proper(&msg.header, sizeof(msg));
\t\tdtape_log_warning("XSIM_TIMER send-return port=%p now=%llu result=%d", port,
            (unsigned long long)mach_absolute_time(), xsim_send_result);''')
        else:
            text = once(text, '\tboolean_t destroy_msg = FALSE;', '''\tboolean_t destroy_msg = FALSE;
\t/* The kmsg owns its destination reference throughout post. */
\tipc_port_t xsim_port = (ipc_port_t)kmsg->ikm_header->msgh_remote_port;
\tboolean_t xsim_timer = FALSE;''')
            text = once(text, '\tfor (;;) {\n\t\tstruct waitq *waitq', '\txsim_timer = ip_kotype(xsim_port) == IKOT_TIMER;\n\n\tfor (;;) {\n\t\tstruct waitq *waitq')
            text = once(text, '\t/* waitq still locked, thread locked */', '''\t/* waitq still locked, thread locked */
        if (xsim_timer) {
            dtape_log_warning("XSIM_TIMER receiver port=%p name=%u now=%llu set_id=%llu thread=%llu object=%p state=%d", xsim_port,
                mqueue->imq_receiver_name, (unsigned long long)mach_absolute_time(),
                (unsigned long long)waitq->waitq_set_id,
                receiver ? (unsigned long long)receiver->thread_id : 0,
                receiver ? receiver->ith_object : NULL, receiver ? receiver->ith_state : 0);
        }''')
            # Diagnostic records happen after enqueue, without changing queue/knote order.
            text = once(text, '\t\t\t\tif (ipc_kmsg_enqueue_qos(&mqueue->imq_messages, kmsg)) {', '''\t\t\t\tboolean_t xsim_first = ipc_kmsg_enqueue_qos(&mqueue->imq_messages, kmsg);
                if (xsim_timer) {
                    dtape_log_warning("XSIM_TIMER enqueue port=%p now=%llu count=%u", xsim_port,
                        (unsigned long long)mach_absolute_time(), mqueue->imq_msgcount);
                }
\t\t\t\tif (xsim_first) {''')
            text = once(text, '\t\t\tipc_mqueue_peek_on_thread(mqueue, receiver->ith_option, receiver);', '''            if (xsim_timer) dtape_log_warning("XSIM_TIMER enqueue-peek port=%p now=%llu thread=%llu", xsim_port,
                (unsigned long long)mach_absolute_time(), (unsigned long long)receiver->thread_id);
\t\t\tipc_mqueue_peek_on_thread(mqueue, receiver->ith_option, receiver);''')
            text = once(text, '\t\t\treceiver->ith_kmsg = kmsg;', '''            if (xsim_timer) dtape_log_warning("XSIM_TIMER handoff port=%p now=%llu thread=%llu object=%p state=%d", xsim_port,
                (unsigned long long)mach_absolute_time(), (unsigned long long)receiver->thread_id,
                receiver->ith_object, receiver->ith_state);
\t\t\treceiver->ith_kmsg = kmsg;''')
        result[name] = text
    return result

def run(label, command, **kwargs):
    import time
    start = time.monotonic()
    r = subprocess.run(command, capture_output=True, text=True, **kwargs)
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    (EVIDENCE/(label+'.stdout')).write_text(r.stdout)
    (EVIDENCE/(label+'.stderr')).write_text(r.stderr)
    (EVIDENCE/(label+'.json')).write_text(json.dumps(dict(command=command, exit_code=r.returncode, elapsed_seconds=time.monotonic()-start), indent=2)+'\n')
    r.check_returncode()
    return r

def prepare():
    verify_snapshot(PARENT)
    assert sha(PARENT/'snapshot.json') == PIN
    manifest = json.loads((PARENT/'build-provenance.json').read_text())
    assert inventory(BASE/'source') == manifest['timer_source_after']
    changed = diagnostic_sources(BASE/'source')
    WORK.mkdir(exist_ok=True)
    assert not (WORK/'source').exists()
    for name in ('source','wrapper'):
        run('copy-'+name, ['cp','-a','--reflink=auto',str(BASE/name),str(WORK/name)])
    patch = ''
    for name, text in changed.items():
        old = (BASE/'source'/name).read_text()
        (WORK/'source'/name).write_text(text)
        patch += ''.join(difflib.unified_diff(old.splitlines(True),text.splitlines(True),fromfile='a/'+name,tofile='b/'+name))
    (ROOT/'native/patches/darlingserver-startup-timer-diagnostic.patch').write_text(patch)

def build():
    manifest = json.loads((PARENT/'build-provenance.json').read_text())
    after = inventory(WORK/'source')
    before = manifest['timer_source_after']
    assert sorted(k for k in before if before[k] != after[k]) == sorted([MK,MQ])
    command = [a.replace(str(BASE),str(WORK)) for a in manifest['timer_configure']]
    env = dict(os.environ,PATH='/mnt/DATA/xsim-linux-cache/kernel-springboard-csidentity-20261109-r1/host-tools/usr/bin:'+os.environ['PATH'],BISON_PKGDATADIR='/mnt/DATA/xsim-linux-cache/kernel-springboard-csidentity-20261109-r1/host-tools/usr/share/bison')
    run('configure',command,env=env)
    run('build',['cmake','--build',str(WORK/'build'),'--target','darlingserver','--parallel','2'],env=env)
    manifest.update(timer_diagnostic_parent_sha256=PIN,timer_diagnostic_source_after=after,timer_diagnostic_configure=command,binary=str(WORK/'build/server/darlingserver'),binary_sha256=sha(WORK/'build/server/darlingserver'))
    (WORK/'build/build-provenance.json').write_text(json.dumps(manifest,indent=2)+'\n')

def freeze():
    verify_snapshot(PARENT)
    assert sha(PARENT/'snapshot.json') == PIN
    out = WORK/'provider-final'
    out.mkdir()
    replacements = {'darlingserver':WORK/'build/server/darlingserver','build-provenance.json':WORK/'build/build-provenance.json'}
    for name in json.loads((PARENT/'snapshot.json').read_text())['files']:
        dest=out/name;dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(replacements.get(name,PARENT/name),dest)
    for src in [Path(__file__),ROOT/'native/patches/darlingserver-startup-timer-diagnostic.patch',ROOT/'tests/test_startup_timer_diagnostic.py',ROOT/'tests/fixtures/timer_post_host.c']:
        shutil.copy2(src,out/src.name)
    parent=json.loads((PARENT/'snapshot.json').read_text())
    parent.update(parent_snapshot_sha256=PIN,model_id='gpt-6.1-sol',source_commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),runtime_changed=['darlingserver'],files={str(p.relative_to(out)):sha(p) for p in sorted(out.rglob('*')) if p.is_file()})
    (out/'snapshot.json').write_text(json.dumps(parent,indent=2)+'\n')
    for p in [*out.rglob('*'),out]:p.chmod(p.stat().st_mode & ~0o222)
    verify_snapshot(out)
    (EVIDENCE/'frozen.json').write_text(json.dumps(dict(path=str(out),sha256=sha(out/'snapshot.json')),indent=2)+'\n')

if __name__ == '__main__':
    {'prepare':prepare,'build':build,'freeze':freeze}[sys.argv[1]]()
