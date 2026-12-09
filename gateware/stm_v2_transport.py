"""Logical STM v2 QSPI adapter. No physical pin map or programming image.

SCF6 occupies 0x000..0x8ff; bridge registers occupy 0xf00..0xf0c.
Attach ONLY to STMStaticV2; do not connect to a legacy SCF5 target.
"""
from migen import Module, Signal, If, Mux
from qspi_wishbone import QSPIWishbone


class STMTransportV2(Module):
    def __init__(self, wrapper, sys_hz=100_000_000):
        self.submodules.bridge = q = QSPIWishbone()
        self.sck, self.cs_n = q.sck, q.cs_n
        self.dq_i, self.dq_o, self.dq_oe = q.dq_i, q.dq_o, q.dq_oe
        b, f = q.bus, wrapper.bus
        local = Signal()
        served = Signal()
        ack = Signal()
        err = Signal()
        data = Signal(32)
        self.comb += [
            local.eq(b.adr >= 0xf00 // 4),
            f.adr.eq(b.adr), f.dat_w.eq(b.dat_w), f.sel.eq(b.sel),
            f.we.eq(b.we), f.cyc.eq(b.cyc & ~local), f.stb.eq(b.stb & ~local),
            b.ack.eq(ack | f.ack), b.err.eq(err | f.err),
            b.dat_r.eq(Mux(local, data, f.dat_r)),
        ]
        self.sync += [
            ack.eq(0), err.eq(0), q.clear_error.eq(0),
            If(~b.cyc | ~b.stb, served.eq(0)),
            If(b.cyc & b.stb & local & ~served,
                served.eq(1),
                If(b.we,
                    If((b.sel == 15) & (b.dat_w == 1) & (b.adr == 0xf04 // 4),
                        q.clear_error.eq(1), ack.eq(1))
                    .Else(err.eq(1))
                ).Else(
                    If(b.adr == 0xf00 // 4, data.eq(q.error), ack.eq(1))
                    .Elif(b.adr == 0xf08 // 4, data.eq(0x53544d32), ack.eq(1))
                    .Elif(b.adr == 0xf0c // 4, data.eq(sys_hz), ack.eq(1))
                    .Else(err.eq(1))
                )
            )
        ]
