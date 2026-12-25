"""Detect files changed by other programs and reload them."""
import os
from tkinter import messagebox

from . import fileio


def check(tab):
    """Reload if the file changed on disk since we loaded/saved it."""
    if tab.path is None:
        return
    try:
        mtime = os.stat(str(tab.path)).st_mtime_ns
    except OSError:
        if not tab._missing and tab.mtime is not None:
            tab._missing = True
            tab.app.set_status("%s no longer exists on disk" % tab.name(), 8000)
        return
    if tab.mtime is None or mtime == tab.mtime:
        return
    tab.mtime = mtime
    tab.sync_meta()   # split views: ask once
    if tab.dirty and not messagebox.askyesno(
            "File changed", "%s changed on disk.\n\nReload it and lose your unsaved "
            "changes?" % tab.name(), parent=tab.winfo_toplevel()):
        return
    tab.reload()


def reload(tab):
    try:
        content, enc, newline = fileio.read_file(tab.path)
    except (OSError, UnicodeError) as e:
        tab.app.set_status("Could not reload %s: %s" % (tab.name(), e))
        return
    t = tab.text
    cursor, top = t.index("insert"), t.index("@0,0")
    if content != tab.get_content():
        t.edit_separator()
        t.delete("1.0", "end")
        t.insert("1.0", content)
        t.edit_separator()
        tab.restore_view(cursor, top)
        tab.app.set_status("Reloaded %s (changed on disk)" % tab.name())
    t.edit_modified(False)
    tab.encoding, tab.newline = enc, newline
    tab._stamp()
