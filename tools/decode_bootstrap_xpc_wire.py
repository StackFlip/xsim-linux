"""Offline decoder for the bounded XPC types seen in the preferences request."""
import struct


def decode_wire(data):
    if len(data) < 40:
        raise ValueError('short Mach/XPC message')
    header = dict(zip(('bits', 'size', 'remote', 'local', 'voucher', 'id'),
                      struct.unpack_from('<6I', data)))
    if header['size'] != len(data) or data[24:28] != b'?cpx':
        raise ValueError('wire size or XPC magic mismatch')
    position = 32

    def take(size):
        nonlocal position
        if size < 0 or position + size > len(data):
            raise ValueError('truncated value')
        result = data[position:position + size]
        position += size
        return result

    def integer():
        return struct.unpack('<I', take(4))[0]

    def value(depth=0):
        nonlocal position
        if depth > 32:
            raise ValueError('nesting bound')
        kind = integer()
        if kind in (0xf000, 0xe000):
            size = integer()
            end = position + size
            count = integer()
            if end > len(data) or count > len(data) // 4:
                raise ValueError('invalid collection bounds')
            result = {} if kind == 0xf000 else []
            for _ in range(count):
                if kind == 0xf000:
                    key = bytearray()
                    while True:
                        char = take(1)
                        if char == b'\0':
                            break
                        key.extend(char)
                    take((-position) % 4)
                    result[key.decode()] = value(depth + 1)
                else:
                    result.append(value(depth + 1))
            if position != end:
                raise ValueError('collection length mismatch')
            return result
        if kind in (0x3000, 0x4000):
            return struct.unpack('<q' if kind == 0x3000 else '<Q', take(8))[0]
        if kind == 0x2000:
            return bool(integer())
        if kind == 0x1000:
            return None
        if kind in (0x9000, 0x8000):
            payload = take(integer())
            take((-position) % 4)
            return payload.rstrip(b'\0').decode() if kind == 0x9000 else payload.hex()
        raise ValueError('unsupported XPC type %#x' % kind)

    payload = value()
    if position != len(data):
        raise ValueError('trailing wire bytes')
    return dict(header=header, version=struct.unpack_from('<I', data, 28)[0],
                payload=payload, decoded_end=position, wire_size=len(data))
