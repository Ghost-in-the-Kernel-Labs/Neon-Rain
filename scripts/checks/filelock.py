"""An exclusive lock on a lock file, the same on POSIX and on Windows (Ghost's order 2026-11-18: the viewer,
`scripts/frontend.py`, runs on his Windows machine; `docs/LOCAL.md`).

POSIX: `fcntl.flock` on the whole file, as R-056's limiter and the front end's live lock always took it. Windows, which
has no `fcntl`: `msvcrt.locking` on the file's first byte (the handle is moved to byte 0 first, since msvcrt locks from
the handle's position; a byte past the end of an empty file may be locked). Either way the lock holds between two
handles of one process as between two processes, and goes when its handle closes or its process ends.

`held(path)` waits for the lock (R-056's limiter: every process takes its turn); `held(path, block=False)` raises `Held`
at once when another handle holds it (the front end's one live fetch at a time). On Windows `LK_LOCK` itself gives up
after about ten seconds with an error, so the wait is a loop over it: blocking stays blocking, as `flock` is.
"""
import errno
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows: no fcntl; msvcrt there instead
    fcntl = None
    import msvcrt

BUSY: frozenset[int] = frozenset({errno.EACCES, errno.EDEADLK})  # msvcrt's answers for a byte another handle holds


class Held(BlockingIOError):
    """The lock is held by another handle, and the caller asked not to wait."""


def take(fd: int, block: bool) -> None:
    """Take the lock on the open file `fd`: wait for it, or raise Held at once when `block` is False."""
    if fcntl is not None:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX if block else fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise Held(f"{fd} is locked by another handle") from error
        return
    os.lseek(fd, 0, os.SEEK_SET)
    while True:
        try:
            msvcrt.locking(fd, msvcrt.LK_LOCK if block else msvcrt.LK_NBLCK, 1)
            return
        except OSError as error:
            if error.errno not in BUSY:
                raise
            if not block:
                raise Held(f"{fd} is locked by another handle") from error


def release(fd: int) -> None:
    """Release the lock `take` took on `fd`."""
    if fcntl is not None:
        fcntl.flock(fd, fcntl.LOCK_UN)
        return
    os.lseek(fd, 0, os.SEEK_SET)
    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)


@contextmanager
def held(path: Path, block: bool = True) -> Iterator[None]:
    """Hold the lock on `path` (made when absent, never truncated) for the block; see `take`."""
    with path.open("a") as handle:
        take(handle.fileno(), block)
        try:
            yield
        finally:
            release(handle.fileno())
