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

from texter.audio import AudioError, speech_samples
from texter.formatting import Segment
from texter.model_dat import materialize_default_model
from texter.models import DEFAULT_MODEL
from texter.paths import models_dir

log = logging.getLogger("texter")

Progress = Callable[[float, list[Segment] | None], None]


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


class ModelDownloadError(Exception):
    """The speech model is not on disk and could not be fetched."""


def download_failure_message(model_name: str) -> str:
    from texter.models import model_download_size, model_short_label

    label = model_short_label(model_name)
    size = model_download_size(model_name)
    size_note = f" ({size})" if size else ""
    return (
        f"Не удалось скачать модель «{label}»{size_note}. "
        "Связь с Hugging Face оборвалась. "
        "Нажмите «Распознать» ещё раз: уже скачанное на месте, загрузка продолжится. "
        "Пока модель качается, окно лучше не закрывать."
    )


def downloading_status(model_name: str) -> str:
    from texter.models import model_download_size, model_short_label

    label = model_short_label(model_name)
    size = model_download_size(model_name)
    size_note = f", {size}" if size else ""
    return (
        f"Скачиваю модель «{label}»{size_note}. "
        "Это один раз. Окно не закрывайте: если связь оборвётся, следующее нажатие продолжит загрузку."
    )


def human_error(exc: BaseException) -> str:
    if isinstance(exc, (AudioError, ModelDownloadError)):
        return str(exc)
    text = str(exc).lower()
    network_markers = (
        "getaddrinfo",
        "timed out",
        "connection",
        "huggingface",
        "incomplete snapshot",
        "name resolution",
        "max retries",
        "certificate",
        "network",
        "403",
        "401",
    )
    if any(marker in text for marker in network_markers):
        return (
            "Не удалось скачать модель: связь с Hugging Face оборвалась. "
            "Нажмите «Распознать» ещё раз — загрузка продолжится с того места, где остановилась. "
            "Пока модель качается, окно лучше не закрывать."
        )
    if "winerror 2" in text or "no such file" in text:
        return "Файл не найден."
    if "invalid data" in text or "failed to load audio" in text:
        return "Не получилось прочитать этот файл."
    return "Не удалось распознать запись. Подробности записаны в журнал программы."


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
    """CPU threads for the speech model.

    Past eight threads the model stops getting faster, on a laptop and on a
    desktop, on Windows and on Mac. Extra threads only add overhead.
    """
    count = os.cpu_count() or 4
    return max(1, min(8, count))


def _memory_gb() -> float:
    if sys.platform != "win32":
        return 16.0
    try:
        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        status = MemoryStatus()
        status.dwLength = ctypes.sizeof(status)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return 16.0
        return status.ullTotalPhys / (1024**3)
    except Exception:
        return 16.0


def _decode_options(language: str, batch: int) -> tuple[dict, dict]:
    """Settings that stay fast on CPU, on Windows and on Mac.

    Pauses are cut out so a long recording stays on the batched decoder.
    Without that, anything past half a minute falls back to one chunk at a time.
    """
    language_code = None if language in ("", "auto") else language
    # Pauses longer than this are not decoded. The edge is kept so a quiet word is not cut off.
    pauses = {
        "threshold": 0.5,
        "min_silence_duration_ms": 400,
        "speech_pad_ms": 240,
    }
    shared = {
        "language": language_code,
        "task": "transcribe",
        "beam_size": 1,
        "temperature": 0.0,
        "vad_filter": True,
        "vad_parameters": pauses,
        "without_timestamps": True,
        "condition_on_previous_text": False,
        "log_progress": False,
    }
    if language in ("", "auto"):
        shared["language_detection_segments"] = 1
    return {**shared, "batch_size": batch}, shared


def _batch_size(device: str) -> int:
    """How many audio chunks to decode at once. This is the main speed lever."""
    if device == "cuda":
        return 8
    memory = _memory_gb()
    if memory >= 32:
        return 8
    if memory >= 16:
        return 4
    return 2


def _is_cuda_runtime_error(exc: BaseException) -> bool:
    text = str(exc).lower()
    return any(marker in text for marker in ("cublas", "cuda", "cudnn", "cufft"))


def _is_download_error(exc: BaseException | None) -> bool:
    if exc is None or isinstance(exc, ModelDownloadError):
        return True
    text = str(exc).lower()
    markers = (
        "getaddrinfo",
        "huggingface",
        "incomplete snapshot",
        "connecterror",
        "connection",
        "timed out",
        "name resolution",
    )
    return any(marker in text for marker in markers)


def _local_model(model_name: str) -> str | None:
    """Return the snapshot folder when model.bin is already complete, without touching the network."""
    from faster_whisper.utils import download_model

    try:
        path = download_model(model_name, cache_dir=str(models_dir()), local_files_only=True)
    except Exception:
        log.info("model %s is not complete on disk yet", model_name)
        return None
    model_file = os.path.join(path, "model.bin")
    if os.path.isfile(model_file) and os.path.getsize(model_file) > 0:
        return path
    return None


def _download_model(model_name: str, on_download: Callable[[float], None] | None) -> str:
    from faster_whisper.utils import _MODELS
    import huggingface_hub
    from tqdm.auto import tqdm

    repo_id = _MODELS.get(model_name)
    if repo_id is None:
        raise ModelDownloadError(f"Неизвестная модель: {model_name}")

    class Reporter(tqdm):
        def update(self, n=1):
            displayed = super().update(n)
            total = self.total or 0
            if on_download is not None and total > 0:
                on_download(min(0.99, self.n / total))
            return displayed

    try:
        path = huggingface_hub.snapshot_download(
            repo_id,
            cache_dir=str(models_dir()),
            allow_patterns=[
                "config.json",
                "preprocessor_config.json",
                "model.bin",
                "tokenizer.json",
                "vocabulary.*",
            ],
            tqdm_class=Reporter,
        )
    except Exception as exc:
        log.exception("model download failed for %s", model_name)
        local = _local_model(model_name)
        if local is not None:
            return local
        raise ModelDownloadError(download_failure_message(model_name)) from exc

    local = _local_model(model_name) or path
    if not os.path.isfile(os.path.join(local, "model.bin")):
        raise ModelDownloadError(download_failure_message(model_name))
    return local


class Transcriber:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._model = None
        self._pipeline = None
        self._model_name = ""
        self._device = ""
        self._batch = 1
        self._force_cpu = False

    def is_ready(self, model_name: str) -> bool:
        return self._model is not None and self._model_name == model_name and self._pipeline is not None

    def preload(
        self,
        model_name: str,
        on_status: Callable[[str], None] | None = None,
        on_download: Callable[[float], None] | None = None,
    ) -> None:
        def run() -> None:
            try:
                self._load(model_name, on_status, on_download)
                if on_status is not None and self._model_name == model_name:
                    from texter.models import model_short_label

                    on_status(f"Модель «{model_short_label(model_name)}» готова.")
            except Exception as exc:
                log.exception("model preload failed")
                if on_status is not None:
                    on_status(human_error(exc))

        threading.Thread(target=run, name="texter-model", daemon=True).start()

    def transcribe(
        self,
        wav_path: Path,
        language: str,
        model_name: str,
        cancel: threading.Event,
        on_progress: Progress | None = None,
        on_status: Callable[[str], None] | None = None,
        on_download: Callable[[float], None] | None = None,
        on_work: Callable[[float], None] | None = None,
    ) -> Transcript:
        try:
            return self._transcribe_once(
                wav_path, language, model_name, cancel, on_progress, on_status, on_download, on_work
            )
        except RuntimeError as exc:
            if self._force_cpu or not _is_cuda_runtime_error(exc):
                raise
            log.warning("CUDA is unusable (%s). Switching to CPU.", exc)
            self._force_cpu = True
            self._model = None
            return self._transcribe_once(
                wav_path, language, model_name, cancel, on_progress, on_status, on_download, on_work
            )

    def _transcribe_once(
        self,
        wav_path: Path,
        language: str,
        model_name: str,
        cancel: threading.Event,
        on_progress: Progress | None = None,
        on_status: Callable[[str], None] | None = None,
        on_download: Callable[[float], None] | None = None,
        on_work: Callable[[float], None] | None = None,
    ) -> Transcript:
        model = self._load(model_name, on_status, on_download)
        if cancel.is_set():
            raise RecognitionCancelled([])

        batched, sequential = _decode_options(language, self._batch)
        reached = 0.0

        def report(fraction: float, segments: list[Segment] | None) -> None:
            nonlocal reached
            reached = max(reached, min(0.99, fraction))
            if on_progress is not None:
                on_progress(reached, segments)

        try:
            iterator, info = self._run_decoder(
                model, self._pipeline, wav_path, batched, sequential, report
            )
        except ValueError as exc:
            log.warning("transcription input rejected: %s", exc)
            return Transcript("", 0.0, 0.0, [])

        duration = float(getattr(info, "duration", 0.0) or 0.0)
        work = float(getattr(info, "duration_after_vad", 0.0) or 0.0) or duration
        if on_work is not None:
            on_work(work)
        if on_progress is not None:
            on_progress(0.0, None)
        collected: list[Segment] = []
        for piece in iterator:
            if cancel.is_set():
                raise RecognitionCancelled(collected)
            collected.append(Segment(float(piece.start), float(piece.end), piece.text or ""))
            if duration > 0:
                report(piece.end / duration, collected)

        return Transcript(
            language=getattr(info, "language", "") or "",
            language_probability=float(getattr(info, "language_probability", 0.0) or 0.0),
            duration=duration,
            segments=collected,
        )

    def _run_decoder(self, model, pipeline, wav_path: Path, batched: dict, sequential: dict, report):
        samples = speech_samples(wav_path)
        if pipeline is not None:
            try:
                return _with_chunk_progress(
                    lambda: pipeline.transcribe(samples, **_accepted(pipeline.transcribe, batched)),
                    report,
                )
            except ValueError:
                raise
            except Exception:
                log.exception("batched recognition failed, continuing one chunk at a time")
        return model.transcribe(samples, **_accepted(model.transcribe, sequential))

    def _load(
        self,
        model_name: str,
        on_status: Callable[[str], None] | None = None,
        on_download: Callable[[float], None] | None = None,
    ):
        device, compute = ("cpu", "int8") if self._force_cpu else _device()
        with self._lock:
            return self._load_locked(model_name, device, compute, on_status, on_download)

    def _load_locked(
        self,
        model_name: str,
        device: str,
        compute: str,
        on_status: Callable[[str], None] | None,
        on_download: Callable[[float], None] | None,
    ):
        if self._model is not None and self._model_name == model_name and self._device == device:
            return self._model
        from faster_whisper import BatchedInferencePipeline, WhisperModel

        path = _local_model(model_name)
        if path is None and model_name == DEFAULT_MODEL:
            path = materialize_default_model(on_status)
        if path is None:
            if on_status is not None:
                on_status(downloading_status(model_name))
            path = _download_model(model_name, on_download)
        elif on_status is not None:
            from texter.models import model_short_label

            on_status(f"Загружаю модель «{model_short_label(model_name)}»…")

        threads = _threads()
        try:
            model = WhisperModel(
                path,
                device=device,
                compute_type=compute,
                cpu_threads=threads,
                local_files_only=True,
            )
        except Exception as exc:
            if _is_download_error(exc):
                raise
            log.exception("model load failed on %s/%s, retrying float32 CPU", device, compute)
            if device == "cpu" and compute == "float32":
                raise
            device, compute = "cpu", "float32"
            model = WhisperModel(
                path,
                device=device,
                compute_type=compute,
                cpu_threads=threads,
                local_files_only=True,
            )
        self._model = model
        self._pipeline = BatchedInferencePipeline(model)
        self._batch = _batch_size(device)
        self._model_name = model_name
        self._device = device
        return model


def _with_chunk_progress(start, report):
    """Report each decoded chunk. The library only prints that count to the console."""
    import faster_whisper.transcribe as whisper

    original = whisper.tqdm

    class _Bar:
        def __init__(self, *args, **kwargs) -> None:
            self.total = kwargs.get("total") or 1
            self.n = 0

        def update(self, n: int = 1) -> None:
            self.n += n
            report(self.n / self.total, None)

        def close(self) -> None:
            return None

    whisper.tqdm = _Bar
    try:
        iterator, info = start()
    except Exception:
        whisper.tqdm = original
        raise

    def generate():
        try:
            yield from iterator
        finally:
            whisper.tqdm = original

    return generate(), info


def _accepted(func, options: dict) -> dict:
    allowed = inspect.signature(func).parameters
    return {key: value for key, value in options.items() if key in allowed}
