# SCF6 / static fabric v2

Contract: [CONTRACTS.md](../CONTRACTS.md). This is an additive ABI and separate
implementation; existing SCF5 clients/targets remain the reference. The optional
runtime selector decoder in QueuedSPI defaults off for SCF5. There is one
SPIMachine in SCF6, eight per-slot TX and RX FIFOs, and shared staging FIFOs.
Routing comes from committed registers, never FIFO opcodes or module names.

```mermaid
flowchart LR
    WB[Wishbone registers] --> CFG[Shadow validation / atomic commit]
    WB --> FIFO[8 slot TX/RX queues]
    FIFO --> ARB[Round robin / finite watchdog]
    ARB --> SPI[One MiSoC SPI master]
    SPI --> MUX[Runtime pinmux per slot]
    CFG --> MUX
    AUX[Common trigger / ready / interlock] --> MUX
    MUX --> IO[Logical input / output / OE]
    IO --> STM[STM translators and latched 595]
    IO --> KASLI[Kasli I/O primitives]
```

GPIO-only slots can use all sixteen logical lines within their electrical
capability masks; they reserve no SPI pins and reject SPI commands. Lines8..15
cannot take SPI roles in any mode.

## Reproduction

Use the pinned dependencies recorded in evidence/source-commits.json and the
existing remote runtime described in REMOTE_BUILDS.md. Do not copy virtualenvs.
`python3 tools/fetch_references.py` prepares pinned sources and the supplemental
`tpr-stm_sys_board_hdl.py` audit fixture. Transfer that fixture explicitly with
its SHA-256 for the complete legacy source audit; omitting it caused one recorded
remote regression wrapper failure even though all 80 tests and Rust/wire passed.
Within an isolated source snapshot on an approved compute worker:

```sh
python3 tools/build_fabric_v2.py
python3 tools/measure_job.py python3 tools/validate_fabric_v2.py
python3 tools/test_all.py
```

The family validation script expects the existing OSS CAD Suite at
`/srv/codex-hil-data/toolchains/gatemate/oss-cad-suite/bin` in the Dell CAD
container. It generates core.v once, checks it for logic loops, normalizes
processes with Yosys, and runs an Icarus Wishbone/serial-pin bench on the resulting
Verilog. The **same core.v** is synthesized by synth_ecp5 and synth_xilinx
-family xc7; each logical family wrapper is also synthesized and checked.
The emitted Migen behavioral Verilog has nonblocking combinational assignments;
direct Icarus simulation stalled in delta scheduling in initial attempts. The
proc/opt normalization removes that simulator scheduling dependency without
substituting any model for the fabric or SPI engine. Tests require an explicit
PASS marker as well as a zero process exit (SIGTERM can make vvp exit zero).

Migen regression separately exercises real generated logic, including 595
boot/shift/latch/settle, all eight queues, CS sessions, timeout recovery,
addressing modes, conflicts, interlock AND/polarity, trigger and auxiliary pulse.
A comparison to zero avoids the pinned Migen simulator's unmasked inversion
in a Mux condition; this produces the same one-bit logic in synthesized RTL.
The overall regression timeout allows the additional multi-slot RTL simulation;
Python invocations preserve the selected interpreter and isolated dependency
path. No shared toolchain or reference source is modified.

## Software sequence

All register addresses are byte offsets, with an exclusive software owner of
the register adapter. Check magic, ABI and capabilities before any operation.
For logical slot1 (not a reviewed controller pinout), the Sampler functions
already defined by sampler_core.h are ADC_CLK0, ADC_MISO1, SDR2, CNV3,
PGIA_CLK4, PGIA_MOSI5, PGIA_MISO6, LATCH7.

| Field | ADC route | PGIA write route |
|---|---|---|
| SPI_CFG | 4: mode0, divider4, no CS | 4 |
| lower roles | 0x00009031: CLK0/MISO1/PULSE3 | 0x90210000: CLK4/MOSI5/PULSE7 |
| GPIO OE | 0x00b4 | 0x000d |
| GPIO OUT / safe OUT | 4: SDR high, other GPIO low | 4 |
| safe OE | 0x00bd | 0x00bd |

ADC has no MOSI; PGIA writes do not need MISO. Line6 remains GPIO input in
the write-only route; assigning role3 there (0x93210000) enables PGIA readback.
No dummy MOSI/CS pin is required or driven. Direct selector count0 accepts
selector0 and produces no physical CS. Missing required data pins cause a
malformed-command fault before any frame.

1. Write CTRL=3 to block admission while existing work drains. Poll owner clear
   and TX level zero. Handle a fault as an uncertain partial operation.
2. Write shadow SPI_CFG, lower/upper roles, GPIO OE, safe OUT/OE and watchdog;
   COMMIT=1 atomically changes the route. Keeping execution enabled while blocked
   preserves the same idle output directions across these two Sampler routes.
   Disabling execution explicitly releases SPI OE, which needs separate electrical
   review before using with a no-CS device.
3. For STM after an upper-line direction change, block/drain **all** slots, write
   global0x30=1, wait for0x34 busy=0 and valid=1, verify0x38/0x3c mask. FPGA OE
   is suppressed throughout shifting/settling; the latch has no physical readback.
4. Write CTRL=2, submit commands and payload. ADC acquisition is PULSE100 cycles
   on CNV, DELAY100 cycles, READ16 bytes. PGIA gain control is WRITE2 bytes followed
   by PULSE100 cycles on LATCH. Block/drain/commit back to ADC. No resynthesis.

The dedicated generated-Verilog Sampler bench executes ADC128 -> PGIA16+LATCH
-> ADC128 on the same core instance. It checks all16 ADC bytes/tags, all16 gain
bits and the latch, pulse/conversion delay cycles, missing-MOSI command rejection
without clocks, busy configuration rejection, and the logical output direction
mask0x00bd. The generic serial bench separately tests both routes across SPI
modes0..3, decodes MOSI0xA5, checks changing MISO0x69/0x96, held STB acceptance,
queue/CS-session configuration rejection and timeout/flush.
These are digital protocol tests with synthetic peripheral bits, not ADC/PGIA
HIL or gain/voltage measurements. Serial addressing remains software data.

## Integration and limits

`StaticFabricV2` is pad-independent Wishbone. `STMStaticV2` exposes the latched
595 controls and masks high-line OE against the actual active chain.
`STMStaticQSPIv2` supplies the existing QSPI-Wishbone adapter (sys>=16*SCK),
whose transport errors remain adapter state. `KasliStaticV2.attach_pads` uses
the existing differential I/O primitives with caller-supplied, reviewed physical
resources and capability masks. `attach_kasli_v2` attaches to uncached Wishbone;
there is no CPU, operating system or RTIO inside the core.

One master serializes slot work. Ownership lasts until the slot drains or the
watchdog fires; a continuous producer can hold the grant until timeout.
Common ready aggregates configured external inputs independently of queue wait
states. Common trigger can fan out to all eight configured outputs in the same
logic cycle even without a SPI grant. WAIT_TRIGGER is a wait for a future pulse
at the current owner, not a simultaneous eight-queue barrier; queued waits do
not remember earlier pulses. Slot status bit8 exposes the current WAIT state.

Static topology has physical limits: output-only LVDS cannot become an input,
slot7/8 translator constraints remain, and reset cannot guarantee the external
595 storage before its initial latch. Safe logic levels are not electrical
qualification. GPIO inputs cannot be changed into safe outputs by a fault:
that would require changing a latched translator direction. For STM fixed or
translated outputs, logical OE=0 does not establish physical high impedance;
review inactive drive levels and translator behavior before any HIL use.
Before clearing a slot fault, set intended normal GPIO recovery values: flush
restores normal GPIO immediately when permit is good. No physical pinout, full board bitstream, constraints, Fmax,
P&R, HIL, native BSP or module-level Sampler driver completion is claimed here.
