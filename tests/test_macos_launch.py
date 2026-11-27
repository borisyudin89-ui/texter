from texter.macos_launch import tk_would_open_console


def test_finder_null_stdin_would_open_the_tk_console():
    assert tk_would_open_console(False, True, True, 0, False, False) is True


def test_a_terminal_does_not_open_the_tk_console():
    assert tk_would_open_console(True, True, True, 0, False, False) is False


def test_a_regular_file_does_not_open_the_tk_console():
    assert tk_would_open_console(False, True, False, 0, False, False) is False


def test_tk_console_variable_forces_the_console():
    assert tk_would_open_console(True, True, False, 8, True, False) is True
