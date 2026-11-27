from texter.formatting import Segment, format_plain, format_srt


def test_plain_text_joins_phrases_and_splits_on_a_pause():
    segments = [
        Segment(0.0, 1.0, " Привет"),
        Segment(1.2, 2.0, "это проверка"),
        Segment(5.0, 6.0, "Дальше другой абзац"),
    ]
    assert format_plain(segments) == "Привет это проверка\n\nДальше другой абзац"


def test_timestamps_are_optional_lines():
    text = format_plain([Segment(65, 66, "Раз")], with_timestamps=True)
    assert text == "[01:05] Раз"


def test_srt_uses_comma_milliseconds():
    text = format_srt([Segment(1.5, 3.25, " Раз два ")])
    assert text == "1\n00:00:01,500 --> 00:00:03,250\nРаз два\n"
