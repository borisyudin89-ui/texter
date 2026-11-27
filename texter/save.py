"""Decide what to write and put it next to the source audio.

The destination folder is always the audio file's parent. The default name
is the audio stem plus the chosen extension. An existing file is never
replaced until the user confirms it.
"""

from __future__ import annotations

import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from texter.formatting import Segment, format_srt

FORMATS = ("txt", "srt", "md")
DEFAULT_FORMAT = "txt"

_SRT_ARROW = re.compile(
    r"\d{2}:\d{2}:\d{2}[,.]\d{3}\s*-->\s*\d{2}:\d{2}:\d{2}[,.]\d{3}"
)

Ask = Callable[[str, str, list[tuple[str, str]]], str | None]

SRT_TITLE = "Как сохранить SRT"
SRT_MESSAGE = (
    "Текст в поле изменён и не похож на субтитры.\n"
    "Сохранить отредактированный текст как есть или исходные субтитры?"
)
SRT_OPTIONS = [
    ("Отредактированный текст", "edited"),
    ("Исходные субтитры", "original"),
    ("Отмена", "cancel"),
]


@dataclass
class SaveDecision:
    body: str | None = None
    ask_edited_srt: bool = False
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


def copy_path(path: Path) -> Path:
    """First free sibling: name-2.ext, then name-3.ext, and so on."""
    number = 2
    while True:
        candidate = path.with_name(f"{path.stem}-{number}{path.suffix}")
        if not candidate.exists():
            return candidate
        number += 1


def decide_body(
    fmt: str,
    field_text: str,
    generated_text: str,
    segments: list[Segment],
) -> SaveDecision:
    """Choose the file body from the current editor contents.

    TXT and MD are the editor text. SRT is the editor text when it already
    looks like subtitles. Plain recognition text becomes SRT from the
    original segments. If the user edited that plain text, the caller asks.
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
    return SaveDecision(ask_edited_srt=True)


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
    audio_path: Path,
    fmt: str,
    field_text: str,
    generated_text: str,
    segments: list[Segment],
    ask: Ask,
) -> SaveResult:
    decision = decide_body(fmt, field_text, generated_text, segments)
    if decision.empty:
        return SaveResult(empty=True)

    body = decision.body
    if decision.ask_edited_srt:
        choice = ask(SRT_TITLE, SRT_MESSAGE, SRT_OPTIONS)
        if choice in (None, "cancel"):
            return SaveResult(cancelled=True)
        if choice == "original":
            body = format_srt(segments)
        else:
            body = (field_text or "").replace("\r\n", "\n")
        if not (body or "").strip():
            return SaveResult(empty=True)

    target = destination(audio_path, fmt if fmt in FORMATS else DEFAULT_FORMAT)
    if target.exists():
        duplicate = copy_path(target)
        message = (
            f"В папке аудио уже есть файл {target.name}.\n"
            f"{target.parent}\n"
            f"Заменить его или сохранить копию {duplicate.name}?"
        )
        options = [
            ("Заменить", "overwrite"),
            ("Сохранить копию", "copy"),
            ("Отмена", "cancel"),
        ]
        choice = ask("Файл уже есть", message, options)
        if choice in (None, "cancel"):
            return SaveResult(cancelled=True)
        if choice == "copy":
            target = duplicate

    write_text_file(target, body or "")
    return SaveResult(path=target)
