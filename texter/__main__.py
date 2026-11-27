"""python -m texter"""

from __future__ import annotations

import multiprocessing

from texter.paths import setup_logging
from texter.ui import run


def main() -> None:
    multiprocessing.freeze_support()
    setup_logging()
    raise SystemExit(run())


if __name__ == "__main__":
    main()
