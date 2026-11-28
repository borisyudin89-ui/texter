"""Desktop window: drop audio, edit the transcript, copy it, save it under a chosen name."""

from __future__ import annotations

import logging
import math
import sys
import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from texter import APP_NAME, __version__
from texter.audio import ConversionCancelled, convert_to_wav, probe_duration
from texter.engine import RecognitionCancelled, Transcript, Transcriber, human_error
from texter.formatting import format_plain
from texter.languages import LANGUAGES, language_code, language_label, language_name
from texter.models import model_choices, model_id_from_label, model_menu_value, model_short_label
from texter.paper import (
    BUTTON,
    BUTTON_HOVER,
    BUTTON_TEXT,
    GRAPHITE,
    LINE,
    MUTED,
    NotebookEditor,
    RAISED,
    TEXT,
    ui_family,
)
from texter.paths import load_settings, resource_path, save_settings
from texter.save import FORMATS, SaveResult, destination, perform_save

log = logging.getLogger("texter")


def running_fraction(elapsed: float, expected: float, real: float) -> float:
    """Smooth 0..0.96 curve for a job of the given expected length.

    Real chunk progress can only pull the value forward. It never sits at one
    number for the whole recording and never reaches 100 before the job ends.
    """
    expected = max(float(expected), 0.4)
    elapsed = max(float(elapsed), 0.0)
    curve = 1 - math.exp(-2.6 * elapsed / expected)
    blended = max(curve, max(0.0, min(1.0, real)))
    return min(0.96, blended)

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
except Exception:  # pragma: no cover - optional at runtime
    DND_FILES = None
    TkinterDnD = None


FILE_TYPES = [
    ("Аудио и видео", "*.mp3 *.wav *.m4a *.aac *.ogg *.opus *.flac *.wma *.aiff *.aif *.mp4 *.mkv *.webm *.mov *.avi *.mpeg *.mpg"),
    ("Все файлы", "*.*"),
]

SAVE_TYPES = (
    ("txt", "Текст", "*.txt"),
    ("srt", "Субтитры SRT", "*.srt"),
    ("md", "Markdown", "*.md"),
)


def save_filetypes(preferred: str) -> list[tuple[str, str]]:
    ordered = [item for item in SAVE_TYPES if item[0] == preferred]
    ordered += [item for item in SAVE_TYPES if item[0] != preferred]
    types = [(label, pattern) for _fmt, label, pattern in ordered]
    types.append(("Все файлы", "*.*"))
    return types


def _font(size: int, weight: str = "normal") -> ctk.CTkFont:
    return ctk.CTkFont(family=ui_family(), size=size, weight=weight)


class _ClearMark(tk.Canvas):
    """Cross centered on its own square, so it sits in the middle of the drop zone."""

    def __init__(self, master, command) -> None:
        self._size = 32
        super().__init__(
            master,
            width=self._size,
            height=self._size,
            bg=RAISED,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self._command = command
        self._paint(MUTED)
        self.bind("<Enter>", lambda _event: self._paint(TEXT))
        self.bind("<Leave>", lambda _event: self._paint(MUTED))
        self.bind("<Button-1>", self._clicked)

    def _paint(self, color: str) -> None:
        self.delete("mark")
        center = self._size / 2
        arm = 6.5
        self.create_line(
            center - arm,
            center - arm,
            center + arm,
            center + arm,
            fill=color,
            width=1.6,
            capstyle="round",
            tags="mark",
        )
        self.create_line(
            center + arm,
            center - arm,
            center - arm,
            center + arm,
            fill=color,
            width=1.6,
            capstyle="round",
            tags="mark",
        )

    def _clicked(self, _event) -> None:
        self._command()


def _raise_menu_text(menu: ctk.CTkOptionMenu, pixels: int = 2) -> None:
    menu._text_label.grid_configure(pady=(0, pixels * 2))


def _action_button(parent, text: str, command) -> ctk.CTkButton:
    return ctk.CTkButton(
        parent,
        text=text,
        width=168,
        height=40,
        font=_font(13),
        fg_color=BUTTON,
        hover_color=BUTTON_HOVER,
        text_color=BUTTON_TEXT,
        corner_radius=8,
        command=command,
    )


def ask_choice(parent: ctk.CTk, title: str, message: str, options: list[tuple[str, str]]) -> str | None:
    dialog = ctk.CTkToplevel(parent)
    dialog.title(title)
    dialog.resizable(False, False)
    dialog.configure(fg_color=GRAPHITE)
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

    row = ctk.CTkFrame(dialog, fg_color=GRAPHITE)
    row.pack(padx=16, pady=(0, 18))
    for label, value in options:
        _action_button(row, label, lambda chosen=value: _close_choice(dialog, result, chosen)).pack(side="left", padx=6)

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
    def __init__(self, preload: bool = True) -> None:
        ctk.CTk.__init__(self)
        if TkinterDnD is not None:
            self.TkdndVersion = TkinterDnD._require(self)
        self.title(APP_NAME)
        self.geometry("740x560")
        self.minsize(680, 480)
        self.configure(fg_color=GRAPHITE)
        self._preload = preload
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
        if sys.platform == "darwin":
            self._install_edit_menu()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<Control-o>", self._browse_event)
        self.bind("<Command-o>", self._browse_event)
        if self._preload:
            self.after(120, self._preload_selected)

    def _install_edit_menu(self) -> None:
        bar = tk.Menu(self)
        edit = tk.Menu(bar, name="edit", tearoff=0)
        bar.add_cascade(label="Правка", menu=edit)
        edit.add_command(label="Вырезать", command=lambda: self.output.perform("cut"))
        edit.add_command(label="Копировать", command=lambda: self.output.perform("copy"))
        edit.add_command(label="Вставить", command=lambda: self.output.perform("paste"))
        edit.add_command(label="Выделить всё", command=lambda: self.output.perform("select"))
        self.tk.call(self._w, "configure", "-menu", bar)

    def _menu(self, parent, values: list[str], width: int, command) -> ctk.CTkOptionMenu:
        return ctk.CTkOptionMenu(
            parent,
            values=values,
            width=width,
            height=36,
            font=_font(13),
            fg_color=RAISED,
            button_color=RAISED,
            button_hover_color=LINE,
            dropdown_fg_color=GRAPHITE,
            dropdown_hover_color=RAISED,
            dropdown_text_color=TEXT,
            text_color=TEXT,
            corner_radius=10,
            command=command,
        )

    def _build(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)
        side = 24

        header = ctk.CTkFrame(self, fg_color=GRAPHITE)
        header.grid(row=0, column=0, sticky="ew", padx=side, pady=(18, 0))
        ctk.CTkLabel(header, text=APP_NAME, font=_font(18), text_color=TEXT).pack()
        ctk.CTkLabel(header, text="Речь в текст", font=_font(12), text_color=MUTED).pack(pady=(2, 0))

        self.drop_zone = ctk.CTkFrame(
            self,
            fg_color=RAISED,
            border_color=LINE,
            border_width=1,
            corner_radius=12,
            height=96,
        )
        self.drop_zone.grid(row=1, column=0, sticky="ew", padx=side, pady=(16, 0))
        self.drop_zone.grid_propagate(False)
        self.drop_title = ctk.CTkLabel(
            self.drop_zone,
            text="Перетащите аудио или видео",
            font=_font(15),
            text_color=TEXT,
        )
        self.drop_title.place(relx=0.5, rely=0.38, anchor="center")
        self.drop_hint = ctk.CTkLabel(
            self.drop_zone,
            text="или нажмите, чтобы выбрать файл",
            font=_font(12),
            text_color=MUTED,
        )
        self.drop_hint.place(relx=0.5, rely=0.66, anchor="center")
        self.clear_button = _ClearMark(self.drop_zone, self.clear_file)
        for widget in (self.drop_zone, self.drop_title, self.drop_hint):
            widget.bind("<Button-1>", lambda _event: self.browse())

        options = ctk.CTkFrame(self, fg_color=GRAPHITE)
        options.grid(row=2, column=0, sticky="ew", padx=side, pady=(14, 0))
        option_row = ctk.CTkFrame(options, fg_color=GRAPHITE)
        option_row.pack()
        ctk.CTkLabel(option_row, text="Язык", width=78, anchor="e", font=_font(12), text_color=MUTED).pack(side="left", padx=(0, 8))
        self.language_menu = self._menu(
            option_row,
            [label for _code, label in LANGUAGES],
            140,
            lambda _value: self._persist(),
        )
        self.language_menu.set(language_label(str(self.settings["language"])))
        self.language_menu.pack(side="left")
        ctk.CTkLabel(option_row, text="Качество", width=78, anchor="e", font=_font(12), text_color=MUTED).pack(side="left", padx=(28, 8))
        self.model_menu = self._menu(option_row, model_choices(), 140, self._on_model_picked)
        self.model_menu.set(model_menu_value(str(self.settings["model"])))
        self.model_menu.pack(side="left")
        _raise_menu_text(self.language_menu)
        _raise_menu_text(self.model_menu)

        self.output = NotebookEditor(self)
        self.output.grid(row=3, column=0, sticky="nsew", padx=side, pady=(14, 0))
        self.output.bind("<Control-s>", self._save_event)
        self.output.bind("<Command-s>", self._save_event)
        self.output.bind("<Control-Shift-C>", self._copy_event)
        self.output.bind("<Command-Shift-C>", self._copy_event)

        actions = ctk.CTkFrame(self, fg_color=GRAPHITE)
        actions.grid(row=4, column=0, sticky="ew", padx=side, pady=(14, 0))
        button_row = ctk.CTkFrame(actions, fg_color=GRAPHITE)
        button_row.pack()
        self.recognize_button = _action_button(button_row, "Распознать", self.recognize)
        self.copy_button = _action_button(button_row, "Копировать", self.copy_all)
        self.save_button = _action_button(button_row, "Сохранить как", self.save_as)
        for button in (self.recognize_button, self.copy_button, self.save_button):
            button.pack(side="left", padx=6)

        self.progress = ctk.CTkProgressBar(
            self,
            height=3,
            progress_color=BUTTON,
            fg_color=LINE,
            corner_radius=2,
        )
        self.progress.grid(row=5, column=0, sticky="ew", padx=side, pady=(14, 0))
        self.progress.set(0)

        self.status_label = ctk.CTkLabel(
            self,
            text="Готовлю модель…",
            font=_font(12),
            text_color=MUTED,
            anchor="center",
        )
        self.status_label.grid(row=6, column=0, sticky="ew", padx=side, pady=(8, 16))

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
            self.drop_zone.dnd_bind("<<DragEnter>>", lambda _event: self.drop_zone.configure(border_color=BUTTON))
            self.drop_zone.dnd_bind("<<DragLeave>>", lambda _event: self.drop_zone.configure(border_color=LINE))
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
        self.drop_zone.configure(border_color=LINE)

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
        self.clear_button.place(relx=1, rely=0.5, anchor="e", x=-14)
        self.set_status(path.name)
        threading.Thread(target=self._probe, args=(path,), daemon=True).start()

    def _probe(self, path: Path) -> None:
        duration = probe_duration(path)

        def apply() -> None:
            if self.audio_path != path or duration is None:
                return
            self.drop_hint.configure(text=f"{_clock_long(duration)}  ·  нажмите «Распознать» или выберите другой файл")

        self._post(apply)

    def clear_file(self) -> None:
        if self._busy:
            self.set_status("Сначала дождитесь окончания или нажмите «Отмена».")
            return
        if self.audio_path is None:
            return
        self.audio_path = None
        self.drop_title.configure(text="Перетащите аудио или видео")
        self.drop_hint.configure(text="или нажмите, чтобы выбрать файл")
        self.clear_button.place_forget()
        self.set_status("Файл убран из зоны.")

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
        self.recognize_button.configure(text="Отмена", state="normal")
        self.progress.set(0)
        model_name = model_id_from_label(self.model_menu.get())
        self._begin_progress("Конвертирую")
        if not self.transcriber.is_ready(model_name):
            self.set_status(f"Конвертирую… 0%. Модель «{model_short_label(model_name)}» ещё готовится.")
        audio = self.audio_path
        language = language_code(self.language_menu.get())
        self._worker = threading.Thread(
            target=self._run_job,
            args=(audio, language, model_name),
            daemon=True,
        )
        self._worker.start()

    def _run_job(self, audio: Path, language: str, model_name: str) -> None:
        wav_path: Path | None = None
        try:
            handle = tempfile.NamedTemporaryFile(suffix=".wav", prefix="texter-", delete=False)
            handle.close()
            wav_path = Path(handle.name)
            def on_convert(fraction: float) -> None:
                self._post(lambda value=fraction: self._note_convert(value))

            convert_to_wav(audio, wav_path, self._cancel, on_convert)

            def on_progress(fraction: float, segments) -> None:
                preview = None if segments is None else format_plain(segments)
                self._post(lambda value=fraction, text=preview: self._note_recognize(value, text))

            def on_work(seconds: float) -> None:
                self._post(lambda value=seconds: self._note_work(value))

            def on_status(text: str) -> None:
                self._post(lambda value=text: self.set_status(value))

            def on_download(fraction: float) -> None:
                self._post(lambda value=fraction: self._show_download(value))

            transcript = self.transcriber.transcribe(
                wav_path,
                language=language,
                model_name=model_name,
                cancel=self._cancel,
                on_progress=on_progress,
                on_status=on_status,
                on_download=on_download,
                on_work=on_work,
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

    def _show_download(self, fraction: float) -> None:
        self.progress.set(max(0.0, min(0.99, fraction)))
        percent = int(fraction * 100)
        self.set_status(f"Скачиваю модель… {percent}%. Окно не закрывайте.")

    def _begin_progress(self, title: str) -> None:
        self._prog_live = True
        self._prog_title = title
        self._prog_shown = 0.0
        self._prog_convert = 0.0
        self._prog_real = 0.0
        self._prog_work = 0.0
        self._prog_t0 = None
        self._prog_pace = float(self.settings.get("pace", 3.0) or 3.0)
        self._progress_tick()

    def _end_progress(self) -> None:
        self._prog_live = False

    def _note_convert(self, fraction: float) -> None:
        self._prog_title = "Конвертирую"
        self._prog_convert = max(self._prog_convert, max(0.0, min(1.0, fraction)))

    def _note_work(self, seconds: float) -> None:
        self._prog_title = "Распознаю"
        self._prog_work = max(0.0, seconds)
        if self._prog_t0 is None:
            self._prog_t0 = time.monotonic()

    def _note_recognize(self, fraction: float, preview: str | None) -> None:
        self._prog_title = "Распознаю"
        if self._prog_t0 is None:
            self._prog_t0 = time.monotonic()
        self._prog_real = max(self._prog_real, max(0.0, min(1.0, fraction)))
        if preview is not None:
            self._set_field(preview, editable=False)
        if self._prog_real > 0.05 and self._prog_work > 0 and self._prog_t0 is not None:
            elapsed = time.monotonic() - self._prog_t0
            if elapsed > 0.4:
                self._prog_pace = max(0.4, (self._prog_real * self._prog_work) / elapsed)

    def _progress_target(self) -> float:
        if self._prog_title == "Конвертирую" or self._prog_t0 is None:
            return min(0.04, self._prog_convert * 0.04)
        elapsed = time.monotonic() - self._prog_t0
        expected = max(self._prog_work, 1.0) / max(self._prog_pace, 0.4)
        done = running_fraction(elapsed, expected, self._prog_real)
        return min(0.97, 0.04 + 0.93 * done)

    def _progress_tick(self) -> None:
        if not getattr(self, "_prog_live", False):
            return
        target = self._progress_target()
        if target > self._prog_shown:
            self._prog_shown = min(target, self._prog_shown + 0.01)
        self.progress.set(self._prog_shown)
        self.set_status(f"{self._prog_title}… {int(self._prog_shown * 100)}%")
        self.after(100, self._progress_tick)

    def _remember_pace(self) -> None:
        if self._prog_t0 is None or self._prog_work <= 1:
            return
        elapsed = time.monotonic() - self._prog_t0
        if elapsed <= 0.5:
            return
        pace = self._prog_work / elapsed
        if 0.3 <= pace <= 40:
            self.settings["pace"] = round(pace, 2)
            self._persist()

    def _finish(self, transcript: Transcript) -> None:
        self._remember_pace()
        self._end_progress()
        self.segments = list(transcript.segments)
        text = format_plain(self.segments)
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
        self._remember_pace()
        self._end_progress()
        self.segments = list(segments)
        text = format_plain(self.segments)
        self.generated_text = text
        self._backup = None
        self._set_field(text, editable=True)
        if text.strip():
            self.set_status("Остановлено. В поле — уже распознанный текст, его можно править.")
        else:
            self.set_status("Остановлено.")

    def _fail(self, message: str) -> None:
        self._end_progress()
        if self._backup is not None:
            field, generated, segments = self._backup
            self.generated_text = generated
            self.segments = segments
            self._set_field(field, editable=True)
            self._backup = None
        self.progress.set(0)
        self.set_status(message)

    def _job_done(self) -> None:
        self._end_progress()
        self._busy = False
        self.output.configure(state="normal")
        self.copy_button.configure(state="normal")
        self.save_button.configure(state="normal")
        self.recognize_button.configure(text="Распознать", state="normal")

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
        if not self.field_text().strip():
            self.set_status("Нечего сохранять.")
            return
        fmt = str(self.settings.get("format", "txt")).lower()
        if fmt not in FORMATS:
            fmt = "txt"
        if self.audio_path is not None:
            suggested = destination(self.audio_path, fmt)
            initial_dir = suggested.parent
            initial_file = suggested.name
        else:
            initial_dir = Path.home()
            initial_file = f"текст.{fmt}"
        chosen = filedialog.asksaveasfilename(
            title="Сохранить как",
            initialdir=str(initial_dir),
            initialfile=initial_file,
            defaultextension=f".{fmt}",
            filetypes=save_filetypes(fmt),
        )
        if not chosen:
            self.set_status("Сохранение отменено.")
            return
        try:
            result = perform_save(
                Path(chosen),
                self.field_text(),
                self.generated_text,
                self.segments,
            )
        except OSError as exc:
            log.exception("save failed")
            self.set_status(f"Не удалось записать файл: {exc}")
            return
        if result.path is not None:
            suffix = result.path.suffix.lower().lstrip(".")
            if suffix in FORMATS:
                self.settings["format"] = suffix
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

    def _on_model_picked(self, _value: str) -> None:
        self._persist()
        if not self._busy:
            self._preload_selected()

    def _preload_selected(self) -> None:
        model_name = model_id_from_label(self.model_menu.get())
        if self.transcriber.is_ready(model_name):
            self._note_model(f"Модель «{model_short_label(model_name)}» готова.")
            return
        self.transcriber.preload(
            model_name,
            on_status=lambda text: self._post(lambda value=text: self._note_model(value)),
            on_download=lambda fraction: self._post(lambda value=fraction: self._show_download(value)),
        )

    def _note_model(self, text: str) -> None:
        if self._busy:
            return
        self.set_status(text)

    def set_status(self, text: str) -> None:
        self.status_label.configure(text=text)

    def _persist(self) -> None:
        save_settings(
            {
                "language": language_code(self.language_menu.get()),
                "model": model_id_from_label(self.model_menu.get()),
                "format": str(self.settings.get("format", "txt")),
                "pace": float(self.settings.get("pace", 3.0) or 3.0),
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
    app = TexterApp(preload="--check" not in argv)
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
