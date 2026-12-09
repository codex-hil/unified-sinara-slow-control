"""Prepare a restricted ESPHome 2026.9.0 native port from a hash-pinned wheel.

Run the build on station2 using its pinned Nix environment; no hardware.
Only the disposable output tree is patched. No upstream/shared install edits.
"""
import argparse
import hashlib
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('wheel', type=Path)
p.add_argument('--output', type=Path, default=ROOT/'work/stm-esphome')
a = p.parse_args()
assert hashlib.sha256(a.wheel.read_bytes()).hexdigest() == '53385a4946719bc61d1063ee898cdc1cd9b2ba9172ca2d9c693cc7a923584e01'
out = a.output
with zipfile.ZipFile(a.wheel) as z:
    for name in z.namelist():
        if name.startswith('esphome/core/') and not name.endswith('/'):
            target = out/name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(name))
core = out/'esphome/core'
hal = core/'hal.h'
text = hal.read_text()
needle = '#if defined(USE_ESP32)'
assert text.count(needle) == 1
hal.write_text(text.replace(needle, '#if defined(USE_STM32)\n#include "esphome_hal.h"\n#elif defined(USE_ESP32)'))
helpers = core/'helpers.h'
text = helpers.read_text()
needle = '#if defined(USE_ESP8266) || defined(USE_RP2) || defined(USE_ZEPHYR)'
assert text.count(needle) == 1
helpers.write_text(text.replace(needle, needle+' || defined(USE_STM32)'))
wake = core/'wake.h'
text = wake.read_text()
needle = '#if defined(USE_ESP32) || defined(USE_LIBRETINY)'
assert text.count(needle) == 1
wake.write_text(text.replace(needle, '#if defined(USE_STM32)\n#include "esphome_wake.h"\n#elif defined(USE_ESP32) || defined(USE_LIBRETINY)'))
(core/'defines.h').write_text('''#pragma once
#include "macros.h"
#define USE_STM32
#define ESPHOME_THREAD_SINGLE
#define ESPHOME_BOARD "stm-system-board-v1.1"
#define ESPHOME_VARIANT "STM32H743"
#define ESPHOME_COMPONENT_COUNT 1
#define ESPHOME_ENTITY_SENSOR_COUNT 0
#define ESPHOME_LOG_LEVEL 0
''')
(core/'version.h').write_text('#pragma once\n#include "macros.h"\n#define ESPHOME_VERSION "2026.9.0-stm-experimental"\n#define ESPHOME_VERSION_CODE VERSION_CODE(2026, 9, 0)\n')
(core/'build_info_data.h').write_text('''#pragma once
#define ESPHOME_CONFIG_HASH 0x53544d32U
#define ESPHOME_BUILD_TIME 1796774400
#define ESPHOME_COMMENT_SIZE 1
static const char ESPHOME_BUILD_TIME_STR[] = "2026-12-09 00:00:00 +0000";
static const char ESPHOME_COMMENT_STR[] = "";
''')
# Only upstream runtime/core, one health PollingComponent. No network, native
# API, OTA, preferences, GPIO/SPI devices or arbitrary YAML component claims.
files = ['application', 'component', 'scheduler', 'helpers', 'alloc_helpers',
         'log', 'util', 'time_64', 'entity_base', 'gpio', 'controller_registry']
paths = [str((core/(f+'.cpp')).resolve()) for f in files]
paths += [str((ROOT/'firmware/stm-runtime/esphome_port.cpp').resolve())]
print('EXTRA_CXX='+' '.join(paths))
print('EXTRA_FLAGS=-D_GNU_SOURCE -I'+str(out.resolve()))
