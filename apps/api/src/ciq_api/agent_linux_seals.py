"""Linux UAPI seal command numbers, independent of Python's build headers.

Debian 12 x86_64 is the accepted target. The pinned portable interpreter can
omit these Python names even when the running kernel implements the operations.
Use the actual fcntl syscall and require its exact seal ACK; never simulate or
skip a seal. Unsupported kernels fail. Callers enforce Linux/root/boundary.

Linux v6.1 include/uapi/linux/fcntl.h and asm-generic/fcntl.h define base 1024,
commands base+6/+9/+10 and seal bits 1/2/4/8. No dynamic host feature discovery.
"""

from fcntl import fcntl as fcntl

F_DUPFD_CLOEXEC = 1030
F_ADD_SEALS = 1033
F_GET_SEALS = 1034
F_SEAL_SEAL = 0x0001
F_SEAL_SHRINK = 0x0002
F_SEAL_GROW = 0x0004
F_SEAL_WRITE = 0x0008
