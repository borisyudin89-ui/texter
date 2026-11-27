"""Keep Tk from building its own console when a Mac app starts from Finder."""

from __future__ import annotations

import os
import stat
import sys

_held_pipe: int | None = None


def tk_would_open_console(
    isatty: bool,
    stat_ok: bool,
    is_char_device: bool,
    blocks: int,
    tk_console: bool,
    has_startup_script: bool,
) -> bool:
    """Same decision as Tk's TkpInit on macOS.

    Finder points stdin at /dev/null. Tk then builds a console window, and on
    macOS 15 that window's menu title is empty, so AppKit aborts the process.
    """
    stdin_is_nullish = (not isatty) and ((not stat_ok) or (is_char_device and blocks == 0))
    if tk_console:
        return True
    return stdin_is_nullish and not has_startup_script


def detach_null_stdin() -> None:
    """Point stdin at a pipe when it is /dev/null, so Tk skips the console."""
    global _held_pipe
    if sys.platform != "darwin":
        return
    os.environ.pop("TK_CONSOLE", None)
    try:
        isatty = os.isatty(0)
        st = os.fstat(0)
        stat_ok = True
        is_char = stat.S_ISCHR(st.st_mode)
        blocks = int(getattr(st, "st_blocks", 0))
    except OSError:
        isatty = False
        stat_ok = False
        is_char = False
        blocks = 0
    if not tk_would_open_console(isatty, stat_ok, is_char, blocks, tk_console=False, has_startup_script=False):
        return
    read_fd, write_fd = os.pipe()
    try:
        os.dup2(read_fd, 0)
    finally:
        os.close(read_fd)
    _held_pipe = write_fd
