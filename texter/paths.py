"""Locations for settings, models, and bundled files."""

from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path

from texter import __version__

log = logging.getLogger("texter")

DEFAULT_SETTINGS = {
    "language": "auto",
    "model": "medium",
    "vad": True,
    "timestamps": False,
    "format": "txt",
}


def app_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home()))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path.home() / ".local" / "share"
    path = base / "Texter"
    path.mkdir(parents=True, exist_ok=True)
    return path


def models_dir() -> Path:
    path = app_dir() / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path


def configure_runtime() -> None:
    os.environ.setdefault("HF_HOME", str(app_dir() / "huggingface"))
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")


def setup_logging() -> None:
    configure_runtime()
    log_path = app_dir() / "texter.log"
    logging.basicConfig(
        filename=log_path,
        level=logging.INFO,
        encoding="utf-8",
        format="%(asctime)s %(levelname)s %(message)s",
    )
    log.info("Texter %s", __version__)


def resource_path(*parts: str) -> Path:
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS"))
    else:
        base = Path(__file__).resolve().parent.parent
    return base.joinpath(*parts)


def load_settings() -> dict:
    path = app_dir() / "settings.json"
    settings = dict(DEFAULT_SETTINGS)
    if not path.exists():
        return settings
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return settings
    if isinstance(stored, dict):
        for key in settings:
            if key in stored:
                settings[key] = stored[key]
    return settings


def save_settings(settings: dict) -> None:
    path = app_dir() / "settings.json"
    payload = {key: settings.get(key, default) for key, default in DEFAULT_SETTINGS.items()}
    try:
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        log.exception("could not save settings")
