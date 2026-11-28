"""PyInstaller hook. Runs before the window is created."""

from texter.macos_launch import detach_null_stdin
from texter.windows_launch import hide_child_consoles

hide_child_consoles()
detach_null_stdin()
