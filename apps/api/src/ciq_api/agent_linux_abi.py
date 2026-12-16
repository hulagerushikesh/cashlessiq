"""Fixed Linux x86_64 kernel interfaces missing from the portable Python build.

One implementation, not a fallback: real memfd/pidfd syscalls through the accepted
host's fixed libc. No numeric-PID signaling, pathname credentials, tempfile,
software seals or alternate launch. Kernel errors deny without retry. Original
callers still establish boundary, process identity and descriptor ownership.

Linux v6.1 arch/x86/entry/syscalls/syscall_64.tbl: 319, 424, 434.
include/uapi/linux/{memfd.h,wait.h}: flags 1/2 and P_PIDFD 3.
The independently accepted OS/root custody must exclude libc/loader replacement.
"""

import ctypes
import os as _os
import platform
import signal as _signal
import sys

ERROR = "single_call_linux_abi_unavailable"


def require(value):
    if not value:
        raise ValueError(ERROR)


def _call(number, *args):
    require(
        sys.platform == "linux"
        and platform.machine() == "x86_64"
        and ctypes.sizeof(ctypes.c_void_p) == 8
        and number in {319, 424, 434}
    )
    library = ctypes.CDLL("/lib/x86_64-linux-gnu/libc.so.6", use_errno=True)
    function = library.syscall
    function.restype = ctypes.c_long
    answer = function(ctypes.c_long(number), *args)
    if answer == -1:
        raise OSError(ctypes.get_errno(), ERROR)
    return answer


def memfd_create(name, flags=0):
    require(
        type(name) is str
        and "\0" not in name
        and 0 < len(name.encode()) <= 249
        and type(flags) is int
        and 0 <= flags <= 3
    )
    return _call(319, ctypes.c_char_p(name.encode()), ctypes.c_uint(flags))


def pidfd_open(pid, flags=0):
    require(type(pid) is int and 0 < pid < 2**31 and type(flags) is int and flags == 0)
    return _call(434, ctypes.c_int(pid), ctypes.c_uint(0))


def pidfd_send_signal(pidfd, sig, siginfo=None, flags=0):
    require(
        type(pidfd) is int
        and pidfd >= 0
        and isinstance(sig, int)
        and not isinstance(sig, bool)
        and sig in (0, _signal.SIGKILL)
        and siginfo is None
        and type(flags) is int
        and flags == 0
    )
    require(
        _call(424, ctypes.c_int(pidfd), ctypes.c_int(sig), ctypes.c_void_p(), ctypes.c_uint(0)) == 0
    )


class _OS:
    MFD_CLOEXEC = 1
    MFD_ALLOW_SEALING = 2
    P_PIDFD = 3
    memfd_create = staticmethod(memfd_create)
    pidfd_open = staticmethod(pidfd_open)

    def __getattr__(self, name):
        return getattr(_os, name)


class _Signal:
    pidfd_send_signal = staticmethod(pidfd_send_signal)

    def __getattr__(self, name):
        return getattr(_signal, name)


os, signal = _OS(), _Signal()
