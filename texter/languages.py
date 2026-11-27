"""Languages shown in the window.

To add a language, append one pair: a Whisper language code and a label.
Codes are ISO 639-1 tags Whisper accepts, for example ("de", "Deutsch")
or ("uk", "Українська"). "auto" detects the language from the recording.
"""

from __future__ import annotations

LANGUAGES: list[tuple[str, str]] = [
    ("auto", "Авто — русский и английский"),
    ("ru", "Русский"),
    ("en", "English"),
]

LANGUAGE_NAMES = {
    "ru": "русский",
    "en": "английский",
    "uk": "украинский",
    "de": "немецкий",
    "fr": "французский",
    "es": "испанский",
    "it": "итальянский",
    "pl": "польский",
    "tr": "турецкий",
    "zh": "китайский",
}


def language_label(code: str) -> str:
    for item, label in LANGUAGES:
        if item == code:
            return label
    return LANGUAGES[0][1]


def language_code(label: str) -> str:
    for item, item_label in LANGUAGES:
        if item_label == label:
            return item
    return "auto"


def language_name(code: str) -> str:
    return LANGUAGE_NAMES.get(code, code or "не определён")
