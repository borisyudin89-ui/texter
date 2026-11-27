"""PyInstaller hook. Runs before the window is created."""

from texter.macos_launch import detach_null_stdin

detach_null_stdin()
