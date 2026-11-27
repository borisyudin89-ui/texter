"""Write the current editor text to a path the user chose in Save As."""

from __future__ import annotations

import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

from texter.formatting import Segment, format_srt

FORMATS = ("txt", "srt", "md")
DEFAULT_FORMAT = "txt"

_SRT_ARROW = re.compile(
    r"\d{2}:\d{2}:\d{2}[,.]\d{3}\s*-->\s*\d{2}:\d{2}:\d{2}[,.]\d{3}"
)


@dataclass
class SaveDecision:
    body: str | None = None
    empty: bool = False


@dataclass
class SaveResult:
    path: Path | None = None
    cancelled: bool = False
    empty: bool = False


def looks_like_srt(text: str) -> bool:
    return _SRT_ARROW.search(text or "") is not None


def normalize_text(text: str) -> str:
    return (text or "").replace("\r\n", "\n").strip()


def texts_match(left: str, right: str) -> bool:
    return normalize_text(left) == normalize_text(right)


def destination(audio_path: Path, fmt: str) -> Path:
    extension = fmt if fmt.startswith(".") else f".{fmt}"
    return audio_path.parent / f"{audio_path.stem}{extension}"


def decide_body(
    fmt: str,
    field_text: str,
    generated_text: str,
    segments: list[Segment],
) -> SaveDecision:
    """Choose the file body from the current editor contents.

    TXT and MD are the editor text. Untouched recognition saved as SRT
    becomes subtitles. Edited text is written exactly as it stands in the field.
    """
    field = (field_text or "").replace("\r\n", "\n")
    if fmt not in FORMATS:
        fmt = DEFAULT_FORMAT
    if fmt != "srt" or looks_like_srt(field):
        if not field.strip():
            return SaveDecision(empty=True)
        return SaveDecision(body=field)
    if texts_match(field, generated_text):
        subtitles = format_srt(segments)
        if not subtitles.strip():
            return SaveDecision(empty=True)
        return SaveDecision(body=subtitles)
    if not field.strip():
        return SaveDecision(empty=True)
    return SaveDecision(body=field)


def write_text_file(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        newline="\n",
        prefix=f".{path.stem}.",
        suffix=".tmp",
        dir=path.parent,
        delete=False,
    )
    temporary = Path(handle.name)
    try:
        with handle:
            handle.write(body)
        os.replace(temporary, path)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def perform_save(
    path: Path,
    field_text: str,
    generated_text: str,
    segments: list[Segment],
) -> SaveResult:
    fmt = path.suffix.lower().lstrip(".")
    if fmt not in FORMATS:
        fmt = DEFAULT_FORMAT
        path = path.with_suffix(f".{fmt}")
    decision = decide_body(fmt, field_text, generated_text, segments)
    if decision.empty or not decision.body:
        return SaveResult(empty=True)
    write_text_file(path, decision.body)
    return SaveResult(path=path)
