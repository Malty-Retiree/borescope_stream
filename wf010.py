"""Experimental WF010/020 record-to-MJPEG filter (OpenScope method D)."""
import struct
import sys

SOI = b'\xff\xd8'
EOI = b'\xff\xd9'


def records(stream):
    # Buffered reads on stdin span short TCP writes from the upstream client.
    while True:
        header = stream.read(41)
        if not header:
            return
        if len(header) != 41 or not header.startswith(b'BoundaryS'):
            raise ValueError('invalid or partial record header')
        size, number = struct.unpack_from('<I4xI', header, 13)
        if not 1 <= size <= 2_000_000:
            raise ValueError('invalid record length')
        data = stream.read(size)
        if len(data) != size or stream.read(9) != b'BoundaryE':
            raise ValueError('truncated record or invalid trailer')
        yield number, data


def restore(payload):
    # Michael Karr's midpoint correction, applied once to the entire group.
    data = bytearray(payload)
    data[len(data) // 2] ^= 0xff
    end = data.rfind(EOI)
    if not data.startswith(SOI) or end < 0 or any(data[end + 2:]):
        return None
    return bytes(data[:end + 2])


def frames(stream):
    group = bytearray()
    count = 0
    expected = None
    for number, data in records(stream):
        if number != expected:
            group.clear()
            count = 0
        expected = (number + 1) % (1 << 32)
        if data.startswith(SOI):
            if group:
                image = restore(group)
                if image:
                    yield image
            group.clear()
            count = 0
        elif not group:
            continue
        count += 1
        if count > 16 or len(group) + len(data) > 3_000_000:
            raise ValueError('JPEG assembly limit exceeded')
        group.extend(data)
    if group:
        image = restore(group)
        if image:
            yield image


if __name__ == '__main__':
    try:
        for frame in frames(sys.stdin.buffer):
            sys.stdout.buffer.write(frame)
            sys.stdout.buffer.flush()
    except ValueError as error:
        sys.exit(str(error))
    except BrokenPipeError:
        sys.exit(0)
