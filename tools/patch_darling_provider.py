#!/usr/bin/env python3
"""Add a checked reexport to a separate copy of a Darling host provider."""
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from xsim.macho import MachO
from tools.patch_darling_kernel import LIBRARY,uleb


def patch(original, destination, platform_init=False, redirects=None):
    if original.resolve() == destination.resolve():
        raise ValueError("destination must differ from the original")
    image = MachO.open(original)
    if struct.unpack_from("<I", image.data, 12)[0] != 6:
        raise ValueError("expected a dynamic library")
    for kind, offset, size in image.commands:
        if kind in (0xc, 0x8000001f):
            name_offset = struct.unpack_from("<I", image.data, offset + 8)[0]
            if image.data[offset + name_offset:offset + size].split(b"\0", 1)[0] == LIBRARY.encode():
                raise ValueError("input already loads the adapter")
    size = (24 + len(LIBRARY) + 1 + 7) // 8 * 8
    end = 32 + image.command_size
    first_section = min(struct.unpack_from("<I", image.data, offset + 72 + 48)[0]
                        for kind, offset, command_size in image.commands
                        if kind == 0x19 and command_size >= 152 and
                        struct.unpack_from("<I", image.data, offset + 64)[0])
    if end + size > first_section or any(image.data[end:end + size]):
        raise ValueError("no safe load-command padding")
    command = struct.pack("<6I", 0x8000001f, size, 24, 0, 0, 0x10000) + LIBRARY.encode() + b"\0"
    output = bytearray(image.data)
    output[end:end + size] = command.ljust(size, b"\0")
    count = struct.unpack_from("<I", output, 16)[0]
    struct.pack_into("<II", output, 16, count + 1, image.command_size + size)
    flags = struct.unpack_from("<I", output, 24)[0]
    struct.pack_into("<I", output, 24, flags & ~0x100000)
    hook = None
    if platform_init and redirects:
        raise ValueError("combined initializer/function redirects are unsupported")
    if platform_init:
        hook = hook_platform_init(image, output, end + size)
    if redirects:
        hook = hook_exports(image, output, redirects)
    MachO(bytes(output))
    destination.write_bytes(output)
    report = {"original": str(original.resolve()), "reexport": LIBRARY,
              "original_sha256": hashlib.sha256(original.read_bytes()).hexdigest(),
              "patched_sha256": hashlib.sha256(output).hexdigest(), "platform_init_hook": hook if platform_init else None,
              "export_hooks": hook if redirects else None}
    destination.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def hook_platform_init(image, output, header_end):
    """Redirect the verified PFZ call through a wrapper, preserving its body."""
    initializer = image.symbols["___libplatform_init"]
    original_pfz = image.symbols["___pfz_setup"]
    call = initializer + 28
    call_offset = image.file_offset(call)
    if output[call_offset:call_offset + 5] != b"\xe8" + struct.pack("<i", original_pfz - call - 5):
        raise ValueError("unsupported platform initializer; refusing to redirect")
    text = next(segment for segment in image.segments if segment.name == "__TEXT")
    data = next(segment for segment in image.segments if segment.name == "__DATA")
    data_command = next(offset for kind, offset, _ in image.commands if kind == 0x19 and
                        image.data[offset + 8:offset + 24].split(b"\0", 1)[0] == b"__DATA")
    sections = struct.unpack_from("<I", image.data, data_command + 64)[0]
    occupied_end = max(struct.unpack_from("<Q", image.data, data_command + 72 + 80 * index + 32)[0] +
                       struct.unpack_from("<Q", image.data, data_command + 72 + 80 * index + 40)[0]
                       for index in range(sections))
    slot = (occupied_end + 7) // 8 * 8
    slot_file = data.file_offset + slot - data.address
    linkedit = next(segment for segment in image.segments if segment.name == "__LINKEDIT")
    if slot + 8 > data.address + data.size or slot_file + 8 > linkedit.file_offset or any(output[slot_file:slot_file + 8]):
        raise ValueError("no empty platform data slot")
    struct.pack_into("<Q", output, data_command + 48, max(data.file_size, slot_file + 8 - data.file_offset))
    first_text = min(struct.unpack_from("<I", image.data, offset + 72 + 48)[0]
                     for kind, offset, size in image.commands if kind == 0x19 and size >= 152 and
                     image.data[offset + 8:offset + 24].split(b"\0", 1)[0] == b"__TEXT")
    stub_file = (header_end + 7) // 8 * 8
    if stub_file + 6 > first_text or any(output[stub_file:stub_file + 6]):
        raise ValueError("no empty executable header padding")
    stub = text.address + stub_file - text.file_offset
    output[stub_file:stub_file + 6] = b"\xff\x25" + struct.pack("<i", slot - stub - 6)
    output[call_offset:call_offset + 5] = b"\xe8" + struct.pack("<i", stub - call - 5)
    info = next(offset for kind, offset, _ in image.commands if kind == 0x80000022)
    bind_offset, bind_size = struct.unpack_from("<II", image.data, info + 16)
    binds = image.data[bind_offset:bind_offset + bind_size].rstrip(b"\0")
    if not binds or binds[-1] != 0x90:
        raise ValueError("unsupported platform binding stream")
    ordinal = sum(kind in (0xc, 0x80000018, 0x8000001f, 0x80000023) for kind, _, _ in image.commands) + 1
    segment = list(image.segments).index(data)
    if ordinal > 15 or segment > 15:
        raise ValueError("unsupported platform binding ordinal")
    binds += bytes([0x10 | ordinal, 0x40]) + b"_xsim_platform_pfz_setup\0\x51\x60\0"
    binds += bytes([0x70 | segment]) + uleb(slot - data.address) + b"\x90\0"
    binds = binds.ljust((len(binds) + 7) // 8 * 8, b"\0")
    bind_end = bind_offset + bind_size
    growth = len(binds) - bind_size
    output[bind_offset:bind_end] = binds
    offset_fields = {2:(8,16), 0xb:(32,40,48,56,64,72), 0x80000022:(8,16,24,32,40),
                     0x1d:(8,), 0x1e:(8,), 0x26:(8,), 0x29:(8,), 0x2b:(8,), 0x2e:(8,),
                     0x80000033:(8,), 0x80000034:(8,)}
    for kind, offset, _ in image.commands:
        for field in offset_fields.get(kind, ()):
            value = struct.unpack_from("<I", output, offset + field)[0]
            if value >= bind_end:
                struct.pack_into("<I", output, offset + field, value + growth)
    struct.pack_into("<I", output, info + 20, len(binds))
    link_command = next(offset for kind, offset, _ in image.commands if kind == 0x19 and
                        image.data[offset + 8:offset + 24].split(b"\0", 1)[0] == b"__LINKEDIT")
    span = len(output) - linkedit.file_offset
    struct.pack_into("<Q", output, link_command + 48, span)
    struct.pack_into("<Q", output, link_command + 32, (span + 4095) // 4096 * 4096)
    return {"initializer": initializer, "original_pfz": original_pfz,
            "redirected_call": call, "stub": stub, "bind_slot": slot}


def hook_exports(image, output, redirects):
    """Redirect checked x86_64 entries through new real provider implementations."""
    data=next(segment for segment in image.segments if segment.name=="__DATA")
    data_command=next(offset for kind,offset,_ in image.commands if kind==0x19 and
                      image.data[offset+8:offset+24].split(b"\0",1)[0]==b"__DATA")
    sections=struct.unpack_from("<I",image.data,data_command+64)[0]
    occupied=max(struct.unpack_from("<Q",image.data,data_command+72+80*i+32)[0]+
                 struct.unpack_from("<Q",image.data,data_command+72+80*i+40)[0] for i in range(sections))
    slot=(occupied+7)//8*8
    slot_file=data.file_offset+slot-data.address
    linkedit=next(segment for segment in image.segments if segment.name=="__LINKEDIT")
    span=len(redirects)*8
    if slot+span>data.address+data.size:
        raise ValueError("no safe provider redirect slots")
    offset_fields={2:(8,16),0xb:(32,40,48,56,64,72),0x80000022:(8,16,24,32,40),
                   0x1d:(8,),0x1e:(8,),0x26:(8,),0x29:(8,),0x2b:(8,),0x2e:(8,),
                   0x80000033:(8,),0x80000034:(8,)}
    link_command=next(offset for kind,offset,_ in image.commands if kind==0x19 and
                      image.data[offset+8:offset+24].split(b"\0",1)[0]==b"__LINKEDIT")
    link_file=linkedit.file_offset
    if slot_file+span>link_file:
        # Materialize the existing zero-filled DATA page before LINKEDIT.
        # Existing virtual addresses and zero-fill sections remain unchanged.
        padding=(slot_file+span-link_file+4095)//4096*4096
        output[link_file:link_file]=b"\0"*padding
        for kind,offset,_ in image.commands:
            for field in offset_fields.get(kind,()):
                value=struct.unpack_from("<I",output,offset+field)[0]
                if value>=link_file:struct.pack_into("<I",output,offset+field,value+padding)
        link_file+=padding
        struct.pack_into("<Q",output,link_command+40,link_file)
    if any(output[slot_file:slot_file+span]):raise ValueError("nonempty provider redirect slots")
    struct.pack_into("<Q",output,data_command+48,max(data.file_size,slot_file+span-data.file_offset))
    info=next(offset for kind,offset,_ in image.commands if kind==0x80000022)
    bind_offset,bind_size=struct.unpack_from("<II",output,info+16)
    binds=bytes(output[bind_offset:bind_offset+bind_size]).rstrip(b"\0")
    if not binds or binds[-1]!=0x90:raise ValueError("unsupported provider binding stream")
    ordinal=sum(kind in (0xc,0x80000018,0x8000001f,0x80000023) for kind,_,_ in image.commands)+1
    segment=list(image.segments).index(data)
    if ordinal>15 or segment>15:raise ValueError("unsupported provider bind ordinal")
    hooks=[]
    for index,(symbol,target) in enumerate(redirects.items()):
        entry=image.symbols[symbol];offset=image.file_offset(entry)
        if output[offset:offset+4]!=bytes.fromhex("554889e5"):
            raise ValueError(f"unsupported {symbol} prologue")
        address=slot+index*8
        output[offset:offset+8]=b"\xff\x25"+struct.pack("<i",address-entry-6)+b"\x90\x90"
        binds+=bytes([0x10|ordinal,0x40])+target.encode()+b"\0\x51\x60\0"
        binds+=bytes([0x70|segment])+uleb(address-data.address)+b"\x90"
        hooks.append({"symbol":symbol,"target":target,"entry":entry,"bind_slot":address})
    binds+=b"\0";binds=binds.ljust((len(binds)+7)//8*8,b"\0")
    bind_end=bind_offset+bind_size;growth=len(binds)-bind_size
    output[bind_offset:bind_end]=binds
    offset_fields={2:(8,16),0xb:(32,40,48,56,64,72),0x80000022:(8,16,24,32,40),
                   0x1d:(8,),0x1e:(8,),0x26:(8,),0x29:(8,),0x2b:(8,),0x2e:(8,),
                   0x80000033:(8,),0x80000034:(8,)}
    for kind,offset,_ in image.commands:
        for field in offset_fields.get(kind,()):
            value=struct.unpack_from("<I",output,offset+field)[0]
            if value>=bind_end:struct.pack_into("<I",output,offset+field,value+growth)
    struct.pack_into("<I",output,info+20,len(binds))
    link_command=next(offset for kind,offset,_ in image.commands if kind==0x19 and
                      image.data[offset+8:offset+24].split(b"\0",1)[0]==b"__LINKEDIT")
    span=len(output)-link_file
    struct.pack_into("<Q",output,link_command+48,span)
    struct.pack_into("<Q",output,link_command+32,(span+4095)//4096*4096)
    return hooks
