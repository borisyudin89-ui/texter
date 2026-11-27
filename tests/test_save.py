from pathlib import Path

from texter.formatting import Segment, format_plain
from texter.save import decide_body, destination, looks_like_srt, perform_save, write_text_file


def test_suggested_name_uses_the_audio_stem(tmp_path: Path):
    audio = tmp_path / "records" / "interview.m4a"
    assert destination(audio, "txt") == tmp_path / "records" / "interview.txt"
    assert destination(audio, "srt") == tmp_path / "records" / "interview.srt"


def test_chosen_path_keeps_the_edited_field(tmp_path: Path):
    segments = [Segment(0, 1, "Черновик")]
    for fmt in ("txt", "md"):
        path = tmp_path / f"заметка.{fmt}"
        result = perform_save(path, "Исправленный текст", "Черновик", segments)
        assert result.path == path
        assert path.read_text(encoding="utf-8") == "Исправленный текст"


def test_unedited_plain_text_becomes_srt(tmp_path: Path):
    segments = [Segment(0, 1.5, "Привет")]
    generated = format_plain(segments)
    path = tmp_path / "talk.srt"
    result = perform_save(path, generated, generated, segments)
    assert result.path == path
    body = path.read_text(encoding="utf-8")
    assert "00:00:00,000 --> 00:00:01,500" in body
    assert "Привет" in body


def test_edited_text_saved_as_srt_keeps_the_edit(tmp_path: Path):
    path = tmp_path / "talk.srt"
    result = perform_save(path, "Моя правка", "Привет", [Segment(0, 1, "Привет")])
    assert result.path == path
    assert path.read_text(encoding="utf-8") == "Моя правка"


def test_real_srt_in_the_field_is_saved_as_is(tmp_path: Path):
    path = tmp_path / "talk.srt"
    edited = "1\n00:00:00,000 --> 00:00:01,000\nИсправленный\n"
    result = perform_save(path, edited, "Привет", [Segment(0, 1, "Привет")])
    assert result.path is not None
    assert path.read_text(encoding="utf-8") == edited


def test_chosen_name_is_written_even_if_a_file_exists(tmp_path: Path):
    path = tmp_path / "голос.txt"
    path.write_text("старое", encoding="utf-8")
    result = perform_save(path, "новое", "", [])
    assert result.path == path
    assert path.read_text(encoding="utf-8") == "новое"


def test_unknown_extension_becomes_txt(tmp_path: Path):
    result = perform_save(tmp_path / "заметка.doc", "Привет", "", [])
    assert result.path == tmp_path / "заметка.txt"
    assert result.path.read_text(encoding="utf-8") == "Привет"


def test_write_text_file_is_utf8(tmp_path: Path):
    path = tmp_path / "заметка.txt"
    write_text_file(path, "Привет — мир")
    assert path.read_bytes().startswith("Привет".encode("utf-8"))


def test_looks_like_srt_and_empty_decision():
    assert looks_like_srt("1\n00:00:01,000 --> 00:00:02,000\nДа")
    assert not looks_like_srt("Просто текст без таймкодов")
    assert decide_body("txt", "   ", "", []).empty
