import struct
import wave
from pathlib import Path

import pytest

from texter.audio import convert_to_wav, probe_duration
from texter.languages import LANGUAGES


def _write_wav(path: Path, rate: int = 44100, channels: int = 2) -> None:
    with wave.open(str(path), "w") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        frame = struct.pack("<" + ("h" * channels), *([1200, -1200][:channels]))
        handle.writeframes(frame * rate)


def test_language_list_starts_with_russian_and_english():
    codes = [code for code, _label in LANGUAGES]
    assert codes[0] == "auto"
    assert "ru" in codes
    assert "en" in codes


def test_conversion_makes_16k_mono_wav(tmp_path: Path):
    source = tmp_path / "stereo.wav"
    dest = tmp_path / "out.wav"
    _write_wav(source)
    import threading

    convert_to_wav(source, dest, threading.Event())
    with wave.open(str(dest), "r") as handle:
        assert handle.getnchannels() == 1
        assert handle.getframerate() == 16000
        assert handle.getnframes() > 0
    duration = probe_duration(source)
    assert duration is not None
    assert duration == pytest.approx(1.0, abs=0.1)
