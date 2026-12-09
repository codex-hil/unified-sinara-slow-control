// SPDX-License-Identifier: MIT
#include "runtime.h"
#include <cstdio>
int main() {
  platform_init();
  static sinara::kasli::Runtime runtime;
  printf("Kasli single-hart bare-metal runtime\n");
  if (!runtime.start()) platform_panic("fabric identity/profile mismatch");
  for (;;) runtime.step();
}
