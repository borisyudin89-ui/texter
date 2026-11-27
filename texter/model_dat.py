"""The default model shipped inside the installer as one archive."""

from __future__ import annotations

import logging
import os
import shutil
import sys
import zipfile
from pathlib import Path

from texter.models import DEFAULT_MODEL
from texter.paths import models_dir, resource_path

log = logging.getLogger("texter")

DAT_NAME = "medium.dat"
ARCHIVE_FILES = ("config.json", "model.bin", "tokenizer.json", "vocabulary.txt")
# The real medium weights are 1,527,906,378 bytes. Anything smaller is not the model.
MIN_WEIGHTS = 1_500_000_000


def bundled_dat() -> Path | None:
    """Return the installer archive when it is present and large enough to hold the weights."""
    candidates = [resource_path(DAT_NAME)]
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).resolve()
        candidates.append(exe.parent / DAT_NAME)
        candidates.append(exe.parent.parent / "Resources" / DAT_NAME)
    else:
        candidates.append(Path(__file__).resolve().parent.parent / "build" / DAT_NAME)
    for path in candidates:
        try:
            if path.is_file() and path.stat().st_size >= MIN_WEIGHTS:
                return path
        except OSError:
            continue
    return None


def installed_model_dir(model_name: str = DEFAULT_MODEL) -> Path:
    return models_dir() / "bundled" / model_name


def ready_model_dir(model_name: str = DEFAULT_MODEL, min_bytes: int = MIN_WEIGHTS) -> Path | None:
    folder = installed_model_dir(model_name)
    weights = folder / "model.bin"
    try:
        if weights.is_file() and weights.stat().st_size >= min_bytes:
            return folder
    except OSError:
        return None
    return None


def extract_dat(dat: Path, dest: Path, min_bytes: int = MIN_WEIGHTS) -> Path:
    """Copy the archived model onto disk. CTranslate2 reads a folder, not the archive itself."""
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dat) as archive:
        names = set(archive.namelist())
        missing = [name for name in ARCHIVE_FILES if name not in names]
        if missing:
            raise RuntimeError(f"В архиве модели нет файлов: {', '.join(missing)}")
        if archive.getinfo("model.bin").file_size < min_bytes:
            raise RuntimeError("Архив модели повреждён: веса слишком малы.")
        for name in ARCHIVE_FILES:
            target = dest / name
            temporary = dest / f"{name}.part"
            with archive.open(name) as source, temporary.open("wb") as output:
                shutil.copyfileobj(source, output, length=1024 * 1024)
            os.replace(temporary, target)
    weights = dest / "model.bin"
    if weights.stat().st_size < min_bytes:
        raise RuntimeError("Модель из архива записалась не полностью.")
    return dest


def materialize_default_model(on_status=None) -> str | None:
    """Use the bundled archive for «Точно» and never download it when the archive is there."""
    ready = ready_model_dir(DEFAULT_MODEL)
    if ready is not None:
        return str(ready)
    dat = bundled_dat()
    if dat is None:
        return None
    if on_status is not None:
        on_status("Распаковываю модель «Точно»…")
    log.info("unpacking bundled model from %s", dat)
    folder = extract_dat(dat, installed_model_dir(DEFAULT_MODEL))
    return str(folder)
