# STM System Board v1.1 native runtime

This branch adds a linked STM32H743ZI C++ application, not just a HAL object.
It targets **v1.1 only**. v1.0 and the ESP32 variant are excluded. Hardware
validation is NOT_RUN. The default firmware reports `Unreviewed` and rejects
fabric/flash operations. Do not change the review flag or program these images
until the actual PCB, FPGA image, connections and canonical station lease have
been reviewed and the hardware operation authorized.

## Source and wiring audit

Release v1.1rc1/v1.1_production source is
`6ef210dac91309d9d0770367e12a72a3db93f7f6`. The release
[STM_System_Board_Extended.PDF](https://github.com/sinara-hw/STM_Sys_Board/releases/download/v1.1rc1/STM_System_Board_Extended.PDF)
has SHA-256 `4f2c24b04be57d269ccccffdf80844ad4fe4ac39724887b8b68a05a6ad73cecd`.
PDF pages 4 and 17 were inspected visually again for this task, alongside
upstream firmware `19bc5913abe66b39f5fce9cf45c9f7126b8782c4` `hardware/setup.rs`.

| Function | STM32 pin | Configuration |
|---|---|---|
| HSE | PH0/PH1 | 8 MHz crystal |
| Data QSPI IO0..3 | PE7..PE10 | AF10, bank 2 |
| Data QSPI SCK / NCS | PF10 / PC11 | AF9, bank 2 |
| Configuration SPI1 SCK / MISO / MOSI | PG11 / PG9 / PD7 | AF5 |
| Configuration NOR CS | PG10 | GPIO, active low |
| 4066 switch enable | PE15 | GPIO, active high |
| FPGA PROGRAM_N / DONE | **PE0** / PE1 | active-low output / input |
| USART3 TX / RX | PD8 / PD9 | AF7, 1 Mbaud, 8N1 |

**Correction:** the previous flash documentation and project maintenance Rust
source said PG0 for PROGRAM_N. Page 4 and upstream setup both say **PE0**;
PG0 is REV_ID0. The source and documentation are corrected. Previously frozen
`flash_serprog` ELFs retain their old bytes and are not approved for use. A
historical cross-build PASS does not qualify those images. Upstream Rust source
snapshots, the diagnostic baseline and frozen evidence were not rewritten.

These are STM connections established from sources, not PCB continuity tests.
The ECP5 data-QSPI pad assignments still disagree between the schematic and
older gateware. No pin permutation was guessed. The logical SCF6 adapter is
not a programming-ready ECP5 image. See [AUDIT_STM](AUDIT_STM.md).

## Runtime and ownership

The CMSIS vector table/startup, C/C++ initialization, internal flash linker
script and ST HAL are linked into one ELF. Memory is internal flash and DTCM,
with a bounded 16 KiB heap and a reserved 16 KiB stack; no external RAM/SDRAM
or semihosting is assumed. Sources are locked in `evidence/stm-runtime-sdk.json`.

The HSE/PLL configuration requests 200 MHz CPU, 100 MHz AHB/QSPI kernel,
50 MHz APB and 64 MHz CLKP for SPI1. QSPI divider 32 gives nominal 3.125 MHz,
below the bridge limit `FPGA sys >= 16*SCK` at the declared 100 MHz FPGA clock.
The runtime checks actual RCC rates; the transport checks the integer clock
ratio. These are settings, not measured frequencies or I/O timing qualification.

USART3 IRQ only fills a 256-byte ring. A communication turn parses bounded
20-byte CRC32 frames and puts requests into one fixed mailbox. ESPHome has a
separate fixed application mailbox through `application_port.h`. The control
turn alternates ready producers and is the **only owner** of the QSPI bus and
SCF6 lifecycle client. Application callbacks must not access the HAL or bus.
There is one outstanding request/reply per producer. No queues allocate memory.
Application writes queued before maintenance are rejected, not replayed after
FPGA reboot. The limited application uses read-only status polling.

Transport failures latch a fault. A failed/uncertain write is not replayed.
The peripheral abort/reset raises CS and removes partial local framing; explicit
recovery clears bridge errors, checks transport identity, core magic/ABI,
capabilities, queue depth and STM direction-service support. It blocks slots,
requires no owner/TX work, then disables and flushes queues. Recovery can fail
until outstanding work finishes or its FPGA watchdog expires. It does not
automatically clear external interlocks, install routes, or enable outputs.

The runtime supervises global trip and eight slot fault fields every 100 ms.
Loss of valid host communication for 5 seconds enters Fault. Best-effort
admission blocking is not an electrical safe-state guarantee when QSPI is lost;
reviewed FPGA interlocks, per-grant watchdogs and external circuitry are still
required. The STM IWDG is started during initialization and refreshed only after
communication and control turns return. Its nominal period is 2 seconds at
typical LSI frequency. LSI tolerance, reset behavior and safety after MCU/FPGA
reset require HIL. Bounded boot/DONE polling deliberately services IWDG up to
its separate 5-second deadline. Blocking HAL calls rely on the interrupt tick;
IWDG covers a stalled tick/peripheral/hook. No debug logging uses the protocol UART.

## SCF6 and QSPI registers

The runtime uses [CONTRACTS.md](../CONTRACTS.md) at `eae3cae` plus this transport
extension. SCF5 is rejected; it is not silently translated. `0x2c` is SCF6 queue
depth, not SCF5 transport status. Directions use SCF6 `0x30` apply and `0x34`
busy/valid/ready; apply requires all slots blocked/empty and no owner.

| QSPI byte address | Meaning |
|---|---|
| `0xf00` R | sticky QSPI bridge error |
| `0xf04` W | write exactly 1 to clear bridge error |
| `0xf08` R | transport identity `0x53544d32` (STM2) |
| `0xf0c` R | declared FPGA system clock in Hz |

`STMStaticQSPIv2` now includes the extension instead of leaving bridge errors
unobservable. Undefined local operations return Wishbone ERR. The existing
QSPI RTL, lane order, opcodes, eight read dummy clocks and minimum clock ratio
are retained. Tests exercise actual QSPI RTL, SCF6 core and 48-bit direction FSM;
the separate adapter fault test uses a small Wishbone fixture. Neither is HIL.

## UART protocol and limited ESPHome

Requests are 20 bytes, little endian: `STV2`, sequence u16, operation u8,
reserved zero u8, address u32, value u32, CRC32/IEEE over the first 16 bytes.
Replies use `STR2`, echoed sequence, result u8, state u8, value u32, reserved
zero u32, CRC32. One request at a time; a 50 ms partial-frame deadline and CRC
resynchronize noise. UART overflow/framing errors discard input and fault the
reviewed runtime. The last request/result is cached per producer: retransmitting
that exact sequence and payload returns the result without repeating a write.
Do not retransmit older requests after sending a new request or across reboot.
After any uncertain outcome, inspect state and recover explicitly.

Operations: 0 identify/recover, 1 read, 2 write, 3 recover, 4 enter maintenance,
5 explicit boot (maintenance only), 6 status, 7 direction apply. Result values:
0 OK, 1 Profile, 2 IO, 3 Busy, 4 Invalid, 5 Timeout. States: 0 Unreviewed,
1 Offline, 2 Running, 3 Fault, 4 Draining, 5 Maintenance. Status value contains
state at bits7:0 and slot fault mask at bits15:8. Raw register operations require
Running and cannot reach transport-private registers. The application mailbox
accepts only read/write/status while Running.

ESPHome comes from the official 2026.9.0 wheel with SHA-256
`53385a4946719bc61d1063ee898cdc1cd9b2ba9172ca2d9c693cc7a923584e01`.
`prepare_stm_esphome.py` extracts it into disposable work storage and applies
small STM HAL/wake/interrupt-state dispatch changes. The real upstream App,
Component, PollingComponent and Scheduler are linked. The application contains
one `FabricHealth` component which asynchronously reads SCF6 status through the
application mailbox and reports component warning on transport/slot failure.

This is a fixed C++ application, **not an STM ESPHome YAML platform**. No
Ethernet/MQTT/native API, TLS/crypto RNG, OTA, preferences, arbitrary YAML
components or synchronous stock SPI sensor drivers are supported by this port.
`random_bytes()` explicitly returns failure; no security component may use this
restricted port. Extending the component set requires a reviewed bounded setup/
loop and per-device transaction ownership. It is not a two-crate hardware MVP.

## Flash transition

The existing host `FPGAFlash` backup/patch/flashrom-write/verify/full-readback
pipeline remains in use. `examples/flash-stm-v2.yaml` adds
`runtime_protocol: stv2` but remains an unreviewed placeholder. Under the same
canonical **board** lock, the host requests maintenance and waits for ACK before
opening flashrom. Runtime blocks submissions, drains, disables/flushes, aborts
QSPI, asserts **PE0** PROGRAM_N, checks DONE low, then acquires SPI1/4066.
Queued application work is cancelled. Only this owner can enter serprog mode.
No module-control path runs during maintenance.

The C++ serprog wire adapter follows the retained Rust server protocol; it does
not implement NOR algorithms. SPI1 remains nominally 1 MHz. Framing/SPI/UART
failure, session disable or 5 seconds of active-session inactivity disconnects
4066 and keeps FPGA reset asserted. Each SPI operation has a 100 ms total bound.
The optional `0x80 BOOT` extension checks WIP, disconnects the switch, releases
PROGRAM_N, waits for DONE, and rechecks STM2/SCF6 before returning to Running
with queues blocked/disabled. A rejected BOOT/ABI leaves the FPGA in owned
reset and permits an explicit new maintenance session to restore an approved
image. No failed write is retried or rolled back.
The ACK means protocol/ABI compatibility, not analogue hardware qualification.

The runtime must first identify a compatible SCF6 FPGA image. For initial
migration from an incompatible image use a separately reviewed maintenance
procedure; do not make a failed ABI check permission to bypass quiescence.
Legacy flash profiles still select the standalone serprog firmware and do not
send STV2 frames. External JTAG remains a separate authorized operation under
the same board lease; the runtime does not coordinate arbitrary external JTAG.

## Reproduction and compute routing

Read global AGENTS.md, current lab-build-worker STATUS/README and S10 handoff.
The pinned HP controller returned `No route to host` during this task, so S10
could not be inventoried or accepted. Dell pinned key, hostname and eno1 MAC
`e4:54:e8:65:f9:fa` were verified before using its canonical build slots. Busy
exit75 was respected; no other job or service was stopped. ESPHome compilation
uses station2's pinned Nix environment, as required by project instructions.
No local-test REST worker or heavy local Optiplex build was used.

Fetch SDK source, then verify every locked source hash:

```sh
python3 tools/prepare_stm_sdk.py --fetch
# Obtain the Arm GNU 13.2.Rel1 arm-none-eabi archive from the URL in
# evidence/stm-runtime-sdk.json; verify its recorded SHA-256 before extraction.
python3 tools/prepare_stm_sdk.py
make -C firmware/stm-runtime TOOLCHAIN=/absolute/toolchain/bin/arm-none-eabi- -j4
```

The Makefile deliberately has no programming target. It links ELF, checks no
undefined symbols, writes a map and emits BIN in `work/stm-runtime`. Keep the
default review flag zero. Obtain the pinned official ESPHome wheel via the
station2 Nix manifest, without copying a venv or changing the installed package:

```sh
# On station2, from an isolated snapshot of this project:
~/workspaces/esphome-hil/scripts/nix-exec.sh bash
python3 tools/prepare_stm_esphome.py /path/to/esphome-2026.9.0.whl > work/esphome-args.txt
make -C firmware/stm-runtime TOOLCHAIN=/absolute/toolchain/bin/arm-none-eabi- \
  OUT="$PWD/work/linked-esphome" \
  "$(head -1 work/esphome-args.txt)" "$(tail -1 work/esphome-args.txt)" -j2
```

On the appropriate compute worker, with the existing isolated Python dependency
cache and pinned Migen/MiSoC/LiteX references available:

```sh
python3 tools/validate_stm_runtime.py --sdk /absolute/sdk \
  --toolchain /absolute/toolchain/bin/arm-none-eabi- --source-version COMMIT_OR_SNAPSHOT
```

This invokes `tools/test_all.py` and records real failed attempts as well as
passes. Native fault-injection tests are fixtures; actual RTL simulations are
reported separately. Job reports include input hashes, command, UTC start/end,
wall time, CPU-hours, peak child RSS and exit code. Peak child RSS is not an
aggregate simultaneous memory measurement. Logs/artifacts are fetched to the
Optiplex NVMe; delivery to HP remains pending while HP is unreachable.

The compiled RTL test requires `iverilog` and `vvp`; the existing Dell OSS CAD
Suite supplies them. The GitHub workflow installs Ubuntu's Icarus package in
its disposable runner. Override the compiler path with `IVERILOG` if needed.

## HIL gate and handoff

No board/programmer/UART was opened, no FPGA/MCU was programmed or reset, and
no flash/OTP/EEPROM/RF operation occurred. Final physical state is unchanged and
unverified. No new synthesis/P&R or physical I/O timing qualification is claimed.

Before HIL: obtain board identity and v1.1 revision, owning station and canonical
leases, stable SWD/JTAG/UART identities, slot/load/cable inventory, verified ECP5
pad map and approved SCF6+STM2 image with hashes. Preserve actual existing images
and agree the recovery path. Obtain explicit scope for MCU programming, FPGA
reset/configuration and NOR changes. Start without modules/loads; observe HSE,
UART and QSPI independently, confirm CS/OE/turnaround/dummy clocks, inject
transport failures and test IWDG/host-loss behavior. Then qualify the dedicated
SPI1/4066/PE0/DONE sequence with backup and full readback before any module
control. A free lease or old PASS is not this authorization.

The complete task acceptance remains open until those HIL steps pass. The
software build and simulated recovery tests do not establish physical readiness.

## Current software result — 2026-12-09

Runtime source `701cb1e`: clean station2/Nix cross-build PASS, real ESPHome
App/Component/Scheduler linked, no undefined symbols; text94512/data1752/
bss17240 bytes (bss includes the reserved heap). Regression source `a3157ed`
has identical firmware files and passed all86 Python/native C++/RTL tests,
10 Rust tests and the8-slot cross-language wire test on Dell. New wrapper
synthesis/P&R and all HIL remain NOT_RUN. Report and artifact hashes:
[evidence/stm-runtime-20261209/report.json](../evidence/stm-runtime-20261209/report.json).

Accounting correction: the early wrapper used cumulative RUSAGE_CHILDREN;
when a shell execs the wrapper, earlier child accounting can be inherited.
Those historical station2 CPU/RSS fields are retained raw with a caveat, not
summed as independent jobs. The corrected wrapper uses wait4 per command.
Early unmeasured failed attempts remain marked NOT_CAPTURED. No identical
firmware was rebuilt solely to manufacture accounting. See attempts.json.
