// SPDX-License-Identifier: MIT
#include "board.h"
#include <cerrno>
#include <sys/stat.h>
// No semihosting, file system, or log output on the binary protocol UART.
extern "C" {
extern char _end,_heap_end;
void _init(){}
void _fini(){}
void *_sbrk(ptrdiff_t incr) {
  static char *end=&_end;
  if(incr<0||size_t(incr)>size_t(&_heap_end-end)){errno=ENOMEM;return reinterpret_cast<void*>(-1);}
  char *old=end;end+=incr;return old;
}
int _write(int,const void*,size_t){errno=ENOSYS;return -1;}
int _read(int,void*,size_t){errno=ENOSYS;return -1;}
int _close(int){errno=EBADF;return -1;}
int _fstat(int,struct stat*){errno=EBADF;return -1;}
int _isatty(int){return 0;}
int _lseek(int,int,int){errno=ESPIPE;return -1;}
int _getpid(){return 1;}
int _kill(int,int){errno=ENOSYS;return -1;}
[[noreturn]] void _exit(int){sinara::stm::fatal();}
}
