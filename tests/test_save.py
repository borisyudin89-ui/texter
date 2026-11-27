from pathlib import Path

from texter.formatting import Segment, format_plain
from texter.save import (
    copy_path,
    decide_body,
    destination,
    looks_like_srt,
    perform_save,
    write_text_file,
)


def _audio(folder: Path, name: str = "talk.mp3") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_bytes(b"audio")
    return path


def test_destination_stays_next_to_the_audio(tmp_path: Path):
    audio = tmp_path / "records" / "interview.m4a"
    assert destination(audio, "txt") == tmp_path / "records" / "interview.txt"
    assert destination(audio, "srt") == tmp_path / "records" / "interview.srt"
    assert destination(audio, "md") == tmp_path / "records" / "interview.md"


def test_txt_and_md_keep_the_edited_field(tmp_path: Path):
    audio = _audio(tmp_path)
    segments = [Segment(0, 1, "Черновик")]
    for fmt in ("txt", "md"):
        result = perform_save(audio, fmt, "Исправленный текст", "Черновик", segments, _fail_ask)
        assert result.path == tmp_path / f"talk.{fmt}"
        assert result.path.read_text(encoding="utf-8") == "Исправленный текст"


def test_unedited_plain_text_becomes_srt(tmp_path: Path):
    audio = _audio(tmp_path, "talk.wav")
    segments = [Segment(0, 1.5, "Привет")]
    generated = format_plain(segments)
    result = perform_save(audio, "srt", generated, generated, segments, _fail_ask)
    assert result.path is not None
    body = result.path.read_text(encoding="utf-8")
    assert "00:00:00,000 --> 00:00:01,500" in body
    assert "Привет" in body


def test_edited_srt_asks_and_can_keep_the_edit(tmp_path: Path):
    audio = _audio(tmp_path)
    seen = {}

    def ask(title, message, options):
        seen["title"] = title
        seen["message"] = message
        seen["first"] = options[0][1]
        return "edited"

    result = perform_save(audio, "srt", "Моя правка", "Привет", [Segment(0, 1, "Привет")], ask)
    assert seen["first"] == "edited"
    assert "изменён" in seen["message"]
    assert result.path is not None
    assert result.path.read_text(encoding="utf-8") == "Моя правка"


def test_edited_srt_can_keep_original_subtitles(tmp_path: Path):
    audio = _audio(tmp_path)

    def ask(_title, _message, _options):
        return "original"

    result = perform_save(audio, "srt", "Моя правка", "Привет", [Segment(0, 1.2, "Привет")], ask)
    assert result.path is not None
    assert "-->" in result.path.read_text(encoding="utf-8")
    assert "Моя правка" not in result.path.read_text(encoding="utf-8")


def test_real_srt_in_the_field_is_saved_as_is(tmp_path: Path):
    audio = _audio(tmp_path)
    edited = "1\n00:00:00,000 --> 00:00:01,000\nИсправленный\n"
    result = perform_save(audio, "srt", edited, "Привет", [Segment(0, 1, "Привет")], _fail_ask)
    assert result.path is not None
    assert result.path.read_text(encoding="utf-8") == edited


def test_existing_file_is_not_overwritten_without_a_choice(tmp_path: Path):
    audio = _audio(tmp_path)
    existing = tmp_path / "talk.txt"
    existing.write_text("старое", encoding="utf-8")

    cancelled = perform_save(audio, "txt", "новое", "", [], lambda *_args: "cancel")
    assert cancelled.cancelled
    assert existing.read_text(encoding="utf-8") == "старое"

    copied = perform_save(audio, "txt", "новое", "", [], lambda *_args: "copy")
    assert copied.path == tmp_path / "talk-2.txt"
    assert copied.path.read_text(encoding="utf-8") == "новое"
    assert existing.read_text(encoding="utf-8") == "старое"

    replaced = perform_save(audio, "txt", "замена", "", [], lambda *_args: "overwrite")
    assert replaced.path == existing
    assert existing.read_text(encoding="utf-8") == "замена"


def test_copy_path_skips_taken_suffixes(tmp_path: Path):
    original = tmp_path / "voice.txt"
    original.write_text("a", encoding="utf-8")
    (tmp_path / "voice-2.txt").write_text("b", encoding="utf-8")
    assert copy_path(original) == tmp_path / "voice-3.txt"


def test_write_text_file_is_utf8(tmp_path: Path):
    path = tmp_path / "заметка.txt"
    write_text_file(path, "Привет — мир")
    assert path.read_bytes().startswith("Привет".encode("utf-8"))


def test_looks_like_srt_and_empty_decision():
    assert looks_like_srt("1\n00:00:01,000 --> 00:00:02,000\nДа")
    assert not looks_like_srt("Просто текст без таймкодов")
    assert decide_body("txt", "   ", "", []).empty


def _fail_ask(*_args):
    raise AssertionError("dialog was not expected")
