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

## Build ownership — 2026-12-09

Current global policy supersedes the older Dell-only rule: heavy builds and
regressions go to validated S10 through HP; read the current build-worker
STATUS/README and S10 handoff first. If unavailable, record the reason and use
the existing isolated Dell fallback. Never use buildctl local-test as heavy
compute. Read
/home/codex-hil/docs/toolchains/heavy-builds-remote-handoff.md first.
Use its shared build lock via dell-build; do not nest flock. This project
uses a separate immutable job directory on NVMe4, not a source sync over
another project's working tree. Reproduction and input hashes:
docs/REMOTE_BUILDS.md and evidence/dell-python-inputs-20261029.json.
ESPHome work belongs on debug station2 under its pinned Nix environment;
read that station's project AGENTS.md before ESPHome work. Do not copy
venvs, use the historical Optiplex ESPHome environment, or infer physical
validation from a remote software build. Hardware ownership stays local.

## Static fabric v2

Read CONTRACTS.md and docs/FABRIC_V2.md for SCF6. Preserve SCF5 as the
default reference and its optional runtime decoder default=False. No physical
board action is authorized by logical family synthesis or digital simulation.
