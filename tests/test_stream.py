import io
import struct
import unittest

from wf010 import frames


def record(n, data):
    header = struct.pack('<8I', 65536, len(data), 0, n, n, 65537, 1024, 768)
    return b'BoundaryS' + header + data + b'BoundaryE'


def decode(data):
    return list(frames(io.BytesIO(data)))


class StreamTest(unittest.TestCase):
    # Framing fixtures only. The bytes between JPEG markers are synthetic.
    original = b'\xff\xd8abcdefgh\xff\xd9'
    wire = b'\xff\xd8abcd\x9afgh\xff\xd9'
    padded = b'\xff\xd8abcdef\x98h\xff\xd9\0\0\0\0'

    def test_fragmented_padded_and_rollover(self):
        stream = (record(0xffffffff, self.padded[:7]) +
                  record(0, self.padded[7:]) + record(1, self.wire))
        self.assertEqual(decode(stream), [self.original] * 2)

    def test_gap_and_orphans(self):
        stream = (record(1, b'orphan') + record(2, self.wire[:8]) +
                  record(4, self.wire[8:]) + record(5, self.wire))
        self.assertEqual(decode(stream), [self.original])

    def test_missing_end_and_bad_padding(self):
        self.assertEqual(decode(record(0, self.wire[:-2]) +
                                record(1, self.padded + b'x')), [])

    def test_length_delimited(self):
        data = b'\xff\xd8BoundaryE0123456789\xff\xd9'
        wire = bytearray(data)
        wire[len(data) // 2] ^= 255
        self.assertEqual(decode(record(0, wire)), [data])

    def test_invalid_input(self):
        good = record(0, self.wire)
        for data in (good[:12], good[:-1], good[:-1] + b'X', record(0, b''),
                     good[:13] + b'\xff' * 4 + good[17:]):
            with self.assertRaises(ValueError):
                decode(data)

    def test_bound(self):
        with self.assertRaises(ValueError):
            decode(record(0, self.wire) + b''.join(
                record(i, b'x') for i in range(1, 17)))
