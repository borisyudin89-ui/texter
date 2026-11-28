"""Keep Tk from building its own console when a Mac app starts from Finder."""

from __future__ import annotations

import os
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


def should_replace_stdin(platform: str, isatty: bool) -> bool:
    """A Mac app opened from Finder has no terminal. Tk then builds a console and aborts.

    The Intel crash is that console. Replacing every non-terminal stdin avoids
    depending on the device's block count, which can disagree with Tk's check.
    """
    return platform == "darwin" and not isatty


def detach_null_stdin() -> bool:
    """Point a non-terminal stdin at a pipe, so Tk skips the console. Returns True if replaced."""
    global _held_pipe
    if sys.platform != "darwin":
        return False
    os.environ.pop("TK_CONSOLE", None)
    try:
        isatty = os.isatty(0)
    except OSError:
        isatty = False
    if not should_replace_stdin(sys.platform, isatty):
        return False
    read_fd, write_fd = os.pipe()
    try:
        os.dup2(read_fd, 0)
    finally:
        os.close(read_fd)
    _held_pipe = write_fd
    return True
