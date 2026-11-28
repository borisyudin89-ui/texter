"""Turn any audio or video file into 16 kHz mono WAV."""

from __future__ import annotations

import re
import shutil
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path

from texter.windows_launch import hidden_popen_kwargs

_DURATION = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_OUT_TIME = re.compile(r"out_time=(\d+):(\d+):(\d+(?:\.\d+)?)")


class AudioError(Exception):
    pass


class ConversionCancelled(Exception):
    pass


def ffmpeg_candidates() -> list[str]:
    found: list[str] = []
    system = shutil.which("ffmpeg")
    if system:
        found.append(system)
    try:
        import imageio_ffmpeg

        bundled = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        bundled = ""
        if not found:
            raise AudioError("Не найден FFmpeg, поэтому файл нечем прочитать.") from exc
    if bundled and bundled not in found:
        found.append(bundled)
    if not found:
        raise AudioError("Не найден FFmpeg, поэтому файл нечем прочитать.")
    return found


def _run(
    exe: str,
    args: list[str],
    cancel: threading.Event | None,
    timeout: float | None = None,
    check: bool = True,
) -> str:
    process = subprocess.Popen(
        [exe, *args],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        **hidden_popen_kwargs(),
    )
    chunks: list[bytes] = []

    def _read() -> None:
        assert process.stderr is not None
        chunks.append(process.stderr.read())

    reader = threading.Thread(target=_read, daemon=True)
    reader.start()
    started = time.monotonic()
    while process.poll() is None:
        if cancel is not None and cancel.is_set():
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
            reader.join(timeout=2)
            raise ConversionCancelled()
        if timeout is not None and time.monotonic() - started > timeout:
            process.kill()
            reader.join(timeout=2)
            return b"".join(chunks).decode("utf-8", "replace")
        time.sleep(0.1)
    reader.join(timeout=5)
    text = b"".join(chunks).decode("utf-8", "replace")
    if check and process.returncode not in (0, None):
        raise AudioError(_ffmpeg_message(text))
    return text


def _ffmpeg_message(stderr: str) -> str:
    lowered = stderr.lower()
    if "does not contain any stream" in lowered or "matches no streams" in lowered or "output file is empty" in lowered:
        return "В файле нет звуковой дорожки."
    if "invalid data" in lowered or "error opening input" in lowered or "moov atom not found" in lowered:
        return "Не получилось прочитать этот файл. Попробуйте другой формат."
    tail = " ".join(line.strip() for line in stderr.splitlines() if line.strip())[-300:]
    if tail:
        return f"Не получилось конвертировать файл. {tail}"
    return "Не получилось конвертировать файл."


def speech_samples(path: Path):
    """Read the WAV we just wrote as 16 kHz mono samples.

    Recognition then skips the extra audio library. That library's open()
    on the Mac build rejects the argument the recognizer always passes.
    """
    import numpy as np
    import wave

    with wave.open(str(path), "rb") as handle:
        channels = handle.getnchannels()
        width = handle.getsampwidth()
        rate = handle.getframerate()
        frames = handle.readframes(handle.getnframes())
    if width != 2 or channels < 1 or rate <= 0:
        raise AudioError("Не получилось прочитать этот файл. Попробуйте другой формат.")
    audio = np.frombuffer(frames, dtype="<i2").astype(np.float32)
    if channels > 1:
        usable = audio.size - (audio.size % channels)
        audio = audio[:usable].reshape(-1, channels).mean(axis=1)
    audio /= 32768.0
    if rate != 16000 and audio.size:
        target = max(1, int(round(audio.size * 16000 / rate)))
        audio = np.interp(
            np.linspace(0, audio.size, target, endpoint=False),
            np.arange(audio.size),
            audio,
        ).astype(np.float32)
    return np.ascontiguousarray(audio)


def probe_duration(path: Path) -> float | None:
    try:
        exe = ffmpeg_candidates()[0]
    except AudioError:
        return None
    text = _run(exe, ["-hide_banner", "-i", str(path)], cancel=None, timeout=20, check=False)
    match = _DURATION.search(text)
    if not match:
        return None
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def _seconds(match: re.Match[str]) -> float:
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def convert_to_wav(
    source: Path,
    dest: Path,
    cancel: threading.Event,
    on_progress: Callable[[float], None] | None = None,
) -> None:
    duration = probe_duration(source)
    errors: list[str] = []
    for exe in ffmpeg_candidates():
        if dest.exists():
            dest.unlink()
        try:
            _convert_with(exe, source, dest, cancel, on_progress, duration)
        except ConversionCancelled:
            raise
        except AudioError as exc:
            errors.append(str(exc))
            continue
        if dest.exists() and dest.stat().st_size > 44:
            if on_progress is not None:
                on_progress(1.0)
            return
        errors.append("В файле нет звуковой дорожки.")
    raise AudioError(errors[-1] if errors else "Не получилось конвертировать файл.")


def _convert_with(
    exe: str,
    source: Path,
    dest: Path,
    cancel: threading.Event,
    on_progress: Callable[[float], None] | None,
    duration: float | None,
) -> None:
    process = subprocess.Popen(
        [
            exe,
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostats",
            "-y",
            "-threads",
            "0",
            "-i",
            str(source),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            "-progress",
            "pipe:1",
            str(dest),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        **hidden_popen_kwargs(),
    )
    errors: list[bytes] = []

    def _read_errors() -> None:
        assert process.stderr is not None
        errors.append(process.stderr.read())

    reader = threading.Thread(target=_read_errors, daemon=True)
    reader.start()
    assert process.stdout is not None
    try:
        for raw in process.stdout:
            if cancel.is_set():
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                raise ConversionCancelled()
            if on_progress is None or not duration:
                continue
            match = _OUT_TIME.search(raw.decode("utf-8", "replace"))
            if match:
                on_progress(min(0.99, _seconds(match) / duration))
    finally:
        process.wait(timeout=10)
        reader.join(timeout=5)
    text = b"".join(errors).decode("utf-8", "replace")
    if process.returncode not in (0, None):
        raise AudioError(_ffmpeg_message(text))
