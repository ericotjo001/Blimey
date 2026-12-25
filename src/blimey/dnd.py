"""Drop files/folders from the OS file manager onto Blimey.

Uses the vendored tkdnd extension (src/vendor/tkinterdnd2, native binaries for
Windows/macOS/Linux). If it cannot be loaded (unusual CPU or Tk build), drag
and drop is simply unavailable; everything else keeps working."""
import os

from .log import log

_state = {"ok": None, "cmd": None}


def enable(app):
    """Load tkdnd into the app's Tcl interpreter. Returns True on success."""
    if _state["ok"] is not None:
        return _state["ok"]
    try:
        from tkinterdnd2 import TkinterDnD
        TkinterDnD._require(app.root)
        _state["cmd"] = app.root.register(lambda w, *data: _drop(app, w, data))
        _state["ok"] = True
    except Exception as e:  # missing binary, unsupported platform, Tk 9 mismatch...
        log.info("drag and drop unavailable: %s", e)
        _state["ok"] = False
    return _state["ok"]


def register(widget):
    """Accept dropped files on `widget` and everything inside it (tkdnd walks
    up from the widget under the pointer to the nearest registered parent)."""
    if not _state["ok"]:
        return
    try:
        widget.tk.call("tkdnd::drop_target", "register", widget._w, ("DND_Files",))
        widget.tk.call("bind", widget._w, "<<Drop>>", "%s %%W %%D" % _state["cmd"])
    except Exception as e:
        log.info("drop target registration failed: %s", e)


def _drop(app, wpath, data):
    paths = []
    for item in data:  # tkdnd passes one Tcl list; be lenient about splitting
        try:
            paths.extend(app.root.tk.splitlist(item))
        except Exception:
            paths.append(item)
    try:
        widget = app.root.nametowidget(wpath)
    except Exception:
        widget = None
    pane = app.layout.pane_from_widget(widget) if widget is not None else None
    pane = pane or app.layout.active
    opened = None
    for p in paths:
        if p.startswith("file://"):
            from urllib.parse import unquote, urlparse
            p = unquote(urlparse(p).path)
            if os.name == "nt" and p.startswith("/") and p[2:3] == ":":
                p = p[1:]
        if os.path.isdir(p):
            app.open_folder(p)
        elif os.path.isfile(p):
            opened = app.open_file(p, pane=pane) or opened
    if opened is not None:
        app.focus_tab(opened)
    return "copy"
