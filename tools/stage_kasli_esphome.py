"""Stage pinned genuine ESPHome core with a small explicit bare-metal port.

No changes to upstream checkout; refuses changed files. Output is build input,
not a new ESPHome fork or a general YAML platform implementation.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]


def stage(source, output):
    port = ROOT / 'firmware/kasli-runtime/esphome'
    lock = json.loads((port.parent / 'sources.lock.json').read_text())['esphome']
    for relative, expected in lock['files'].items():
        path = source / relative
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f'ESPHome source hash mismatch: {relative}')
    output.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source / 'esphome/core', output / 'esphome/core', dirs_exist_ok=True)
    core = output / 'esphome/core'
    for name, anchor, header in [('hal.h', '#if defined(USE_ESP32)', 'kasli_hal.h'),
                                 ('wake.h', '#if defined(USE_ESP32) || defined(USE_LIBRETINY)', 'kasli_wake.h')]:
        text = (core / name).read_text()
        if text.count(anchor) != 1: raise ValueError('port anchor changed: ' + name)
        (core / name).write_text(text.replace(anchor, '#if defined(USE_KASLI)\n#include "' + header + '"\n#elif ' + anchor[4:], 1))
    (core / 'defines.h').write_text('''#pragma once
#include "esphome/core/macros.h"
#define USE_KASLI
#define USE_NATIVE_64BIT_TIME
#define ESPHOME_THREAD_SINGLE
#define ESPHOME_BOARD "kasli-bare-metal"
#define ESPHOME_VARIANT "KASLI"
#define ESPHOME_COMPONENT_COUNT 1
''')
    return output


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', required=True, type=Path)
    p.add_argument('--output', required=True, type=Path)
    a = p.parse_args()
    stage(a.source, a.output)
