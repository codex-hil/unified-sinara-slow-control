// SPDX-License-Identifier: MIT
#pragma once
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#ifdef __cplusplus
extern "C" {
#endif
uint32_t sys_now(void);
#ifdef __cplusplus
}
#endif
#ifndef BYTE_ORDER
#define BYTE_ORDER LITTLE_ENDIAN
#endif
#define LWIP_PLATFORM_DIAG(x) do { printf x; } while (0)
#define LWIP_PLATFORM_ASSERT(x) do { puts(x); abort(); } while (0)
#define LWIP_RAND() ((uint32_t)sys_now() * 1664525u + 1013904223u)
