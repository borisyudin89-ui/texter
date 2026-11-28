import subprocess
import sys

from texter.macos_launch import should_replace_stdin, tk_would_open_console
from texter.windows_launch import hidden_popen_kwargs


def test_finder_null_stdin_would_open_the_tk_console():
    assert tk_would_open_console(False, True, True, 0, False, False) is True


def test_a_terminal_does_not_open_the_tk_console():
    assert tk_would_open_console(True, True, True, 0, False, False) is False


def test_a_regular_file_does_not_open_the_tk_console():
    assert tk_would_open_console(False, True, False, 0, False, False) is False


def test_tk_console_variable_forces_the_console():
    assert tk_would_open_console(True, True, False, 8, True, False) is True


def test_mac_app_replaces_stdin_even_when_the_block_count_is_not_zero():
    assert should_replace_stdin("darwin", False) is True
    assert should_replace_stdin("darwin", True) is False
    assert should_replace_stdin("win32", False) is False


def test_windows_helper_programs_get_no_console():
    kwargs = hidden_popen_kwargs()
    if sys.platform != "win32":
        assert kwargs == {}
        return
    assert kwargs["creationflags"] & subprocess.CREATE_NO_WINDOW
    assert kwargs["startupinfo"].wShowWindow == subprocess.SW_HIDE
