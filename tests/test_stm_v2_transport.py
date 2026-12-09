"""Real QSPI RTL/local decoder/direction FSM against a small Wishbone fixture.

This verifies the adapter, not the SCF6 core or physical PCB.
"""
import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
for path in ['gateware', 'references/migen', 'references/misoc', 'references/litex']:
    sys.path.insert(0, str(ROOT/path))
from migen import Module, Signal
from migen.sim import run_simulation
from litex.soc.interconnect import wishbone
from direction import DirectionController
from stm_v2_transport import STMTransportV2


class STMTransportTests(unittest.TestCase):
    def test_namespace_fault_clear_and_direction_handshake(self):
        self.exercise(False)

    def test_real_scf6_core_and_latched_direction_service(self):
        self.exercise(True)

    def exercise(self, real):
        class Fixture(Module):
            def __init__(self):
                self.bus = b = wishbone.Interface(data_width=32, adr_width=22)
                self.submodules.fabric = f = Module()
                f.quiescent = Signal(reset=1)
                self.submodules.directions = d = DirectionController(48, half_period=1)
                self.apply = Signal()
                self.comb += [d.apply.eq(self.apply), d.requested.eq(0xa55ac33c5aa5),
                              d.quiescent.eq(f.quiescent),
                              b.ack.eq(b.cyc & b.stb & (b.adr == 11) & ~b.we),
                              b.err.eq(b.cyc & b.stb & ((b.adr != 11) | b.we)),
                              b.dat_r.eq(16)]
        dut = Module()
        if real:
            from fabric_v2_wrappers import STMStaticV2
            wrapper = STMStaticV2(depth=16, direction_half_period=1)
        else:
            wrapper = Fixture()
        dut.submodules.wrapper = wrapper
        dut.submodules.transport = transport = STMTransportV2(wrapper)

        def bench():
            q = transport.bridge
            def wait(n=8):
                for _ in range(n):
                    yield
            def clock(nibble=0, read=False):
                yield q.sck.eq(0)
                yield q.dq_i.eq(nibble)
                yield from wait()
                value = (yield q.dq_o) if read else 0
                yield q.sck.eq(1)
                yield from wait()
                return value
            def word(value):
                for shift in range(28, -1, -4):
                    yield from clock((value >> shift) & 15)
            def begin(op, address):
                yield q.cs_n.eq(1)
                yield q.sck.eq(0)
                yield from wait()
                yield q.cs_n.eq(0)
                yield from wait()
                yield from word(op << 24 | address)
            def end():
                yield q.cs_n.eq(1)
                yield from wait()
                self.assertEqual((yield q.dq_oe), 0)
            def read(address):
                yield from begin(0x0b, address)
                for _ in range(8):
                    yield from clock()
                value = 0
                for _ in range(8):
                    value = value << 4 | (yield from clock(read=True))
                yield from end()
                return value
            def write(address, value):
                yield from begin(0x32, address)
                yield from word(value)
                yield from end()
            self.assertEqual((yield from read(0x2c)), 16)  # core depth, not bridge status
            self.assertEqual((yield from read(0xf08)), 0x53544d32)
            self.assertEqual((yield from read(0xf0c)), 100_000_000)
            self.assertEqual((yield from read(0xf00)), 0)
            yield from write(0x108, 0xdeadbeef)  # fixture ERR; never retry implicitly
            self.assertEqual((yield from read(0xf00)), 2)
            yield from write(0xf04, 1)
            self.assertEqual((yield from read(0xf00)), 0)
            if real:
                self.assertEqual((yield from read(0)), 0x53434636)
                self.assertEqual((yield from read(4)), 0x20000)
                self.assertEqual((yield from read(8)), 0x10083f)
                for address, value in [(0x114,0x1004),(0x11c,1<<8),(0x128,0x4321),
                                       (0x12c,0),(0x130,1),(0x30,1)]:
                    yield from write(address,value)
                self.assertEqual((yield from read(0xf00)), 0)
                self.assertEqual((yield from read(0x34)), 6)
                self.assertEqual((yield from read(0x38)), 1)
                self.assertEqual((yield wrapper.directions.active), 1)
                yield from write(0x100,0)  # admission unblocked => direction apply forbidden
                yield from write(0x30,1)
                self.assertEqual((yield from read(0xf00)), 2)
        run_simulation(dut, bench())
