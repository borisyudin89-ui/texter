import zipfile
from pathlib import Path

import pytest

from texter.model_dat import ARCHIVE_FILES, extract_dat


def test_extract_rejects_a_short_model(tmp_path: Path) -> None:
    dat = tmp_path / "medium.dat"
    with zipfile.ZipFile(dat, "w") as archive:
        for name in ARCHIVE_FILES:
            archive.writestr(name, b"x")
    with pytest.raises(RuntimeError):
        extract_dat(dat, tmp_path / "out", min_bytes=100)


def test_extract_writes_the_weights(tmp_path: Path) -> None:
    dat = tmp_path / "medium.dat"
    payload = b"weights-ok"
    with zipfile.ZipFile(dat, "w") as archive:
        for name in ARCHIVE_FILES:
            archive.writestr(name, payload if name == "model.bin" else b"{}")
    dest = extract_dat(dat, tmp_path / "out", min_bytes=len(payload))
    assert (dest / "model.bin").read_bytes() == payload
    assert (dest / "config.json").read_bytes() == b"{}"
