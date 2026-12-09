# Task 4: shared ESPHome adapters and discovery

Application declarations are **standard ESPHome YAML**. `spi`, stock sensor,
GPIO switch, and `i2c_id` keep their normal interfaces. The build profile is
compiler/gateware metadata (electrical capabilities, fixed SCF5 routes and build
ID), not a second application/crate configuration. Legacy `sinara-slow`
application YAML is retained for historical diagnostics; Task 4 does not extend it.

## Implemented boundary

The existing SCF5 FIFO/hardware-CS adapter now accepts an externally owned
`sinara::fabric::Bus` before `App.setup()`. `transport: runtime` suppresses host
transport creation. `FPGAComponent::set_bus()` and `set_inventory_reader()` are
runtime integration hooks, not BSP implementations. The runtime must transfer
exclusive ownership: no second `Client`, network handler, ISR or other task may
access the same registers during ESPHome operations. Calls are synchronous,
bounded, single-context; they must not recurse through the ESPHome scheduler.
The runtime holds the canonical station/device leases for the whole session.
Host transport still requires its canonical `lock_path`.

**ABI boundary:** these hooks use the existing SCF5 `fabric_client.h`, not SCF6.
Task 1's `feature/fabric-v2` contract at `aa87a85` uses magic SCF6, ABI0x00020000
and different registers. The adapter rejects that ABI before any write. The
STM runtime's separate `sinara::v2::Bus` cannot be cast to SCF5. Native Kasli/
STM platform/codegen and SCF6 client integration remain unvalidated dependencies;
no BSP, route commit to SCF6, FPGA image or RTIO is implemented here.

SCF5 pinmux is fixed by the build profile. Bus/device declarations reserve the
necessary pins; they never synthesize an unreviewed route. GPIO uses quoted
`"7_15"` numbering. Duplicate GPIO claims, duplicate slot/selector ownership,
GPIO/SPI overlaps, special-function conflicts, unsupported directions, and
references to undeclared modules are rejected even with `allow_other_uses`.
Only an actual SPI device's matching hardware `cs_pin` is metadata; it is never
software toggled. Standard driver source and addrspi/addrspi2 remain unchanged.
Address-router compatibility is device-specific, not established by this work.

## Discovery before compilation

There is no speculative identification via SPI, no generic address scan and no
built-in guessed map from product names to drivers. The initial documented
identity format is the **IPMI FRU v1 Product Info Area**, English ASCII subset.
Common-header and area checksums, bounds, terminator, mandatory product fields
and serial are checked. Other encodings and malformed captures are rejected.
No claim is made that every Sinara module carries this FRU format or has an
accessible, safe FRU path.

Use a previously acquired FRU capture from a **documented, reviewed identity
path**; capture acquisition and live reading belong to the owning runtime/BSP.
No hardware reader or guessed EEPROM address is supplied here. Offline dumps
are evidence inputs, not an application configuration. Explicit assignment
chooses a driver type without guessing from the FRU label:

```sh
PYTHONPATH=src python3 tools/discover_esphome.py \
  --fru 7=/path/to/slot7.fru --assign 7=sc18is600 \
  --fpga-id fabric --output discovered.yaml
```

The output is an ordinary ESPHome package containing `sinara_fpga` module
expectations. Include it with `packages: { discovered: !include discovered.yaml }`
and declare the root with the same `id: fabric` in the application. This is the
normal ESPHome mapping merge, not another cassette format. The generator emits
a single-root mapping; the application must also use the mapping form (not a
list). Multi-root applications need explicit ESPHome `!extend` packaging. Output creation is
exclusive; an existing application/package is never overwritten. Unassigned
slots produce no declaration. Assigned slots without valid FRU evidence are
errors. Current explicit type labels are `sc18is600` and
`max31855_parallel_8` and `gpio`; they are not automatic physical compatibility assertions.

At every startup the runtime's live `sinara::inventory::Reader` must return the
validated FRU product for each declared slot. `inventory.h::parse_fru()` is the
shared C++ parser. Exact manufacturer/model/revision/serial comparison occurs
before initialization writes, GPIO OE changes or SPI sessions. Missing reader,
missing module, swapped serial, wrong ABI or previously enabled undeclared slots
fail the whole endpoint closed. Only verified slots can be accessed. Extra
unassigned modules are not probed or enabled. This is startup population checking,
not hot-plug monitoring or a guarantee about pre-existing electrical output states.

Migration: `modules` is now required for `sinara_fpga`; old SCF5 example YAML
must supply real expectations and a live reader. A saved dump must **never** be
installed as the live reader. The older `sinara_gpio_endpoint`, `sinara_gpio`,
Sampler/Zotino and diagnostic tools are retained and have their previous scope.

## Concrete SPI–I2C bridge

`sinara_sc18is600` implements `i2c::I2CBus` over a fabric SPI delegate. It uses
NXP SC18IS600 commands, mode3, MSB first, at most1.2MHz, 96-byte buffers,
read-after-write with repeated START, status polling and read-buffer retrieval.
It does not configure GPIO, reset, change oscillator/clock registers or scan.
The board must have a reviewed reset/clock/pull-up configuration. It is not a
SC18IS602 (the opposite bridge direction), nor support for every SPI–I2C bridge.
NACK returns the standard I2C error; timeout, unknown status or transport failure
latches failure with no replay/reset. Read output is committed only on success.
Zero-byte probing and oversized transactions are rejected. Blocking duration is
bounded by the bridge deadline plus the fabric's per-operation transport timeout.

```yaml
sinara_fpga:
  id: fabric
  controller: kasli             # stm_sys_board uses the same adapter contract
  transport: runtime
  profile: reviewed-build-profile.yaml
  # modules: supplied by discovered.yaml package
spi:
  - id: bridge_spi
    fpga_id: fabric
    slot: 7
    selector: 0
    mosi_pin: profile
    miso_pin: profile
sinara_sc18is600:
  - id: bridge
    spi_id: bridge_spi
    timeout_ms: 100
sensor:
  - platform: lm75b
    i2c_id: bridge
    address: 0x48
    name: Temperature
```

This is an integration example, not a wiring profile or bootable native firmware.
The bridge must have active-low hardware CS (direct or parallel route). It does
not consume fabric GPIO for SDA/SCL: those wires are local to the concrete bridge.

## Reproduction and evidence levels

`tools/test_task4_esphome.py` creates only synthetic profiles/identities and
localhost host programs in `work/task4-esphome`; no physical serial/MMIO/network.
Run on station2, under the existing pinned Nix environment:

```sh
cd /path/to/isolated/source
~/workspaces/esphome-hil/scripts/nix-exec.sh bash -c '
  export PATH="$HIL_ESPHOME/bin:$PATH"
  export PYTHONPATH=src
  python3 tools/test_task4_esphome.py
'
```

Portable unit checks: `PYTHONPATH=src python3 -m unittest discover -s tests -p
 test_task4_adapters.py -v`. Full project regression remains
`python3 tools/test_all.py` under the documented remote environment. Do not run
heavy regressions on Optiplex. Read `evidence/task4-results.json` for actual
results, failed attempts, source identity and remaining checks.

Software fixtures are not a physical bridge, native runtime, RTL integration,
synthesis/P&R or HIL. No new compatibility claim for all ESPHome GPIO/SPI/I2C
drivers is made. Only the listed checks have evidence; concrete device/board
combinations still need their own tests. GPIOPin boolean reads cannot represent
invalid data; root failure must be monitored by the application, and automatic
invalidation of every stock binary input component is not claimed.

Protocol references: [NXP SC18IS600 Rev8](https://www.nxp.com/docs/en/data-sheet/SC18IS600.pdf),
sections6.2.6 and6.5; [IPMI FRU specification](https://www.intel.com/content/dam/www/public/us/en/documents/specification-updates/ipmi-platform-mgt-fru-info-storage-def-v1-0-rev-1-3-spec-update.pdf),
common header and Product Info Area. No upstream driver was copied.
