"""Editing conveniences: auto-indent, tab/shift-tab, smart backspace, paste,
move line(s) up/down."""
import re
import tkinter as tk

from .paths import IS_LINUX

_OPENERS = (":", "{", "[", "(")


def install(tab):
    t = tab.text
    t.bind("<Return>", lambda e: on_return(tab))
    t.bind("<KP_Enter>", lambda e: on_return(tab))
    t.bind("<Tab>", lambda e: on_tab(tab))
    t.bind("<Shift-Tab>", lambda e: dedent_lines(tab))
    if IS_LINUX:
        t.bind("<ISO_Left_Tab>", lambda e: dedent_lines(tab))
    t.bind("<BackSpace>", lambda e: on_backspace(tab))
    t.bind("<<Paste>>", lambda e: paste(t))


def move_lines(tab, delta):
    """Move the current line (or every line touched by the selection) up or
    down by one, keeping the cursor and selection on the moved text. One undo step."""
    t = tab.text
    a, b = _line_range(t)
    last = int(t.index("end-1c").split(".")[0])
    if (delta < 0 and a <= 1) or (delta > 0 and b >= last):
        return "break"
    ins = t.index("insert")
    rng = t.tag_ranges("sel")
    sel = (str(rng[0]), str(rng[1])) if rng else None

    def shift(idx):
        line, col = idx.split(".")
        return "%d.%s" % (int(line) + delta, col)
    auto = t.cget("autoseparators")
    t.configure(autoseparators=False)
    t.edit_separator()
    try:
        block = t.get("%d.0" % a, "%d.end" % b)
        if delta < 0:
            other = t.get("%d.0" % (a - 1), "%d.end" % (a - 1))
            t.delete("%d.0" % (a - 1), "%d.end" % b)
            t.insert("%d.0" % (a - 1), block + "\n" + other)
        else:
            other = t.get("%d.0" % (b + 1), "%d.end" % (b + 1))
            t.delete("%d.0" % a, "%d.end" % (b + 1))
            t.insert("%d.0" % a, other + "\n" + block)
        t.mark_set("insert", shift(ins))
        t.tag_remove("sel", "1.0", "end")
        if sel:
            t.tag_add("sel", shift(sel[0]), shift(sel[1]))
    finally:
        t.edit_separator()
        t.configure(autoseparators=auto)
    t.see("insert")
    return "break"


def unit(tab):
    s = tab.app.settings
    return " " * s["tab_size"] if s["use_spaces"] else "\t"


def _delete_selection(t):
    try:
        t.delete("sel.first", "sel.last")
        return True
    except tk.TclError:
        return False


def on_return(tab):
    t = tab.text
    _delete_selection(t)
    line = t.get("insert linestart", "insert")
    indent = re.match(r"[ \t]*", line).group(0)
    if line.rstrip().endswith(_OPENERS):
        indent += unit(tab)
    t.insert("insert", "\n" + indent)
    t.see("insert")
    return "break"


def _line_range(t):
    try:
        a = int(t.index("sel.first").split(".")[0])
        last = t.index("sel.last")
        b = int(last.split(".")[0])
        if last.endswith(".0") and b > a:
            b -= 1
    except tk.TclError:
        a = b = int(t.index("insert").split(".")[0])
    return a, b


def on_tab(tab):
    t = tab.text
    try:
        first, last = t.index("sel.first"), t.index("sel.last")
    except tk.TclError:
        first = last = None
    if first and first.split(".")[0] != last.split(".")[0]:
        return indent_lines(tab)
    _delete_selection(t)
    u = unit(tab)
    if u == "\t":
        t.insert("insert", "\t")
    else:
        col = int(t.index("insert").split(".")[1])
        t.insert("insert", " " * (len(u) - col % len(u)))
    t.see("insert")
    return "break"


def indent_lines(tab):
    t = tab.text
    a, b = _line_range(t)
    u = unit(tab)
    t.edit_separator()
    for ln in range(a, b + 1):
        if t.get("%d.0" % ln, "%d.end" % ln).strip():
            t.insert("%d.0" % ln, u)
    t.edit_separator()
    t.tag_remove("sel", "1.0", "end")
    t.tag_add("sel", "%d.0" % a, "%d.end" % b)
    return "break"


def dedent_lines(tab):
    t = tab.text
    a, b = _line_range(t)
    size = tab.app.settings["tab_size"]
    t.edit_separator()
    for ln in range(a, b + 1):
        text = t.get("%d.0" % ln, "%d.end" % ln)
        if text.startswith("\t"):
            n = 1
        else:
            n = min(size, len(text) - len(text.lstrip(" ")))
        if n:
            t.delete("%d.0" % ln, "%d.%d" % (ln, n))
    t.edit_separator()
    if a != b:
        t.tag_remove("sel", "1.0", "end")
        t.tag_add("sel", "%d.0" % a, "%d.end" % b)
    return "break"


def on_backspace(tab):
    t = tab.text
    if t.tag_ranges("sel") or not tab.app.settings["use_spaces"]:
        return None
    before = t.get("insert linestart", "insert")
    if before and not before.strip(" "):
        size = tab.app.settings["tab_size"]
        n = len(before) % size or size
        t.delete("insert-%dc" % n, "insert")
        return "break"
    return None


def paste(t):
    try:
        data = t.clipboard_get()
    except tk.TclError:
        return "break"
    t.edit_separator()
    _delete_selection(t)
    t.insert("insert", data)
    t.edit_separator()
    t.see("insert")
    return "break"
