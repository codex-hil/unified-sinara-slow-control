# Static fabric v2 contract (SCF6, ABI 0x00020000)

This additive core does not change the SCF5 register map or its default engine.
It contains eight TX/RX queues and **one** MiSoC SPI byte machine. No RTIO,
YAML parsing, module identity, CPU, QSPI or physical pin assignments belong here.
All addresses below are bytes; Wishbone ADR is address/4, 32-bit classic,
SEL=15 for writes. One request per held STB; ACK and ERR are mutually exclusive.
Undefined addresses, partial writes and inadmissible operations return ERR,
without changing configuration or accepting a queue word. Reads do not retry.

## Global registers

| Address | Access | Meaning |
|---|---|---|
| 0x00 | R | magic 0x53434636 (SCF6) |
| 0x04 | R | ABI 0x00020000 |
| 0x08 | R | capabilities: bit0 runtime routes,1 shared SPI,2 sessions,3 auxiliary,4 safety,5 wrapper direction service,6 GPIO-only,7 optional data pins/no-CS; 8 slots at bits15:8,16 lines at23:16 |
| 0x0c | R | bit0 permit,1 ready,2 trip,3 external trigger rejected; owner-valid8,owner11:9 |
| 0x10,0x14 | RW | interlock enable mask / active-low mask |
| 0x18,0x1c | RW | trigger mask / pulse width (1..65535 sys cycles) |
| 0x20 | W | exactly one bit:0 clear safety/rejection latches,1 software trigger (ERR if not ready) |
| 0x24,0x28 | RW | external ready mask / active-low mask |
| 0x2c | R | queue depth |
| 0x30 | W | STM direction service only: write1 applies requested direction mask; requires global quiescence and wrapper ready |
| 0x34 | R | STM only: bit0 direction busy,1 valid,2 ready |
| 0x38,0x3c | R | STM only: latched direction mask47:0, low word first |
| 0x40 | R | accepted common trigger count |

Global configuration writes require all slots blocked, TX empty and no owner.
Interlocks and ready use two-flop synchronization. Permit is AND of enabled,
polarity-normalized interlocks, qualified after reset, and a sticky trip latch.
Mask zero is vacuously good. Trip aborts in-flight work, releases CS and selects
safe outputs. It is not a certified asynchronous electrical safety circuit.

## Slot registers

Slots 1..8 at 0x100+(slot-1)*0x100. Reset: admission blocked, SPI disabled,
all routes GPIO, all OE=0, output=0, fault=0, divider=4, timeout=100000000.

| Offset | Access | Meaning |
|---|---|---|
| 0x00 | RW | bit0 block new submissions; bit1 execute enable. Blocking does not stop drain. Reserved bits rejected. |
| 0x04 | R | bit0 TX credit,1 RX available,2 owns master,3 CS session; fault at7:4; bit8 waiting for trigger |
| 0x08,0x0c | W/R | TX push / RX pop (empty pop returns ERR) |
| 0x10 | R | external TX level15:0 / RX level31:16; status owner also covers staged engine words |
| 0x14 | RW | shadow SPI divider7:0 (>=2),CPOL8,CPHA9, mode11:10 (0 direct,1 parallel,2 encoded,3 GPIO-only), selector count14:12 (1..4;0 for GPIO-only or direct without CS) |
| 0x18,0x1c | RW | GPIO output / shadow GPIO OE |
| 0x20,0x24 | RW | shadow safe output / safe OE |
| 0x28,0x2c | RW | shadow pin roles lines0..7 /8..15, one nibble per line |
| 0x30 | W | write1 commits all shadow fields atomically after validation |
| 0x34 | W | write1 discards TX/RX, aborts own operation and clears slot fault; uncertain partial operation, never replay |
| 0x38 | R | logical input |
| 0x3c,0x40 | R | output-capable / input-capable masks (build-time electrical limits) |
| 0x44 | RW | shadow watchdog sys cycles (>=16) |
| 0x48,0x4c | R | active route lower / upper |
| 0x50,0x54 | R | effective logical output / OE |

Every shadow/config write and commit requires block=1, external TX empty and
no master ownership (including staged command/payload, session, RX drain),
and no common trigger pulse in progress.
No partial update on rejection. GPIO output alone is live writable. Execution
must be disabled before flush; CTRL cannot disable an owner (use interlock or
reset for emergency abort). RX may be retained across a route change; tags
identify results. CTRL enabling requires a successfully committed route.

Pin roles:0 GPIO,1 SCK,2 MOSI,3 MISO,4..7 selector0..3,8 separate active-low
CS,9 pulse,10 common trigger,11 common ready,12 interlock input,13 ready input.
Roles14/15 invalid. SPI roles1..8 forbidden on lines8..15. Each nonzero role
occurs at most once. SCK is mandatory for SPI and forbidden in GPIO-only mode. MOSI and MISO
are individually optional, at least one must exist for SPI, neither for GPIO-only.
WRITE/XFER without MOSI and READ/XFER without MISO fault before any frame.
Direct mode with selector count0 has no physical CS and accepts selector0 only.
Exactly N contiguous selector
roles required. Role8 mandatory only in parallel mode, forbidden otherwise.
GPIO OE may claim only GPIO roles. All output roles and OE must respect output
capabilities; input roles and GPIO inputs must respect input capabilities.
Safe OE cannot claim MISO/interlock/ready-input or input-only pads, or a GPIO
configured as input. A safe state must not require reversing a translator
direction on fault. Requested 595 directions reflect normal output roles only.
Safe levels are explicit logical states; physical fixed-direction drivers and
translators require reviewed wrappers and safe external circuitry.

## Transactions and arbitration

Headers/payload/RX reuse SCF5 (`docs/SCF5.md`): op31:28,selector27:24,
tag23:16,length15:0. WRITE1/READ2/XFER3,DELAY4,WAIT_TRIGGER5,PULSE6,
CS_ASSERT7/CS_RELEASE8. Bytes packed little endian, bits shifted MSB first.
No route commands exist. Serial address prefix is ordinary software payload.
Direct selects one active-low CS; parallel drives address plus separate CS;
encoded drives nonzero address with zero idle. Divider period is divider+2.

Round robin grants an enabled nonfaulted slot, retains ownership until all
staged and external TX and master RX are drained and CS is released. Open CS,
incomplete payload, RX backpressure and WAIT_TRIGGER consume the finite
per-grant watchdog. The reused engine also has a fixed 100000000-cycle
CS-session limit; the earlier of it and the remaining grant budget wins.
Fault3 aborts on timeout, fault1 malformed, fault2 permit
loss; accepted unfinished words are not replayed. A continuous producer can
hold a grant until watchdog; this is bounded service, not per-command fairness.
Common ready is the AND of configured synchronized hardware-ready inputs,
permit, wrapper pad-ready and idle trigger timer, with a nonzero trigger mask. It does not depend
on queue wait states: software or an external edge can fan out a common pulse
to all eight configured slots concurrently, including when no SPI grant exists.
WAIT_TRIGGER waits for a future common pulse when it reaches the master; it
is not an eight-queue barrier and does not remember earlier pulses. Software
can inspect slot status bit8 before issuing a trigger meant to release WAIT.
Hardware PULSE requires role9; absent pulse route faults instead of succeeding.

Recovery: block admission; let valid work finish or wait for watchdog; disable
execution; set GPIO OUT to reviewed recovery values while the fault is still
latched; flush affected slots (clearing a slot fault restores its normal GPIO
outputs immediately if permit is good); repair inputs; clear trip while inputs good;
commit reviewed routes/safe levels; apply wrapper directions with all slots
blocked/empty and no owner; wait wrapper ready; enable then unblock. Reconfigure
Sampler logically ADC -> block/drain/disable -> commit PGIA -> enable/unblock,
write gains -> block/drain/disable -> commit ADC -> enable/unblock. No synthesis.

## Wrapper boundary

Core ports are eight 16-bit input/output/OE groups plus trigger and pad-ready.
Kasli wrapper supplies device I/O primitives with reviewed standards/pins.
STM wrapper owns translators and the existing 48-bit MSB-first latched 595
controller for slot1..6 upper lines. Reset shifts all-input and keeps FPGA OE
zero until latch/settle complete. Direction apply requires global quiescence;
admission/dispatch remain blocked while shifting, all FPGA OE=0. Physical chain
power-up state before its first latch is not guaranteed by RTL. Slot7/8 fixed
or emulated I/O must be separately reviewed. No guessed physical mapping and no
programming-ready bitstream are produced by logical family validation.

QSPI-Wishbone and CPU/MMIO are independent adapters and must preserve single
acceptance and report bus ERR; ABI negotiation must precede use. SCF5 clients
must reject SCF6. Neither synthesis nor simulated peripherals establish HIL.
