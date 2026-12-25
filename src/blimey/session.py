"""Save/restore the whole workspace to session.json: layout and sash
positions, every pane's tabs (including untitled ones), detached windows,
and - with hot_exit - unsaved edits."""
import codecs
import os
import tkinter as tk
from pathlib import Path

from . import settings
from .paths import IS_LINUX


def _int_pair(value, default):
    try:
        a, b = (int(x) for x in value)
        return a, b
    except (TypeError, ValueError):
        return default


# ----------------------------------------------------------------- restore
def _restore_tab(app, pane, td):
    if not isinstance(td, dict):
        return None
    path, content = td.get("path"), td.get("content")
    content = content if isinstance(content, str) else None
    tab = None
    first = _docs.get(td.get("doc"))
    if first is not None and first.winfo_exists():   # another view of a document (split view)
        tab = first.clone_into(pane)
        pane.add(tab, select=False)
        tab.restore_view(td.get("cursor"), td.get("top"), td.get("sel"), td.get("xview"))
        pane.set_title(tab)
        return tab
    if isinstance(path, str) and os.path.isfile(path):
        tab = app.open_file(path, pane=pane, focus=False, remember=False)
        if tab is not None and content is not None and content != tab.get_content():
            tab.set_buffer(content)
    elif content is not None or path is None:
        tab = app.new_file(pane, focus=False)
        if content:
            tab.set_buffer(content)
        if isinstance(path, str):  # file vanished but we kept the edits
            tab.path = Path(path)
            tab.highlighter.set_lexer(app.styler.lexer_for(tab.path))
            tab.text.edit_modified(True)
    if tab is not None:
        if content is not None:
            try:
                tab.encoding = codecs.lookup(td.get("encoding")).name
            except (LookupError, TypeError):
                pass
            if td.get("newline") in ("\n", "\r\n", "\r"):
                tab.newline = td["newline"]
        tab.restore_view(td.get("cursor"), td.get("top"), td.get("sel"), td.get("xview"))
        pane.set_title(tab)
        if td.get("doc") is not None:
            _docs[td["doc"]] = tab
    return tab


_docs = {}   # session "doc" id -> first restored view


def _restore_pane(app, pane, pd):
    if not isinstance(pd, dict):
        return
    opened = [t for t in (_restore_tab(app, pane, td) for td in pd.get("tabs") or [])
              if t is not None]
    cur = pd.get("current")
    if isinstance(cur, int) and 0 <= cur < len(opened):
        pane.select(opened[cur])


def restore(app):
    _docs.clear()
    s = app.session
    rows, cols = _int_pair(s.get("layout"), (1, 1))
    app.layout.build(rows, cols)
    w, h = _int_pair(s.get("size"), (1100, 720))
    app.root.geometry("%dx%d" % (max(400, w), max(300, h)))
    if s.get("zoomed"):
        try:
            if IS_LINUX:
                app.root.attributes("-zoomed", True)
            else:
                app.root.state("zoomed")
        except tk.TclError:
            pass
    folder = s.get("folder")
    if isinstance(folder, str) and os.path.isdir(folder):
        app.open_folder(folder)
    panes = s.get("panes") if isinstance(s.get("panes"), list) else []
    for i, pd in enumerate(panes):
        _restore_pane(app, app.layout.panes[min(i, len(app.layout.panes) - 1)], pd)

    from .windows import DetachedWindow
    for wd in s.get("windows") or []:
        if not isinstance(wd, dict):
            continue
        geo = wd.get("geometry") if isinstance(wd.get("geometry"), str) else None
        win = DetachedWindow(app, geo)
        _restore_pane(app, win.pane, wd)
        if not win.pane.tabs():
            win.destroy()
        else:
            win.refresh_title()

    all_panes = app.layout.all_panes()
    active = s.get("active_pane")
    if isinstance(active, int) and 0 <= active < len(all_panes):
        app.layout.set_active(all_panes[active])
    else:
        app.layout.set_active(app.layout.panes[0])
    tab = app.layout.active.current()
    if tab is not None:
        app.focus_tab(tab)


# ----------------------------------------------------------------- collect
def _collect_pane(app, pane):
    hot = app.settings["hot_exit"]
    tabs, cur = [], None
    current = pane.current()
    for t in pane.tabs():
        if t.path is None and not hot:
            continue
        if t is current:
            cur = len(tabs)
        td = {"path": str(t.path) if t.path else None, "doc": t.uid}
        td.update(t.view_state())
        if t.uid in _seen:   # a second view: the first one carries the content
            tabs.append(td)
            continue
        _seen.add(t.uid)
        if hot and (t.dirty or t.path is None):
            td.update(content=t.get_content(), encoding=t.encoding, newline=t.newline)
        tabs.append(td)
    return {"tabs": tabs, "current": cur}


_seen = set()


def collect(app):
    _seen.clear()
    root = app.root
    try:
        zoomed = (bool(root.attributes("-zoomed")) if IS_LINUX
                  else root.state() == "zoomed")
    except tk.TclError:
        zoomed = False
    windows = []
    for w in app.windows:
        wd = _collect_pane(app, w.pane)
        wd["geometry"] = w.top.geometry()
        windows.append(wd)
    all_panes = app.layout.all_panes()
    data = {
        "version": 2,
        "layout": [app.layout.rows, app.layout.cols],
        "sashes": app.layout.get_sashes(),
        "panes": [_collect_pane(app, p) for p in app.layout.panes],
        "windows": windows,
        "active_pane": all_panes.index(app.layout.active) if app.layout.active in all_panes else 0,
        "folder": str(app.sidebar.root_path) if app.sidebar.root_path else None,
        "recent": app.recent,
        "font_size": app.fonts["normal"].cget("size"),
        "sidebar": app.show_sidebar,
        "problems": app.show_problems,
        "word_wrap": app.word_wrap.get(),
        "zoomed": zoomed,
        "size": list(app.session.get("size") or [1100, 720]),
        "engine": app.session.get("engine"),
        "run_dir": app.session.get("run_dir"),
        "assistant": app.assistant.state(),
        "panel_tab": "console" if app.panel.select() == str(app.console.frame) else "problems",
    }
    if not zoomed:
        data["size"] = [root.winfo_width(), root.winfo_height()]
    return data


def save(app):
    return settings.save_session(collect(app))
