"""Graphite window colors and a plain transcript field."""

from __future__ import annotations

import sys
import tkinter as tk

GRAPHITE = "#2e3136"
RAISED = "#3a3e44"
FIELD = "#34383e"
LINE = "#4a4f56"
TEXT = "#e6e4e0"
MUTED = "#9b978f"
BUTTON = "#8fa396"
BUTTON_HOVER = "#a4b5aa"
BUTTON_TEXT = "#1c2420"


def ui_family() -> str:
    if sys.platform == "win32":
        return "Segoe UI"
    if sys.platform == "darwin":
        return "Helvetica Neue"
    return "DejaVu Sans"


# Physical key positions. The letter changes with the Russian layout, the code does not.
_KEY_ACTIONS = {
    "win32": {65: "select", 67: "copy", 86: "paste", 88: "cut", 90: "undo"},
    "darwin": {0: "select", 8: "copy", 9: "paste", 7: "cut", 6: "undo"},
}


def clipboard_action(platform: str, keycode: int) -> str | None:
    return _KEY_ACTIONS.get(platform, _KEY_ACTIONS["win32"]).get(keycode)


class NotebookEditor(tk.Frame):
    """Editable transcript on a flat graphite field."""

    def __init__(self, master) -> None:
        super().__init__(master, bg=GRAPHITE, highlightthickness=1, highlightbackground=LINE, bd=0)
        self.text = tk.Text(
            self,
            font=(ui_family(), 12),
            bg=FIELD,
            fg=TEXT,
            insertbackground=TEXT,
            selectbackground="#5c6570",
            selectforeground=TEXT,
            relief="flat",
            highlightthickness=0,
            bd=0,
            wrap="word",
            undo=True,
            padx=16,
            pady=12,
        )
        self.scroll = tk.Scrollbar(
            self,
            command=self.text.yview,
            width=12,
            troughcolor=GRAPHITE,
            bg=LINE,
            activebackground=MUTED,
            relief="flat",
            bd=0,
        )
        self.text.configure(yscrollcommand=self.scroll.set)
        self.text.pack(side="left", fill="both", expand=True)
        self.scroll.pack(side="right", fill="y")
        self._menu = tk.Menu(self.text, tearoff=0)
        self._menu.add_command(label="Вырезать", command=lambda: self.perform("cut"))
        self._menu.add_command(label="Копировать", command=lambda: self.perform("copy"))
        self._menu.add_command(label="Вставить", command=lambda: self.perform("paste"))
        self._menu.add_command(label="Выделить всё", command=lambda: self.perform("select"))
        self.text.bind("<Control-KeyPress>", self._on_edit_key)
        self.text.bind("<Command-KeyPress>", self._on_edit_key)
        self.text.bind("<Button-3>", self._show_menu)
        self.text.bind("<Control-Button-1>", self._show_menu)

    def _on_edit_key(self, event) -> str | None:
        action = clipboard_action(sys.platform, int(event.keycode))
        if action is None:
            return None
        self.perform(action)
        return "break"

    def _show_menu(self, event) -> str:
        self.text.focus_set()
        try:
            self._menu.tk_popup(event.x_root, event.y_root)
        finally:
            self._menu.grab_release()
        return "break"

    def perform(self, action: str) -> None:
        widget = self.text
        locked = str(widget.cget("state")) == "disabled"
        if action == "copy":
            widget.event_generate("<<Copy>>")
        elif action == "paste" and not locked:
            widget.event_generate("<<Paste>>")
        elif action == "cut" and not locked:
            widget.event_generate("<<Cut>>")
        elif action == "select":
            widget.tag_add("sel", "1.0", "end-1c")
            widget.mark_set("insert", "end-1c")
        elif action == "undo" and not locked:
            try:
                widget.edit_undo()
            except tk.TclError:
                pass

    def bind(self, sequence, func, add=None):  # noqa: A003
        return self.text.bind(sequence, func, add)

    def configure(self, **kwargs):  # noqa: A003
        if "state" in kwargs:
            self.text.configure(state=kwargs["state"])

    def get(self, start, end=None):
        return self.text.get(start, end)

    def delete(self, start, end=None):
        self.text.delete(start, end)

    def insert(self, index, chars):
        self.text.insert(index, chars)

    def focus_set(self):
        self.text.focus_set()
