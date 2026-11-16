"""Read a first Objective-C throw without executing any inferior functions."""
import json
import os
from pathlib import Path
import struct
import time


def read_object(memory, address):
    def u64(p): return struct.unpack('<Q', memory(p, 8))[0]
    def u32(p): return struct.unpack('<I', memory(p, 4))[0]
    def cstr(p):
        result = bytearray()
        for i in range(2048):
            b = memory(p+i, 1)[0]
            if not b: break
            result.append(b)
        return result.decode('utf8', errors='replace')
    def describe(p):
        row = {'address': hex(p)}
        if not p: return row
        try:
            row['raw'] = memory(p, 64).hex()
            cls = u64(p) & 0x00007ffffffffff8
            row['class_pointer'] = hex(cls)
            rw = u64(cls+32) & 0x00007ffffffffff8
            ro = u64(rw+8)
            if ro & 1: ro = u64(ro & ~1)
            row['class_name'] = cstr(u64(ro+24))
            row['ro'] = hex(ro)
            # CFString storage: low flag bit 0 = eight bit, 0x10 = inline.
            flags = u32(p+8)
            row['cf_flags'] = hex(flags)
            inline = not flags & 0x60
            has_length_byte = flags & 5 == 4
            data = p+16 if inline else u64(p+16)
            length = memory(data,1)[0] if has_length_byte else u64(p+16 if inline else p+24)
            if not has_length_byte and inline: data += 8
            if has_length_byte: data += 1
            if 0 < length <= 2048 and data:
                wide = bool(flags & 0x10)
                row['string_candidate'] = memory(data, length*(2 if wide else 1)).decode('utf-16-le' if wide else 'utf8', errors='replace')
            ivars = u64(ro+48)
            row['ivars'] = []
            if ivars:
                stride, count = u32(ivars), u32(ivars+4)
                if 0 < stride <= 64 and count <= 64:
                    for i in range(count):
                        ent = ivars+8+i*stride
                        offset = u32(u64(ent))
                        row['ivars'].append({'name':cstr(u64(ent+8)), 'offset':offset, 'value':hex(u64(p+offset))})
        except Exception as error: row['error'] = str(error)
        return row
    row = describe(address)
    row['fields'] = []
    for offset in range(8, 64, 8):
        try: row['fields'].append({'offset':offset, **describe(u64(address+offset))})
        except Exception as error: row['fields'].append({'offset':offset, 'error':str(error)})
    return row


def observe():
    import gdb
    cfg = json.loads(os.environ['XSIM_EXCEPTION_CONFIG'])
    inf = gdb.selected_inferior()
    result = dict(config=cfg, started=time.time(), signals=[])
    bp = None
    pending = None
    def cmd(s):
        try: return gdb.execute(s, to_string=True)
        except gdb.error as e: return str(e)
    try:
        stat = Path('/proc/%s/stat' % inf.pid).read_text()
        assert stat[stat.rindex(')')+2:].split()[19] == cfg['starttime']
        result['pid'] = inf.pid
        for s in ('set pagination off','set confirm off','set print thread-events off',
                  'handle all nostop noprint pass','handle SIGTRAP SIGSEGV SIGBUS SIGILL SIGABRT stop print nopass'):
            cmd(s)
        bp = gdb.Breakpoint('*'+str(cfg['breakpoint']))
        if cfg.get('fixture_go'): Path(cfg['fixture_go']).touch()
        resume = 'continue'
        while True:
            gdb.execute(resume, to_string=True)
            pc = int(gdb.parse_and_eval('$pc'))
            if pc == cfg['breakpoint']:
                result['outcome'] = 'throw'
                break
            signo = int(gdb.parse_and_eval('$_siginfo.si_signo'))
            result['signals'].append(signo)
            if signo != 5:
                pending = signo; result['outcome'] = 'fault-before-throw'; break
            resume = 'signal SIGTRAP'
        result['maps'] = Path('/proc/%s/maps' % inf.pid).read_text()
        result['thread'] = list(gdb.selected_thread().ptid)
        result['registers'] = cmd('info all-registers')
        result['backtrace'] = cmd('bt 48')
        regs = {r:int(gdb.parse_and_eval('$'+r)) for r in ('rip','rsp','rbp','rdi','rsi','rdx','rcx','r8','r9')}
        result['register_values'] = regs
        memory = lambda p,n: bytes(inf.read_memory(p,n))
        result['object'] = read_object(memory, regs['rdi']) if result['outcome']=='throw' else None
        result['stack_address'] = regs['rsp']
        stack_end = next(int(line.split()[0].split('-')[1],16) for line in result['maps'].splitlines() if int(line.split()[0].split('-')[0],16) <= regs['rsp'] < int(line.split()[0].split('-')[1],16))
        result['stack_hex'] = memory(regs['rsp'], min(16384,stack_end-regs['rsp'])).hex()
        result['frames'] = [{'pc':regs['rip']}, {'pc':struct.unpack('<Q',memory(regs['rsp'],8))[0]}]
        frame = regs['rbp']
        for _ in range(48):
            if not regs['rsp'] <= frame < regs['rsp']+(16<<20): break
            prev, ret = struct.unpack('<QQ',memory(frame,16))
            result['frames'].append({'frame':frame,'pc':ret,'stack_hex':memory(frame,256).hex()})
            if prev <= frame or prev-frame > 1<<20: break
            frame=prev
    except (Exception, KeyboardInterrupt) as error:
        result.update(outcome='observer-error', error=repr(error))
    finally:
        if bp: bp.delete()
        if inf.pid:
            if pending: cmd('handle '+str(pending)+' stop print pass')
            result['detach'] = cmd('detach')
        result['finished'] = time.time()
        Path(cfg['output']).write_text(json.dumps(result,indent=2)+'\n')


if __name__ == '__main__': observe()
