# Unified Sinara Slow Control

Project root is on the second disk. Read STATUS.md and HARDWARE_SUPPORT.md first.
Do not equate simulated GPIO/SPI or Vivado synthesis with hardware validation.
No physical board action is currently authorized. Example connection profiles
are synthetic and hardware connect must reject use=simulation.

Keep RTIO out of slow control. Current platform direction is ESPHome/C++; retain upstream Rust for baseline/HIL diagnostics. Host tools stay Python.
Do not modify source repositories outside this isolated project. references/
contains local audit clones, pinned by evidence/source-commits.json.

STM main gateware/debug firmware differ in address width. tpr_devel fixes the
wire width, but gateware pins differ from downloaded v1.0/v1.1 schematics.
Do not program a guessed pinout. Urukul CPLD8 only; status reads also write CFG;
attenuator readback is intrusive. No RF enable, DDS timing or frequency support.

Run python3 tools/test_all.py after relevant changes. The Rust library is a core
requiring RTIC/HAL integration, not a deployable STM firmware image. The Kasli
UARTbone target is CPU-free bring-up, not final bare-metal autonomous control.

## Build ownership — 2026-10-29

Heavy builds/simulations run on Dell, never locally. Read
/home/codex-hil/docs/toolchains/heavy-builds-remote-handoff.md first.
Use its shared build lock via dell-build; do not nest flock. This project
uses a separate immutable job directory on NVMe4, not a source sync over
another project's working tree. Reproduction and input hashes:
docs/REMOTE_BUILDS.md and evidence/dell-python-inputs-20261029.json.
ESPHome work belongs on debug station2 under its pinned Nix environment;
read that station's project AGENTS.md before ESPHome work. Do not copy
venvs, use the historical Optiplex ESPHome environment, or infer physical
validation from a remote software build. Hardware ownership stays local.

2026-12-09: global S10/HP-first and lab-build-worker migration rules supersede
the older Dell-only recommendation above. Read current worker STATUS/README;
local-test acceptance is not S10 acceptance. If HP/S10 is unavailable, record
the live failure before an appropriate existing fallback. STM v1.1 runtime
handoff: docs/STM_RUNTIME.md. PROGRAM_N is **PE0**, not PG0; old maintenance
ELFs with PG0 are not approved. Native ESPHome is a restricted static C++
application, not a general STM YAML/network platform. HIL is still unauthorized.
