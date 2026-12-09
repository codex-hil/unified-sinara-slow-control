"""Logical wrappers. Board resource maps must be supplied by reviewed integration."""
from migen import Module, Signal, Cat, If, Mux
from fabric_v2 import StaticFabricV2
from direction import DirectionController


class STMStaticV2(Module):
    def __init__(self, direction_half_period=50, **kwargs):
        self.submodules.fabric = f = StaticFabricV2(direction_service=True, **kwargs)
        self.submodules.directions = d = DirectionController(48, serial=True,
            half_period=direction_half_period, settle_cycles=4)
        self.apply = Signal()
        self.apply_error = Signal()
        # Request must come from the owning wrapper/adapter, never a queue word.
        self.comb += [d.requested.eq(Cat(*[v[8:] for v in f.requested_oe[:6]])),
            d.quiescent.eq(f.quiescent),d.apply.eq((self.apply & d.ready) | f.direction_apply),
            self.apply_error.eq(self.apply & ~d.ready),f.pad_ready.eq(d.valid & ~d.busy & ~d.apply),
            f.direction_ready.eq(d.ready),f.direction_busy.eq(d.busy),
            f.direction_valid.eq(d.valid),f.direction_active.eq(d.active)]
        # The core already gates all OE while the chain shifts. Mask high pads
        # against the latched chain, so a new route cannot bypass direction apply.
        self.outputs=f.outputs;self.inputs=f.inputs
        self.oes=[Signal(16) for _ in range(8)]
        for i in range(8):
            self.comb += self.oes[i].eq(f.oes[i] & (Cat(255,d.oe[i*8:i*8+8]) if i<6 else 65535))
        self.bus=f.bus


class KasliStaticV2(Module):
    def __init__(self, **kwargs):
        self.submodules.fabric=self.fabric=StaticFabricV2(**kwargs)
        self.inputs=self.fabric.inputs;self.outputs=self.fabric.outputs;self.oes=self.fabric.oes
        self.bus=self.fabric.bus

    def attach_pads(self, positive, negative, output_masks, input_masks):
        from platform_adapters import KasliDifferentialPads
        self.submodules.pads=KasliDifferentialPads(self,positive,negative,output_masks,input_masks)


class STMStaticQSPIv2(Module):
    """Existing QSPI-Wishbone adapter; its sys>=16*SCK constraint still applies."""
    def __init__(self, **kwargs):
        from qspi_wishbone import QSPIWishbone
        self.submodules.core=self.core=STMStaticV2(**kwargs)
        self.submodules.qspi=self.qspi=QSPIWishbone()
        self.comb += self.qspi.bus.connect(self.core.bus)
        # Transport errors belong to the adapter; expose/clear using its existing
        # interface. No guessed physical QSPI or module pads are instantiated.


def attach_kasli_v2(soc, origin=0x81000000, **kwargs):
    from platform_adapters import attach_wishbone
    wrapper=KasliStaticV2(**kwargs)
    attach_wishbone(soc,wrapper,origin)
    return wrapper
