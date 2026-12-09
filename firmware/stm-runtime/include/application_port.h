// SPDX-License-Identifier: MIT
#pragma once
#include <stdint.h>
// Nonblocking API for the restricted ESPHome application. Single application
// producer, one outstanding request; false means mailbox busy, never retry an
// operation whose reply reports IO/TIMEOUT. Only Read/Write/Status are accepted.
extern "C" bool sinara_fabric_submit(uint16_t sequence,uint8_t op,uint32_t address,uint32_t value);
extern "C" bool sinara_fabric_reply(uint16_t *sequence,uint8_t *result,uint32_t *value);
