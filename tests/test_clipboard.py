import tkinter as tk

from texter.paper import NotebookEditor, clipboard_action


def test_russian_layout_uses_the_physical_c_and_v_keys():
    assert clipboard_action("win32", 67) == "copy"
    assert clipboard_action("win32", 86) == "paste"
    assert clipboard_action("darwin", 8) == "copy"
    assert clipboard_action("darwin", 9) == "paste"
    assert clipboard_action("win32", 83) is None


def test_selection_copies_and_pastes_inside_the_field():
    root = tk.Tk()
    root.withdraw()
    try:
        editor = NotebookEditor(root)
        editor.insert("1.0", "привет мир")
        editor.text.tag_add("sel", "1.0", "1.6")
        editor.perform("copy")
        editor.perform("select")
        editor.perform("paste")
        assert editor.get("1.0", "end-1c") == "привет"
    finally:
        root.destroy()
