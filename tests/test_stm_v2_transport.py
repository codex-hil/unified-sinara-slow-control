"""Real QSPI RTL/local decoder/direction FSM against a small Wishbone fixture.

This verifies the adapter, not the SCF6 core or physical PCB.
"""
import sys
from pathlib import Path
import unittest
import os
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
for path in ['gateware', 'references/migen', 'references/misoc', 'references/litex']:
    sys.path.insert(0, str(ROOT/path))
from migen import Module
from migen.sim import run_simulation
from litex.soc.interconnect import wishbone
from stm_v2_transport import STMTransportV2


class STMTransportTests(unittest.TestCase):
    def test_transport_namespace_and_fault_clear(self):
        self.exercise_fixture()

    def test_real_scf6_core_and_latched_direction_service(self):
        # Serial pin traffic involves tens of thousands of cycles in the full
        # eight-slot core. Use compiled RTL simulation instead of interpreting
        # that entire design for every QSPI clock in Migen's Python simulator.
        from migen.fhdl import verilog
        from fabric_v2_wrappers import STMStaticQSPIv2
        dut = STMStaticQSPIv2(depth=16, direction_half_period=1)
        q = dut.qspi
        ports = [q.sck,q.cs_n,q.dq_i,q.dq_o,q.dq_oe]
        for port,name in zip(ports,['qspi_sck','qspi_cs_n','qspi_dq_i','qspi_dq_o','qspi_dq_oe']):
            port.name_override = name
        out = ROOT/'work/stm-v2-rtl'
        out.mkdir(parents=True,exist_ok=True)
        source = out/'qspi_scf6.v'
        source.write_text(str(verilog.convert(dut,ios=set(ports),name='stm_v2_qspi')))
        tool = os.environ.get('IVERILOG') or shutil.which('iverilog') or '/srv/codex-hil-data/toolchains/gatemate/oss-cad-suite/bin/iverilog'
        vvp = str(Path(tool).with_name('vvp'))
        compiled = subprocess.run([tool,'-g2012','-s','tb','-o',str(out/'simulation'),str(source),
                        str(ROOT/'tests/stm_v2_qspi_tb.v')],text=True,capture_output=True,timeout=60)
        (out/'compile.log').write_text(compiled.stdout+compiled.stderr)
        self.assertEqual(compiled.returncode,0,compiled.stdout+compiled.stderr)
        result = subprocess.run([vvp,str(out/'simulation')],text=True,capture_output=True,timeout=30)
        (out/'simulation.log').write_text(result.stdout+result.stderr)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn('STM_V2_QSPI_PASS',result.stdout)

    def exercise_fixture(self):
        class Fixture(Module):
            def __init__(self):
                self.bus = b = wishbone.Interface(data_width=32, adr_width=22)
                self.comb += [b.ack.eq(b.cyc & b.stb & (b.adr == 11) & ~b.we),
                              b.err.eq(b.cyc & b.stb & ((b.adr != 11) | b.we)),
                              b.dat_r.eq(16)]
        dut = Module()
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
        run_simulation(dut, bench())
