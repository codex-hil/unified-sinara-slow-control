"""Host handshake safeguards, synthetic serial peer; no hardware claim."""
import struct
import unittest
import zlib
from sinara_slow.fpga_flash import FPGAFlash, validate_flash
from sinara_slow.errors import ControlError


class Peer:
    def __init__(self, replies):
        self.replies = iter(replies)
        self.packets = []
    def write(self, packet):
        self.packets.append(packet)
        assert packet[:4] == b'STV2' and packet[6:8] == b'\x04\x00'
        assert zlib.crc32(packet[:16]) == int.from_bytes(packet[16:], 'little')
        return len(packet)
    def flush(self):
        pass
    def read(self, size):
        value = next(self.replies)
        if isinstance(value, bytes):
            return value
        result, state = value
        body = struct.pack('<4sHBBII', b'STR2', int.from_bytes(self.packets[-1][4:6], 'little'),
                           result, state, 0, 0)
        return body + struct.pack('<I', zlib.crc32(body))


class STV2FlashTests(unittest.TestCase):
    def test_drain_then_reset_ack(self):
        peer = Peer([(3,4), (0,5)])
        FPGAFlash._stv2_enter(peer)
        self.assertEqual(len(peer.packets), 2)
        self.assertNotEqual(peer.packets[0][4:6], peer.packets[1][4:6])
    def test_lost_corrupt_or_refused_ack_is_not_replayed(self):
        for reply in [b'', b'\0'*20, (1,0), (3,1), (2,3)]:
            peer = Peer([reply])
            with self.assertRaises(ControlError):
                FPGAFlash._stv2_enter(peer)
            self.assertEqual(len(peer.packets), 1)
