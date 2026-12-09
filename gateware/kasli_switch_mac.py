"""CPU MAC boundary for the pinned switch. No switching/forwarding logic here."""
from migen import ClockDomainsRenamer, Signal
from litex.gen import LiteXModule
from litex.soc.interconnect import stream
from liteeth.common import eth_phy_description
from liteeth.mac import LiteEthMAC


class SwitchCPUPhy(LiteXModule):
    """System-clock byte streams, without preamble/FCS; switch owns both.

    sink -> switch cpu_rx_*, source <- switch cpu_tx_*.
    Both endpoints honor READY including within a frame. Connect error to
    cpu_rx_error; switch's egress stream has no error field (tie it low).
    """
    dw = 8
    with_preamble_crc = False
    with_padding = False
    with_store_and_forward = False

    def __init__(self):
        self.sink = stream.Endpoint(eth_phy_description(8))
        self.source = stream.Endpoint(eth_phy_description(8))


class SwitchCPUMAC(LiteXModule):
    def __init__(self):
        self.phy = SwitchCPUPhy()
        # Reuse actual LiteEth SRAM MAC, packing and descriptor ownership.
        # All three domains are the same; no gratuitous CDC at this boundary.
        self.mac = ClockDomainsRenamer({"eth_tx": "sys", "eth_rx": "sys"})(
            LiteEthMAC(self.phy, dw=32, interface="wishbone", endianness="little",
                       nrxslots=4, ntxslots=2, with_preamble_crc=False))
        # Pinned LiteEth uses an explicit byte-valid mask even for an 8-bit PHY.
        # Every accepted switch byte is valid. Without this, RX lengths are zero.
        self.mac.comb += self.phy.source.be.eq(1)

    def switch_ports(self):
        """Migen Instance kwargs for switch_system. No guessed MMIO address."""
        tx, rx = self.phy.sink, self.phy.source
        self.comb += rx.error.eq(0)
        return dict(i_cpu_rx_data=tx.data, i_cpu_rx_valid=tx.valid,
                    i_cpu_rx_last=tx.last, i_cpu_rx_error=tx.error,
                    o_cpu_rx_ready=tx.ready, o_cpu_tx_data=rx.data,
                    o_cpu_tx_valid=rx.valid, o_cpu_tx_last=rx.last,
                    i_cpu_tx_ready=rx.ready)
