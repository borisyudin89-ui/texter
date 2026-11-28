"""Stop Windows from showing a console for every helper program."""

from __future__ import annotations

import subprocess
import sys


def hidden_popen_kwargs() -> dict:
    """Flags that keep a child program from opening its own console window."""
    if sys.platform != "win32":
        return {}
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = subprocess.SW_HIDE
    return {
        "creationflags": subprocess.CREATE_NO_WINDOW,
        "startupinfo": startupinfo,
    }


def hide_child_consoles() -> None:
    """Make every later subprocess.Popen on Windows stay invisible."""
    if sys.platform != "win32":
        return
    if getattr(subprocess.Popen, "_texter_no_window", False):
        return
    original = subprocess.Popen

    class _HiddenPopen(original):
        _texter_no_window = True

        def __init__(self, *args, **kwargs):
            extra = hidden_popen_kwargs()
            flags = int(kwargs.get("creationflags") or 0)
            kwargs["creationflags"] = flags | int(extra["creationflags"])
            if kwargs.get("startupinfo") is None:
                kwargs["startupinfo"] = extra["startupinfo"]
            super().__init__(*args, **kwargs)

    subprocess.Popen = _HiddenPopen
