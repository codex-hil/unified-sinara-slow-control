# Remote software regression on Dell

Read the shared heavy-build handoff before use. The initial source snapshot
is commit c9607021603a256a1e842d40ef83723b51a65d81, with pinned local
Migen/MiSoC/LiteX sources and the three upstream audit source files used by
tests. Source and inputs are archived separately and SHA-256 recorded in
`evidence/dell-python-inputs-20261029.json`. Uncommitted Sampler work was
not included. No hardware operation is part of this job.

Dell identity was verified as codex-hil-Precision-5820-Tower-X-Series.
Unique job: `/srv/nvme-fast-4/remote-builds/sinara-c960702-20261029`.
The job reuses the existing CAD container and Python3.13.5 at
`/work/build/python/bin/python`. PyYAML/jsonschema and their dependencies
were supplied as wheels, installed offline into job-local `work/python-deps`.
No shared Python environment was modified or copied. The initial dependency
probe failed because PyYAML was absent; this was resolved with the isolated
cache. Downloaded wheels remain ignored work inputs, not public source.

Transfers used rsync with `--rsync-path='flock
/srv/nvme-fast-1/vivado-work/.vivado-build.lock rsync'`. Execution used the
existing launcher (one lock, no nested flock):

```sh
dell-build run openfpga bash -c 'set -eu
cd /srv/nvme-fast-4/remote-builds/sinara-c960702-20261029
export PYTHONPATH="$PWD/src:$PWD/work/python-deps"
/work/build/python/bin/python -m unittest discover -s tests -v > python-tests.log 2>&1
'
```

The openfpga profile supplies the container/tool runtime; this job neither
synchronizes nor edits its Kasli Linux source tree. New source revisions
require a new job directory and explicit snapshot/input identity checks.
Fetch results explicitly over SSH/rsync after job completion. Do not overwrite
local historical test reports with results from a different host.

This is the Python/native C++/Migen regression only. It does not establish
Rust rebuilds, FPGA P&R, native ESPHome firmware, hardware connectivity or HIL.
ESPHome builds/tests belong to the pinned Nix environment on debug station2;
that station was identified read-only and its AGENTS.md reviewed, but no
ESPHome build or device operation was performed in this job.
