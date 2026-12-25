"""Right-click menu inside the editor text: undo/redo, cut/copy/paste/delete,
select all, find, go to line, indent. Installed by EditorTab."""
import tkinter as tk

from .paths import IS_MAC

RIGHT_CLICK = ("<Button-2>", "<Control-Button-1>") if IS_MAC else ("<Button-3>",)
MOD = "Cmd" if IS_MAC else "Ctrl"


def install(tab):
    for seq in RIGHT_CLICK:
        tab.text.bind(seq, lambda e: show(tab, e))


def _has_sel(t):
    return bool(t.tag_ranges("sel"))


def _clipboard(t):
    try:
        return t.clipboard_get()
    except tk.TclError:
        return ""


def _delete(t):
    if _has_sel(t):
        t.edit_separator()
        t.delete("sel.first", "sel.last")
        t.edit_separator()


def show(tab, event):
    t, app = tab.text, tab.app
    # Clicking outside the selection moves the cursor there (like other editors);
    # clicking inside keeps the selection so Copy/Cut act on it.
    at = t.index("@%d,%d" % (event.x, event.y))
    if not (_has_sel(t) and t.compare("sel.first", "<=", at) and t.compare(at, "<", "sel.last")):
        t.tag_remove("sel", "1.0", "end")
        t.mark_set("insert", at)
    t.focus_set()
    sel = "normal" if _has_sel(t) else "disabled"
    paste = "normal" if _clipboard(t) else "disabled"
    m = tk.Menu(t, tearoff=0)
    m.add_command(label="Undo", accelerator=MOD + "+Z", command=app.undo)
    m.add_command(label="Redo", accelerator=MOD + ("+Shift+Z" if IS_MAC else "+Y"),
                  command=app.redo)
    m.add_separator()
    m.add_command(label="Cut", accelerator=MOD + "+X", state=sel,
                  command=lambda: t.event_generate("<<Cut>>"))
    m.add_command(label="Copy", accelerator=MOD + "+C", state=sel,
                  command=lambda: t.event_generate("<<Copy>>"))
    m.add_command(label="Paste", accelerator=MOD + "+V", state=paste,
                  command=lambda: t.event_generate("<<Paste>>"))
    m.add_command(label="Delete", accelerator="Del", state=sel, command=lambda: _delete(t))
    m.add_separator()
    m.add_command(label="Select All", accelerator=MOD + "+A", command=app.select_all)
    m.add_separator()
    m.add_command(label="Find / Replace…", accelerator=MOD + "+F",
                  command=lambda: app.show_find(False))
    m.add_command(label="Go to Line…", accelerator=MOD + "+G", command=app.goto_line)
    m.add_separator()
    m.add_command(label="Indent", accelerator=MOD + "+]", command=app.indent)
    m.add_command(label="Unindent", accelerator=MOD + "+[", command=app.dedent)
    try:
        m.tk_popup(event.x_root, event.y_root)
    finally:
        m.grab_release()
    return "break"
