"""Local speech recognition. Audio is not uploaded."""

from __future__ import annotations

import ctypes
import inspect
import logging
import os
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from texter.audio import AudioError
from texter.formatting import Segment
from texter.paths import models_dir

log = logging.getLogger("texter")

Progress = Callable[[float, list[Segment]], None]


class RecognitionCancelled(Exception):
    def __init__(self, segments: list[Segment]):
        super().__init__("cancelled")
        self.segments = segments


@dataclass
class Transcript:
    language: str
    language_probability: float
    duration: float
    segments: list[Segment]


def human_error(exc: BaseException) -> str:
    if isinstance(exc, AudioError):
        return str(exc)
    text = str(exc).lower()
    network_markers = (
        "getaddrinfo",
        "timed out",
        "connection",
        "huggingface",
        "name resolution",
        "max retries",
        "certificate",
        "network",
        "403",
        "401",
    )
    if any(marker in text for marker in network_markers):
        return (
            "Не удалось скачать модель. Проверьте интернет: "
            "она нужна только при первом запуске этой модели."
        )
    if "winerror 2" in text or "no such file" in text:
        return "Файл не найден."
    if "invalid data" in text or "failed to load audio" in text:
        return "Не получилось прочитать этот файл."
    return "Не удалось распознать запись. Подробности записаны в журнал Texter."


def _cuda_libs_present() -> bool:
    if sys.platform != "win32":
        return True
    try:
        ctypes.WinDLL("cublas64_12.dll")
    except OSError:
        return False
    return True


def _device() -> tuple[str, str]:
    try:
        import ctranslate2

        if ctranslate2.get_cuda_device_count() > 0 and _cuda_libs_present():
            return "cuda", "float16"
    except Exception:
        log.info("CUDA is not available, using CPU", exc_info=True)
    return "cpu", "int8"


def _threads() -> int:
    return max(1, (os.cpu_count() or 4) - 1)


def _is_cuda_runtime_error(exc: BaseException) -> bool:
    text = str(exc).lower()
    return any(marker in text for marker in ("cublas", "cuda", "cudnn", "cufft"))


class Transcriber:
    def __init__(self) -> None:
        self._model = None
        self._model_name = ""
        self._device = ""
        self._force_cpu = False

    def transcribe(
        self,
        wav_path: Path,
        language: str,
        model_name: str,
        vad: bool,
        cancel: threading.Event,
        on_progress: Progress | None = None,
    ) -> Transcript:
        try:
            return self._transcribe_once(wav_path, language, model_name, vad, cancel, on_progress)
        except RuntimeError as exc:
            if self._force_cpu or not _is_cuda_runtime_error(exc):
                raise
            log.warning("CUDA is unusable (%s). Switching to CPU.", exc)
            self._force_cpu = True
            self._model = None
            return self._transcribe_once(wav_path, language, model_name, vad, cancel, on_progress)

    def _transcribe_once(
        self,
        wav_path: Path,
        language: str,
        model_name: str,
        vad: bool,
        cancel: threading.Event,
        on_progress: Progress | None = None,
    ) -> Transcript:
        model = self._load(model_name)
        if cancel.is_set():
            raise RecognitionCancelled([])

        options: dict = {
            "language": None if language in ("", "auto") else language,
            "task": "transcribe",
            "beam_size": 5,
            "vad_filter": vad,
            "condition_on_previous_text": False,
            "log_progress": False,
        }
        if vad:
            options["vad_parameters"] = {
                "min_silence_duration_ms": 500,
                "speech_pad_ms": 400,
            }
        if language == "ru":
            options["initial_prompt"] = "Точная расшифровка речи на русском языке."
        elif language == "en":
            options["initial_prompt"] = "Accurate transcript of English speech."
        signature = inspect.signature(model.transcribe)
        if language in ("", "auto") and "language_detection_segments" in signature.parameters:
            options["language_detection_segments"] = 3

        try:
            iterator, info = model.transcribe(str(wav_path), **options)
        except ValueError as exc:
            log.warning("transcription input rejected: %s", exc)
            if vad:
                return Transcript("", 0.0, 0.0, [])
            raise

        duration = float(getattr(info, "duration", 0.0) or 0.0)
        collected: list[Segment] = []
        for piece in iterator:
            if cancel.is_set():
                raise RecognitionCancelled(collected)
            collected.append(Segment(float(piece.start), float(piece.end), piece.text or ""))
            if on_progress is not None and duration > 0:
                on_progress(min(0.99, piece.end / duration), collected)
            elif on_progress is not None:
                on_progress(0.0, collected)

        return Transcript(
            language=getattr(info, "language", "") or "",
            language_probability=float(getattr(info, "language_probability", 0.0) or 0.0),
            duration=duration,
            segments=collected,
        )

    def _load(self, model_name: str):
        device, compute = ("cpu", "int8") if self._force_cpu else _device()
        if self._model is not None and self._model_name == model_name and self._device == device:
            return self._model
        from faster_whisper import WhisperModel

        root = str(models_dir())
        threads = _threads()
        try:
            model = WhisperModel(
                model_name,
                device=device,
                compute_type=compute,
                download_root=root,
                cpu_threads=threads,
            )
        except Exception:
            log.exception("model load failed on %s/%s, retrying float32 CPU", device, compute)
            if device == "cpu" and compute == "float32":
                raise
            device, compute = "cpu", "float32"
            model = WhisperModel(
                model_name,
                device=device,
                compute_type=compute,
                download_root=root,
                cpu_threads=threads,
            )
        self._model = model
        self._model_name = model_name
        self._device = device
        return model
