"""Desktop window: drop audio, edit the transcript, copy it, save it beside the audio."""

from __future__ import annotations

import logging
import sys
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from texter import __version__
from texter.audio import ConversionCancelled, convert_to_wav, probe_duration
from texter.engine import RecognitionCancelled, Transcript, Transcriber, human_error
from texter.formatting import format_plain
from texter.languages import LANGUAGES, language_code, language_label, language_name
from texter.models import model_choices, model_id_from_label, model_menu_value, model_short_label
from texter.paths import load_settings, resource_path, save_settings
from texter.save import FORMATS, SaveResult, destination, perform_save

log = logging.getLogger("texter")

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
except Exception:  # pragma: no cover - optional at runtime
    DND_FILES = None
    TkinterDnD = None

BG = "#16181d"
CARD = "#22262f"
BORDER = "#3a4150"
TEXT = "#f4f6f8"
MUTED = "#9aa3b2"
ACCENT = "#4c8dff"
ACCENT_HOVER = "#3a74e0"
SAVE = "#12352a"
SAVE_HOVER = "#1a4a38"
SAVE_BORDER = "#3ddc97"

FILE_TYPES = [
    ("Аудио и видео", "*.mp3 *.wav *.m4a *.aac *.ogg *.opus *.flac *.wma *.aiff *.aif *.mp4 *.mkv *.webm *.mov *.avi *.mpeg *.mpg"),
    ("Все файлы", "*.*"),
]


def _font(size: int, weight: str = "normal") -> ctk.CTkFont:
    if sys.platform == "win32":
        family = "Segoe UI"
    elif sys.platform == "darwin":
        family = "Helvetica Neue"
    else:
        family = "DejaVu Sans"
    return ctk.CTkFont(family=family, size=size, weight=weight)


def ask_choice(parent: ctk.CTk, title: str, message: str, options: list[tuple[str, str]]) -> str | None:
    dialog = ctk.CTkToplevel(parent)
    dialog.title(title)
    dialog.resizable(False, False)
    dialog.configure(fg_color=BG)
    dialog.transient(parent)
    result = {"value": None}

    ctk.CTkLabel(
        dialog,
        text=message,
        justify="left",
        anchor="w",
        wraplength=460,
        font=_font(14),
        text_color=TEXT,
    ).pack(padx=22, pady=(20, 14), anchor="w")

    row = ctk.CTkFrame(dialog, fg_color="transparent")
    row.pack(padx=16, pady=(0, 18))
    for label, value in options:
        filled = value not in ("cancel",)
        ctk.CTkButton(
            row,
            text=label,
            width=150,
            height=36,
            font=_font(13, "bold" if value == options[0][1] else "normal"),
            fg_color=ACCENT if filled and value == options[0][1] else CARD,
            hover_color=ACCENT_HOVER if value == options[0][1] else BORDER,
            border_width=0 if value == options[0][1] else 1,
            border_color=BORDER,
            command=lambda chosen=value: _close_choice(dialog, result, chosen),
        ).pack(side="left", padx=6)

    dialog.protocol("WM_DELETE_WINDOW", lambda: _close_choice(dialog, result, None))
    dialog.bind("<Escape>", lambda _event: _close_choice(dialog, result, None))
    dialog.update_idletasks()
    width = max(dialog.winfo_width(), 520)
    height = dialog.winfo_height()
    x = parent.winfo_rootx() + max(0, (parent.winfo_width() - width) // 2)
    y = parent.winfo_rooty() + max(0, (parent.winfo_height() - height) // 2)
    dialog.geometry(f"{width}x{height}+{x}+{y}")
    dialog.grab_set()
    dialog.lift()
    dialog.focus_force()
    parent.wait_window(dialog)
    return result["value"]


def _close_choice(dialog: ctk.CTkToplevel, result: dict, value: str | None) -> None:
    result["value"] = value
    dialog.destroy()


def _bases() -> tuple[type, ...]:
    if TkinterDnD is None:
        return (ctk.CTk,)
    return (ctk.CTk, TkinterDnD.DnDWrapper)


class TexterApp(*_bases()):
    def __init__(self) -> None:
        ctk.CTk.__init__(self)
        if TkinterDnD is not None:
            self.TkdndVersion = TkinterDnD._require(self)
        self.title("Texter")
        self.geometry("1000x760")
        self.minsize(840, 620)
        self.configure(fg_color=BG)
        self.settings = load_settings()
        self.audio_path: Path | None = None
        self.segments = []
        self.generated_text = ""
        self._backup: tuple[str, str, list] | None = None
        self._cancel = threading.Event()
        self._worker: threading.Thread | None = None
        self._busy = False
        self.transcriber = Transcriber()
        self._build()
        self._apply_window_icon()
        self._enable_drop()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<Control-o>", self._browse_event)
        self.bind("<Command-o>", self._browse_event)

    def _build(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 8))
        ctk.CTkLabel(header, text="Texter", font=_font(28, "bold"), text_color=TEXT).pack(anchor="w")
        ctk.CTkLabel(
            header,
            text="Речь в текст на этом компьютере. Русский и английский, звук никуда не отправляется.",
            font=_font(14),
            text_color=MUTED,
        ).pack(anchor="w", pady=(2, 0))

        self.drop_zone = ctk.CTkFrame(self, fg_color=CARD, border_color=BORDER, border_width=2, corner_radius=16, height=132)
        self.drop_zone.grid(row=1, column=0, sticky="ew", padx=24, pady=(8, 8))
        self.drop_zone.grid_propagate(False)
        self.drop_zone.grid_columnconfigure(0, weight=1)
        self.drop_title = ctk.CTkLabel(
            self.drop_zone,
            text="Перетащите аудио или видео сюда",
            font=_font(18, "bold"),
            text_color=TEXT,
        )
        self.drop_title.pack(pady=(28, 2))
        self.drop_hint = ctk.CTkLabel(
            self.drop_zone,
            text="или нажмите, чтобы выбрать  ·  MP3, WAV, M4A, FLAC, OGG, MP4 и другие",
            font=_font(13),
            text_color=MUTED,
        )
        self.drop_hint.pack()
        for widget in (self.drop_zone, self.drop_title, self.drop_hint):
            widget.bind("<Button-1>", lambda _event: self.browse())

        options = ctk.CTkFrame(self, fg_color="transparent")
        options.grid(row=2, column=0, sticky="ew", padx=24, pady=(0, 6))
        option_row = ctk.CTkFrame(options, fg_color="transparent")
        option_row.pack(fill="x")
        toggle_row = ctk.CTkFrame(options, fg_color="transparent")
        toggle_row.pack(fill="x", pady=(8, 0))
        ctk.CTkLabel(option_row, text="Язык", font=_font(13), text_color=MUTED).pack(side="left", padx=(0, 8))
        self.language_menu = ctk.CTkOptionMenu(
            option_row,
            values=[label for _code, label in LANGUAGES],
            width=250,
            font=_font(13),
            fg_color=CARD,
            button_color=BORDER,
            button_hover_color=ACCENT,
            dropdown_fg_color=CARD,
            command=lambda _value: self._persist(),
        )
        self.language_menu.set(language_label(str(self.settings["language"])))
        self.language_menu.pack(side="left")

        ctk.CTkLabel(option_row, text="Качество", font=_font(13), text_color=MUTED).pack(side="left", padx=(18, 8))
        self.model_menu = ctk.CTkOptionMenu(
            option_row,
            values=model_choices(),
            width=340,
            font=_font(13),
            fg_color=CARD,
            button_color=BORDER,
            button_hover_color=ACCENT,
            dropdown_fg_color=CARD,
            command=lambda _value: self._persist(),
        )
        self.model_menu.set(model_menu_value(str(self.settings["model"])))
        self.model_menu.pack(side="left")

        self.timestamps = ctk.BooleanVar(value=bool(self.settings["timestamps"]))
        self.vad = ctk.BooleanVar(value=bool(self.settings["vad"]))
        ctk.CTkCheckBox(
            toggle_row,
            text="Таймкоды",
            variable=self.timestamps,
            onvalue=True,
            offvalue=False,
            font=_font(13),
            command=self._on_timestamps,
        ).pack(side="left")
        ctk.CTkCheckBox(
            toggle_row,
            text="Пропускать тишину",
            variable=self.vad,
            onvalue=True,
            offvalue=False,
            font=_font(13),
            command=self._persist,
        ).pack(side="left", padx=(16, 0))

        editor = ctk.CTkFrame(self, fg_color="transparent")
        editor.grid(row=3, column=0, sticky="nsew", padx=24, pady=(4, 4))
        editor.grid_columnconfigure(0, weight=1)
        editor.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(
            editor,
            text="Текст можно править. Копируется и сохраняется то, что сейчас в этом поле.",
            font=_font(13),
            text_color=MUTED,
            anchor="w",
        ).grid(row=0, column=0, sticky="w", pady=(0, 6))
        self.output = ctk.CTkTextbox(
            editor,
            font=_font(16),
            fg_color=CARD,
            text_color=TEXT,
            border_color=BORDER,
            border_width=1,
            corner_radius=12,
            wrap="word",
            undo=True,
        )
        self.output.grid(row=1, column=0, sticky="nsew")
        self.output.bind("<Control-s>", self._save_event)
        self.output.bind("<Command-s>", self._save_event)
        self.output.bind("<Control-Shift-C>", self._copy_event)
        self.output.bind("<Command-Shift-C>", self._copy_event)

        self.target_label = ctk.CTkLabel(
            self,
            text="Файл сохранится в папку исходного аудио.",
            font=_font(13),
            text_color=MUTED,
            anchor="w",
        )
        self.target_label.grid(row=4, column=0, sticky="ew", padx=28, pady=(2, 4))

        actions = ctk.CTkFrame(self, fg_color="transparent")
        actions.grid(row=5, column=0, sticky="ew", padx=24, pady=(4, 4))
        self.recognize_button = ctk.CTkButton(
            actions,
            text="Распознать",
            width=150,
            height=46,
            font=_font(15, "bold"),
            fg_color=CARD,
            hover_color=BORDER,
            border_width=1,
            border_color=BORDER,
            command=self.recognize,
        )
        self.recognize_button.pack(side="left")

        ctk.CTkLabel(actions, text="Формат", font=_font(13), text_color=MUTED).pack(side="left", padx=(18, 8))
        self.format_button = ctk.CTkSegmentedButton(
            actions,
            values=["TXT", "SRT", "MD"],
            font=_font(13, "bold"),
            height=36,
            command=lambda _value: self._on_format(),
        )
        initial_format = str(self.settings["format"]).lower()
        if initial_format not in FORMATS:
            initial_format = "txt"
        self.format_button.set(initial_format.upper())
        self.format_button.pack(side="left")

        self.save_button = ctk.CTkButton(
            actions,
            text="Сохранить как",
            width=190,
            height=46,
            font=_font(16, "bold"),
            fg_color=SAVE,
            hover_color=SAVE_HOVER,
            border_width=2,
            border_color=SAVE_BORDER,
            text_color="#e9fff6",
            command=self.save_as,
        )
        self.save_button.pack(side="right", padx=(10, 0))
        self.copy_button = ctk.CTkButton(
            actions,
            text="Копировать всё",
            width=210,
            height=46,
            font=_font(16, "bold"),
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            command=self.copy_all,
        )
        self.copy_button.pack(side="right")

        self.progress = ctk.CTkProgressBar(self, height=8, progress_color=ACCENT)
        self.progress.grid(row=6, column=0, sticky="ew", padx=24, pady=(8, 0))
        self.progress.set(0)

        self.status_label = ctk.CTkLabel(
            self,
            text="Готово. Выберите запись.",
            font=_font(13),
            text_color=MUTED,
            anchor="w",
        )
        self.status_label.grid(row=7, column=0, sticky="ew", padx=28, pady=(6, 14))

    def _apply_window_icon(self) -> None:
        if sys.platform != "win32":
            return
        icon = resource_path("assets", "icon.ico")
        if icon.exists():
            try:
                self.iconbitmap(str(icon))
            except tk.TclError:
                log.info("window icon was not applied")

    def _enable_drop(self) -> None:
        if DND_FILES is None:
            return
        try:
            for widget in (self, self.drop_zone):
                widget.drop_target_register(DND_FILES)
                widget.dnd_bind("<<Drop>>", self._on_drop)
            self.drop_zone.dnd_bind("<<DragEnter>>", lambda _event: self.drop_zone.configure(border_color=ACCENT))
            self.drop_zone.dnd_bind("<<DragLeave>>", lambda _event: self.drop_zone.configure(border_color=BORDER))
        except Exception:
            log.exception("drag and drop is unavailable")

    def _on_drop(self, event) -> None:
        if self._busy:
            self.set_status("Сначала дождитесь окончания или нажмите «Отмена».")
            return
        try:
            paths = list(self.tk.splitlist(event.data))
        except tk.TclError:
            paths = [event.data]
        files = [Path(item) for item in paths if item]
        if not files:
            return
        if len(files) > 1:
            self.set_status("Беру первый файл.")
        self.select_file(files[0])
        self.drop_zone.configure(border_color=BORDER)

    def browse(self) -> None:
        if self._busy:
            return
        chosen = filedialog.askopenfilename(title="Выберите аудио или видео", filetypes=FILE_TYPES)
        if chosen:
            self.select_file(Path(chosen))

    def select_file(self, path: Path) -> None:
        path = path.expanduser()
        try:
            path = path.resolve()
        except OSError:
            self.set_status("Не удалось открыть этот путь.")
            return
        if path.is_dir():
            self.set_status("Нужен файл, а не папка.")
            return
        if not path.is_file():
            self.set_status("Файл не найден.")
            return
        try:
            size = path.stat().st_size
        except OSError:
            self.set_status("Не удалось прочитать файл.")
            return
        if size <= 0:
            self.set_status("Файл пустой.")
            return
        self.audio_path = path
        self.drop_title.configure(text=path.name)
        self.drop_hint.configure(text="Нажмите «Распознать» или выберите другой файл")
        self._update_target_label()
        self.set_status(f"Выбран файл: {path.name}")
        threading.Thread(target=self._probe, args=(path,), daemon=True).start()

    def _probe(self, path: Path) -> None:
        duration = probe_duration(path)

        def apply() -> None:
            if self.audio_path != path or duration is None:
                return
            self.drop_hint.configure(text=f"{_clock_long(duration)}  ·  нажмите «Распознать» или выберите другой файл")

        self._post(apply)

    def recognize(self) -> None:
        if self._busy:
            self._cancel.set()
            self.recognize_button.configure(text="Останавливаю…", state="disabled")
            self.set_status("Останавливаю…")
            return
        if self.audio_path is None:
            self.set_status("Сначала перетащите аудиофайл.")
            return
        if self._is_edited() and self.field_text().strip():
            choice = ask_choice(
                self,
                "Заменить текст?",
                "В поле есть правки. Новое распознавание заменит этот текст.",
                [("Распознать заново", "go"), ("Отмена", "cancel")],
            )
            if choice != "go":
                return
        self._persist()
        self._backup = (self.field_text(), self.generated_text, list(self.segments))
        self._busy = True
        self._cancel.clear()
        self.output.configure(state="disabled")
        self.copy_button.configure(state="disabled")
        self.save_button.configure(state="disabled")
        self.recognize_button.configure(text="Отмена", fg_color="#6b2b2b", hover_color="#853434")
        self.progress.set(0)
        model_name = model_id_from_label(self.model_menu.get())
        self.set_status(
            f"Конвертирую аудио… Затем модель «{model_short_label(model_name)}». "
            "При первом запуске она скачивается."
        )
        audio = self.audio_path
        language = language_code(self.language_menu.get())
        vad = bool(self.vad.get())
        timestamps = bool(self.timestamps.get())
        self._worker = threading.Thread(
            target=self._run_job,
            args=(audio, language, model_name, vad, timestamps),
            daemon=True,
        )
        self._worker.start()

    def _run_job(self, audio: Path, language: str, model_name: str, vad: bool, timestamps: bool) -> None:
        wav_path: Path | None = None
        try:
            handle = tempfile.NamedTemporaryFile(suffix=".wav", prefix="texter-", delete=False)
            handle.close()
            wav_path = Path(handle.name)
            convert_to_wav(audio, wav_path, self._cancel)
            self._post(lambda: self.set_status(f"Распознаю моделью «{model_short_label(model_name)}»…"))

            def on_progress(fraction: float, segments) -> None:
                preview = format_plain(segments, with_timestamps=timestamps)
                self._post(lambda value=fraction, text=preview: self._show_progress(value, text))

            transcript = self.transcriber.transcribe(
                wav_path,
                language=language,
                model_name=model_name,
                vad=vad,
                cancel=self._cancel,
                on_progress=on_progress,
            )
            self._post(lambda item=transcript: self._finish(item))
        except (RecognitionCancelled, ConversionCancelled) as exc:
            segments = getattr(exc, "segments", [])
            self._post(lambda items=list(segments): self._finish_partial(items))
        except Exception as exc:
            log.exception("recognition failed")
            message = human_error(exc)
            self._post(lambda text=message: self._fail(text))
        finally:
            if wav_path is not None:
                wav_path.unlink(missing_ok=True)
            self._post(self._job_done)

    def _show_progress(self, fraction: float, preview: str) -> None:
        self.progress.set(max(0.0, min(0.99, fraction)))
        self._set_field(preview, editable=False)
        last = preview.strip().splitlines()[-1][:90] if preview.strip() else ""
        percent = int(fraction * 100)
        self.set_status(f"Распознаю… {percent}%  {last}")

    def _finish(self, transcript: Transcript) -> None:
        self.segments = list(transcript.segments)
        text = format_plain(self.segments, with_timestamps=bool(self.timestamps.get()))
        self.generated_text = text
        self._backup = None
        self._set_field(text, editable=True)
        self.progress.set(1)
        if not text.strip():
            self.set_status("Речь не найдена. Проверьте, что в записи есть голос.")
            return
        detected = language_name(transcript.language)
        self.set_status(f"Готово. Язык: {detected} ({transcript.language_probability:.0%}). Текст можно править.")
        self.output.focus_set()

    def _finish_partial(self, segments) -> None:
        self.segments = list(segments)
        text = format_plain(self.segments, with_timestamps=bool(self.timestamps.get()))
        self.generated_text = text
        self._backup = None
        self._set_field(text, editable=True)
        if text.strip():
            self.set_status("Остановлено. В поле — уже распознанный текст, его можно править.")
        else:
            self.set_status("Остановлено.")

    def _fail(self, message: str) -> None:
        if self._backup is not None:
            field, generated, segments = self._backup
            self.generated_text = generated
            self.segments = segments
            self._set_field(field, editable=True)
            self._backup = None
        self.progress.set(0)
        self.set_status(message)

    def _job_done(self) -> None:
        self._busy = False
        self.output.configure(state="normal")
        self.copy_button.configure(state="normal")
        self.save_button.configure(state="normal")
        self.recognize_button.configure(text="Распознать", state="normal", fg_color=CARD, hover_color=BORDER)

    def copy_all(self) -> None:
        text = self.field_text()
        if not text.strip():
            self.set_status("В поле нет текста.")
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        self.update_idletasks()
        self.set_status("Весь текст скопирован в буфер обмена.")

    def save_as(self) -> None:
        if self._busy:
            self.set_status("Дождитесь окончания распознавания.")
            return
        if self.audio_path is None:
            self.set_status("Сначала выберите аудио — текст сохранится в его папке.")
            return
        fmt = self.selected_format()
        try:
            result = perform_save(
                self.audio_path,
                fmt,
                self.field_text(),
                self.generated_text,
                self.segments,
                lambda title, message, options: ask_choice(self, title, message, options),
            )
        except OSError as exc:
            log.exception("save failed")
            self.set_status(f"Не удалось записать файл: {exc}")
            return
        self._report_save(result)

    def _report_save(self, result: SaveResult) -> None:
        if result.empty:
            self.set_status("Нечего сохранять.")
            return
        if result.cancelled or result.path is None:
            self.set_status("Сохранение отменено.")
            return
        self._persist()
        self.set_status(f"Сохранено: {result.path}")

    def field_text(self) -> str:
        return self.output.get("1.0", "end-1c")

    def _is_edited(self) -> bool:
        from texter.save import texts_match

        return not texts_match(self.field_text(), self.generated_text)

    def _set_field(self, text: str, editable: bool) -> None:
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        if text:
            self.output.insert("1.0", text)
        if not editable:
            self.output.configure(state="disabled")

    def selected_format(self) -> str:
        value = self.format_button.get().lower()
        if value not in FORMATS:
            return "txt"
        return value

    def _on_format(self) -> None:
        self._update_target_label()
        self._persist()

    def _on_timestamps(self) -> None:
        self._persist()
        if self._busy or not self.segments or self._is_edited():
            if self.segments and self._is_edited():
                self.set_status("Текст уже изменён, поле не переписываю.")
            return
        text = format_plain(self.segments, with_timestamps=bool(self.timestamps.get()))
        self.generated_text = text
        self._set_field(text, editable=True)

    def _update_target_label(self) -> None:
        if self.audio_path is None:
            self.target_label.configure(text="Файл сохранится в папку исходного аудио.")
            return
        target = destination(self.audio_path, self.selected_format())
        self.target_label.configure(text=f"Сохранится рядом с аудио: {target}")

    def set_status(self, text: str) -> None:
        self.status_label.configure(text=text)

    def _persist(self) -> None:
        save_settings(
            {
                "language": language_code(self.language_menu.get()),
                "model": model_id_from_label(self.model_menu.get()),
                "vad": bool(self.vad.get()),
                "timestamps": bool(self.timestamps.get()),
                "format": self.selected_format(),
            }
        )

    def _post(self, callback) -> None:
        try:
            self.after(0, callback)
        except tk.TclError:
            pass

    def _save_event(self, _event=None):
        self.save_as()
        return "break"

    def _copy_event(self, _event=None):
        self.copy_all()
        return "break"

    def _browse_event(self, _event=None):
        self.browse()
        return "break"

    def _on_close(self) -> None:
        self._cancel.set()
        self._persist()
        self.destroy()


def _clock_long(seconds: float) -> str:
    whole = max(0, int(round(seconds)))
    hours, remainder = divmod(whole, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def run(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"borisyudin.texter.{__version__}")
        except Exception:
            pass
    app = TexterApp()
    if "--check" in argv:
        app.withdraw()
        app.update()
        app.destroy()
        print("ok")
        return 0
    initial = _initial_file(argv)
    if initial is not None:
        app.select_file(initial)
    app.mainloop()
    return 0


def _initial_file(argv: list[str]) -> Path | None:
    for item in argv:
        if item.startswith("-"):
            continue
        path = Path(item)
        if path.exists():
            return path
    return None
