"""Pack the local «Точно» model into build/medium.dat without following empty links."""

from __future__ import annotations

import os
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")

from texter.model_dat import ARCHIVE_FILES, DAT_NAME, MIN_WEIGHTS  # noqa: E402

REPO = "Systran/faster-whisper-medium"
OUT = ROOT / "build" / DAT_NAME


def _snapshot_dirs() -> list[Path]:
    home = Path(os.environ.get("APPDATA", Path.home()))
    caches = [
        home / "Texter" / "models",
        ROOT / "build" / "hf-models",
    ]
    found: list[Path] = []
    plain = ROOT / "build" / "hf-plain" / "medium"
    if plain.is_dir():
        found.append(plain)
    for cache in caches:
        root = cache / "models--Systran--faster-whisper-medium" / "snapshots"
        if not root.is_dir():
            continue
        found.extend(path for path in root.iterdir() if path.is_dir())
    return found


def _real_files(snapshot: Path) -> dict[str, Path]:
    files: dict[str, Path] = {}
    for name in ARCHIVE_FILES:
        link = snapshot / name
        if not link.exists():
            continue
        real = Path(os.path.realpath(link))
        try:
            size = real.stat().st_size
        except OSError:
            continue
        if size <= 0:
            continue
        files[name] = real
    return files


def _complete(files: dict[str, Path]) -> bool:
    weights = files.get("model.bin")
    if weights is None or weights.stat().st_size < MIN_WEIGHTS:
        return False
    return all(name in files for name in ARCHIVE_FILES)


def _download() -> None:
    import huggingface_hub

    dest = ROOT / "build" / "hf-plain" / "medium"
    dest.mkdir(parents=True, exist_ok=True)
    huggingface_hub.snapshot_download(
        REPO,
        local_dir=str(dest),
        allow_patterns=list(ARCHIVE_FILES),
    )


def _source_files() -> dict[str, Path]:
    for snapshot in _snapshot_dirs():
        files = _real_files(snapshot)
        if _complete(files):
            print(f"Беру готовую модель: {snapshot}")
            return files
    print("Готовой модели нет, скачиваю один раз для установщика.")
    _download()
    for snapshot in _snapshot_dirs():
        files = _real_files(snapshot)
        if _complete(files):
            return files
    raise SystemExit("Не удалось собрать полный набор файлов модели «Точно».")


def main() -> None:
    files = _source_files()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    temporary = OUT.with_suffix(".dat.part")
    if temporary.exists():
        temporary.unlink()
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_STORED) as archive:
        for name in ARCHIVE_FILES:
            archive.write(files[name], arcname=name)
            print(f"{name}: {files[name].stat().st_size}")
    with zipfile.ZipFile(temporary) as archive:
        size = archive.getinfo("model.bin").file_size
    if size < MIN_WEIGHTS:
        temporary.unlink(missing_ok=True)
        raise SystemExit(f"model.bin в архиве слишком мал: {size}")
    temporary.replace(OUT)
    print(f"Готово: {OUT} ({OUT.stat().st_size} bytes), model.bin {size}")


if __name__ == "__main__":
    main()
