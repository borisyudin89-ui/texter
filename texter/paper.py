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
