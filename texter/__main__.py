"""python -m texter"""

from __future__ import annotations

import logging
import multiprocessing

from texter.macos_launch import detach_null_stdin
from texter.windows_launch import hide_child_consoles

hide_child_consoles()
_stdin_replaced = detach_null_stdin()

from texter.paths import setup_logging
from texter.ui import run


def main() -> None:
    multiprocessing.freeze_support()
    setup_logging()
    if _stdin_replaced:
        logging.getLogger("texter").info("stdin replaced before the window so Tk will not build a console")
    raise SystemExit(run())


if __name__ == "__main__":
    main()
