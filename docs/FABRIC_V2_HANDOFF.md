# Fabric v2 handoff — 2026-12-09

Scope: static SCF6 logical fabric for STM/ECP5 and Kasli/XC7, additive to SCF5.
Contract: [CONTRACTS](../CONTRACTS.md). Architecture, register programming and
reproduction: [FABRIC_V2](FABRIC_V2.md). Detailed final results and accounting:
[evidence/fabric-v2/validation.json](../evidence/fabric-v2/validation.json).

Implementation source: `f054f88`, branch `feature/fabric-v2`, based on `ae97965`.
Contract was committed first as `aa87a85`. Worktree:
`/srv/codex-hil-nvme/unified-sinara-fabric-v2`. Source hashes, rather than a
historical PASS or just the initial contract commit, identify each build input.
Documentation/evidence commits after validation do not change the tested RTL.
The original checkout and other threads' modifications were not incorporated
or overwritten.

## Final acceptance evidence

The final job is `sinara-scf6-20261209T210044Z` on verified pinned Dell.20,
`/srv/nvme-fast-4/remote-builds/sinara-scf6-20261209T210044Z`. Its source manifest,
raw logs, generated RTL and measurements are published under `evidence/fabric-v2`.
The machine-readable validation record is authoritative for stage results.

The same generated core.v switches the Sampler ADC and PGIA logical functions
through Wishbone, with no resynthesis between operations. The dedicated bench
performs ADC128 -> PGIA16+LATCH -> ADC128, using no CS, optional MOSI/MISO,
explicit SDR/CNV/LATCH outputs and the existing module function numbering. The serial bench checks MOSI 0xA5 and distinct
MISO 0x69/0x96 in all four SPI modes, tags and final-byte flags, held STB acceptance,
queue/CS-session configuration rejection, and timeout/flush. Module function lines are logical; FPGA/controller package pins remain unassigned.

Migen tests cover eight queues, direct/parallel/encoded selects, GPIO-only slots,
pin/electrical conflicts, safe-output direction restrictions, interlock AND and
polarity, common fanout independent of queues, trigger rejection/active-pulse
configuration protection, and the actual 48-bit MSB-first 595 shift/latch pattern.
The exact same core RTL and both logical wrappers undergo family synthesis.
SCF5 regression remains part of the full suite.

## Compute and accounting

Pinned HP failed twice with `No route to host`. Required HP/S10 state/toolchain
qualification and cutover marker could not be inspected; no S10 acceptance is
inferred. All heavy computation used the existing Dell CAD fallback, isolated
immutable source directories, existing validated dependencies and canonical
`dell-build-slot`, never local-test. Other jobs and services were preserved.
Slot admission waits are separate from measured computation, and are not
personal work sessions. Results were collected to Optiplex NVMe; delivery to
HP is pending connectivity. No HP copy, personal ledger entry or invented CPU
usage is claimed. Metrics describe real attempts, including failures.

`attempts.json` records failed setup, simulator diagnostics, missing supplemental
source fixture, slot refusals, one cancelled obsolete queue, and the admission
script name collision and an expired legacy wall-clock test deadline under shared
load. The legacy deadline was raised to120s without weakening logical checks. Initial direct Icarus runs stalled on Migen behavioral
combinational scheduling; their terminated zero exits are explicitly disqualified.
Final simulation uses Yosys proc/opt normalization and requires an explicit PASS
marker. Eight critical dependency blobs match the local pinned reference sources.

To reproduce, prepare pinned references with `tools/fetch_references.py`, include
its supplemental `evidence/tpr-stm_sys_board_hdl.py` fixture in the explicit source
snapshot, and run the commands in FABRIC_V2.md in a fresh worker directory.
The final source-input manifest and original worker run command are in the
published evidence archive. Preserve existing reference environments and queues.

## Unqualified boundaries and next work

No board P&R, clock constraint closure, Fmax, bitstream, programming, reset,
physical measurements or HIL were performed. There is no reviewed physical pin
map or new complete native controller BSP/runtime. Family synthesis is logic
mapping, not a board image or an electrical safety qualification.

Kasli I/O primitives and STM pad resources require a reviewed board map and
capability masks. Upper lines of STM slots1..6 use the latched chain; slot7/8 and fixed
or emulated I/O retain physical restrictions. Logical OE=0 does not establish
physical high impedance through a fixed or translated driver. Safe inactive
levels, reset before the first 595 latch, cable topology and actual chain wiring
remain to be checked under identified hardware ownership and authorization.
The software recovery sequence and its GPIO restoration boundary are explicit
in CONTRACTS.md. Interrupted transactions are never replayed automatically.

Common ready aggregates configured external inputs and pad readiness; common
trigger fans out concurrently even with no SPI owner. WAIT_TRIGGER is a wait at
the current owner for a future pulse, not a simultaneous queue barrier. A producer
can retain the SPI grant until it drains or the finite watchdog fires. Serial
address prefixes and module policy stay in software. RTIO remains outside scope.

Actual final hardware state for this task: **untouched**. No controller, module,
instrument, FPGA image, flash, UART/JTAG session, RF path or power state was accessed
or changed. Other threads may own live devices; their historical or current work
is not evidence for this fabric.
