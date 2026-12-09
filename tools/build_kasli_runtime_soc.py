"""Elaborate one-hart DDR SoC with published SCF6 and CPU MAC. NEVER program hardware.

The switch CPU streams are exposed as a logical integration boundary. This
target is not a physical switch top and must not be used as an HIL image.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import types

ROOT = Path(__file__).resolve().parents[1]
PIN = 'c7cc88b07a7e26948b954162d7df785a8523894575e8a4bbab1d2792470ad360'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', required=True, type=Path)
    p.add_argument('--profile', type=Path, default=ROOT / 'examples/fabric-kasli.yaml')
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    source = args.source.resolve()
    text = source.read_text()
    if hashlib.sha256(source.read_bytes()).hexdigest() != PIN:
        raise SystemExit('Upstream target changed: review and pin before reuse')
    # Apply narrowly checked modifications to an in-memory isolated copy.
    # Original platform, DDR/CRG, toolchain paths and files remain untouched.
    for old, new in [('VexRiscvSMP.cpu_count = 4', 'VexRiscvSMP.cpu_count = 1'),
                     ('VexRiscvSMP.icache_size = VexRiscvSMP.dcache_size = 8192',
                      'VexRiscvSMP.icache_size = VexRiscvSMP.dcache_size = 4096'),
                     ('VexRiscvSMP.icache_ways = VexRiscvSMP.dcache_ways = 2',
                      'VexRiscvSMP.icache_ways = VexRiscvSMP.dcache_ways = 1'),
                     ('VexRiscvSMP.icache_width = VexRiscvSMP.dcache_width = 64',
                      'VexRiscvSMP.icache_width = VexRiscvSMP.dcache_width = 32')]:
        if text.count(old) != 1: raise SystemExit('source patch mismatch')
        text = text.replace(old, new)
    start = text.index('        # Reuse the tested SFP0/RJ45')
    end = text.index('        self.add_constant("TFTP_SERVER_PORT"', start)
    text = text[:start] + '        install_cpu_mac(self)\n' + text[end:]
    # Disable all physical transmitters in this unreviewed integration target.
    text = text.replace('0 if index == 0 else 1', '1')
    sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'gateware'), str(ROOT / 'references/misoc')]
    def install_cpu_mac(soc):
        from kasli_switch_mac import SwitchCPUMAC
        from litex.soc.integration.soc import SoCRegion
        endpoint = SwitchCPUMAC()
        soc.ethmac = endpoint.mac
        soc.csr.add('ethmac')
        # Reuse existing MAC SRAM region; uncached, separate from DDR/fabric.
        for name, bus, origin, size, mode in [
            ('ethmac_rx', endpoint.mac.bus_rx, 0x80000000, 8192, 'r'),
            ('ethmac_tx', endpoint.mac.bus_tx, 0x80002000, 4096, 'rw')]:
            soc.bus.add_slave(name, bus, SoCRegion(origin=origin, size=size, cached=False, mode=mode))
        # Logical I/O only; external SoC/switch owner connects these streams.
        from litex.build.generic_platform import Subsignal, Pins, IOStandard
        soc.platform.add_extension([('switch_cpu', 0,
            *[Subsignal(n, Pins(w)) for n, w in [('tx_data', 8), ('tx_valid', 1), ('tx_last', 1),
               ('tx_error', 1), ('tx_ready', 1), ('rx_data', 8), ('rx_valid', 1), ('rx_last', 1), ('rx_ready', 1)]],
            IOStandard('LVCMOS25'))])
        pads = soc.platform.request('switch_cpu')
        tx, rx = endpoint.phy.sink, endpoint.phy.source
        soc.comb += [pads.tx_data.eq(tx.data), pads.tx_valid.eq(tx.valid), pads.tx_last.eq(tx.last),
                     pads.tx_error.eq(tx.error), tx.ready.eq(pads.tx_ready), rx.data.eq(pads.rx_data),
                     rx.valid.eq(pads.rx_valid), rx.last.eq(pads.rx_last), rx.error.eq(0), pads.rx_ready.eq(rx.ready)]

    module = types.ModuleType('runtime_kasli_reference')
    module.__file__ = str(source)
    module.install_cpu_mac = install_cpu_mac
    exec(compile(text, str(source), 'exec'), module.__dict__)
    from fabric_v2_wrappers import attach_kasli_v2
    from sinara_slow.fabric import load_profile, build_id
    from litex.soc.integration.builder import Builder
    from litex.soc.cores.watchdog import Watchdog
    from migen import Signal
    soc = module.LinuxSoC('vivado')
    soc.timer0.add_uptime()
    reset = Signal()
    soc.watchdog = Watchdog(crg_rst=reset)
    soc.comb += soc.crg.pll.reset.eq(reset)
    soc.csr.add('watchdog')
    profile = load_profile(args.profile)
    attach_kasli_v2(soc, depth=profile['fifo_depth'],
                    output_capable=[s['output_capable'] for s in profile['slots']],
                    input_capable=[s['input_capable'] for s in profile['slots']])
    for name, value in [('BASE', 0x81000000), ('ABI', 0x00020000), ('ID_LO', build_id(profile) & 0xffffffff),
                        ('ID_HI', build_id(profile) >> 32)]:
        soc.add_constant('SINARA_FABRIC_' + name, value)
    builder = Builder(soc, output_dir=str(args.output), compile_software=False,
                      csr_json=str(args.output / 'csr.json'))
    builder.build(build_name='kasli_runtime_boundary', run=False)
    (args.output / 'runtime-soc.json').write_text(json.dumps(dict(
        source_sha256=PIN, cpu_count=1, cache_width=32, cache_bytes_each=4096, fabric_abi=0x00020000,
        fabric_profile=f'{build_id(profile):016x}', linux=False,
        switch_integrated=False, switch_boundary='CPU packet streams only',
        physical_pads_reviewed=False, programming_ready=False, hil='NOT_RUN'), indent=2) + '\n')


if __name__ == '__main__': main()
