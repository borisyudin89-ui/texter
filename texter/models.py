"""Speech models. Append a row to offer another size in the window."""

from __future__ import annotations

# id, short label, hint shown in the menu
MODELS: list[tuple[str, str, str]] = [
    ("small", "Быстро", "быстрее, слабее на длинном русском"),
    ("medium", "Точно", "лучший баланс для русского"),
    ("large-v3", "Максимум", "выше качество, дольше ждать"),
]

DEFAULT_MODEL = "medium"

# Approximate download size, shown while the file is fetched.
MODEL_DOWNLOAD_SIZE = {
    "small": "около 0,5 ГБ",
    "medium": "около 1,5 ГБ",
    "large-v3": "около 3 ГБ",
}


def model_menu_label(model_id: str, label: str, hint: str) -> str:
    return label


def model_choices() -> list[str]:
    return [model_menu_label(model_id, label, hint) for model_id, label, hint in MODELS]


def model_id_from_label(menu_label: str) -> str:
    for model_id, label, hint in MODELS:
        if menu_label == model_menu_label(model_id, label, hint):
            return model_id
    return DEFAULT_MODEL


def model_menu_value(model_id: str) -> str:
    for item_id, label, hint in MODELS:
        if item_id == model_id:
            return model_menu_label(item_id, label, hint)
    return model_choices()[1]


def model_short_label(model_id: str) -> str:
    for item_id, label, _hint in MODELS:
        if item_id == model_id:
            return label
    return model_id


def model_download_size(model_id: str) -> str:
    return MODEL_DOWNLOAD_SIZE.get(model_id, "")
