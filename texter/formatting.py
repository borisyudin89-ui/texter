"""Plain text and SRT built from recognition segments."""

from __future__ import annotations

from dataclasses import dataclass

PARAGRAPH_GAP_SECONDS = 1.8


@dataclass(frozen=True)
class Segment:
    start: float
    end: float
    text: str


def clean_phrase(text: str) -> str:
    return " ".join((text or "").split())


def clock(seconds: float) -> str:
    whole = max(0, int(seconds))
    hours, remainder = divmod(whole, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def srt_timestamp(seconds: float) -> str:
    total_ms = max(0, int(round(float(seconds) * 1000)))
    hours, total_ms = divmod(total_ms, 3_600_000)
    minutes, total_ms = divmod(total_ms, 60_000)
    secs, millis = divmod(total_ms, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def format_plain(segments: list[Segment], with_timestamps: bool = False) -> str:
    if with_timestamps:
        lines: list[str] = []
        previous_end: float | None = None
        for segment in segments:
            text = clean_phrase(segment.text)
            if not text:
                continue
            if previous_end is not None and segment.start - previous_end > PARAGRAPH_GAP_SECONDS and lines:
                lines.append("")
            lines.append(f"[{clock(segment.start)}] {text}")
            previous_end = segment.end
        return "\n".join(lines)

    paragraphs: list[list[str]] = []
    current: list[str] = []
    previous_end = None
    for segment in segments:
        text = clean_phrase(segment.text)
        if not text:
            continue
        gap = 0 if previous_end is None else segment.start - previous_end
        if current and gap > PARAGRAPH_GAP_SECONDS:
            paragraphs.append(current)
            current = []
        current.append(text)
        previous_end = segment.end
    if current:
        paragraphs.append(current)
    return "\n\n".join(" ".join(parts) for parts in paragraphs)


def format_srt(segments: list[Segment]) -> str:
    blocks: list[str] = []
    index = 1
    for segment in segments:
        text = clean_phrase(segment.text)
        if not text:
            continue
        start = srt_timestamp(segment.start)
        end = srt_timestamp(max(segment.end, segment.start))
        blocks.append(f"{index}\n{start} --> {end}\n{text}")
        index += 1
    if not blocks:
        return ""
    return "\n\n".join(blocks) + "\n"
