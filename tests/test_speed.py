from texter.engine import _decode_options, _threads
from texter.ui import running_fraction


def test_cpu_threads_stay_in_the_portable_range():
    assert 1 <= _threads() <= 8


def test_long_recordings_stay_on_the_fast_path():
    batched, sequential = _decode_options("auto", batch=8)
    assert batched["vad_filter"] is True
    assert sequential["vad_filter"] is True
    assert batched["beam_size"] == 1
    assert batched["batch_size"] == 8
    assert batched["without_timestamps"] is True
    assert sequential["condition_on_previous_text"] is False
    pauses = batched["vad_parameters"]
    assert pauses["min_silence_duration_ms"] >= 300
    assert pauses["speech_pad_ms"] >= 200


def test_progress_climbs_and_stops_short_of_done():
    earlier = 0.0
    for step in range(1, 12):
        value = running_fraction(step * 0.5, expected=8.0, real=0.0)
        assert value > earlier
        assert value < 0.97
        earlier = value
    assert running_fraction(8.0, expected=8.0, real=0.0) > 0.9
    assert running_fraction(1.0, expected=8.0, real=0.8) >= 0.8
