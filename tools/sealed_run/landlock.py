"""An allow-list of folders for this process and every process it starts, by Linux Landlock (no root, no user namespace).

``restrict(ro, rw)`` cannot be undone and is inherited: after it, a file outside the listed folders cannot be opened or listed by this process,
its children or theirs, however the path was built. ``stat`` still works. Not covered: talking to a daemon over a socket (docker, the user's
systemd), which can start a process outside the domain.
"""
from __future__ import annotations

import ctypes
import os
import struct
from pathlib import Path
from typing import Iterable

_CREATE, _ADD, _RESTRICT = 444, 445, 446              # landlock_* syscalls (the same numbers on every architecture that has them)
_EXEC, _WRITE, _READ, _READDIR = 1, 2, 4, 8
_TRUNCATE, _IOCTL = 1 << 14, 1 << 15
_FILE_RIGHTS = _EXEC | _WRITE | _READ | _TRUNCATE | _IOCTL
_RO = _EXEC | _READ | _READDIR
MIN_ABI = 3                                           # truncate is handled from ABI 3


def _libc():
    lib = ctypes.CDLL(None, use_errno=True)
    lib.syscall.restype = ctypes.c_long
    return lib


def abi() -> int:
    """The kernel's Landlock ABI version, or 0 when there is none."""
    try:
        v = _libc().syscall(_CREATE, None, ctypes.c_size_t(0), 1)
    except (OSError, AttributeError):
        return 0
    return max(0, int(v))


def _check(rc: int, what: str) -> int:
    if rc < 0:
        e = ctypes.get_errno()
        raise OSError(e, f"landlock {what}: {os.strerror(e)}")
    return rc


def restrict(ro: Iterable[Path | str], rw: Iterable[Path | str], listing: Iterable[Path | str] = ()) -> None:
    """Restrict this process to reading ``ro`` and reading and writing ``rw`` (files or folders; a missing one is skipped).
    ``listing``: folders whose names may be listed, at any depth, but whose files may not be opened (Python lists a folder to import from it)."""
    have = abi()
    if have < MIN_ABI:
        raise OSError(f"landlock ABI {have}: at least {MIN_ABI} is needed")
    handled = (1 << (16 if have >= 5 else 15)) - 1
    lib = _libc()
    attr = struct.pack("Q", handled)
    ruleset = _check(lib.syscall(_CREATE, attr, ctypes.c_size_t(len(attr)), 0), "create")
    for paths, rights in ((ro, _RO), (rw, handled), (listing, _READDIR)):
        for p in paths:
            try:
                fd = os.open(p, os.O_PATH | os.O_CLOEXEC)
            except FileNotFoundError:
                continue
            allowed = rights & handled
            if not os.path.isdir(p):
                allowed &= _FILE_RIGHTS
            rule = struct.pack("=Qi", allowed, fd)
            _check(lib.syscall(_ADD, ruleset, 1, rule, 0), f"rule for {p}")
            os.close(fd)
    _check(lib.prctl(38, 1, 0, 0, 0), "no_new_privs")
    _check(lib.syscall(_RESTRICT, ruleset, 0), "restrict")
    os.close(ruleset)
