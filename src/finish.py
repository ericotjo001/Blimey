"""Setup helper: the short message shown when setup is done, with a button
that opens the installed folder."""
import os
import subprocess
import sys

from blimey import VERSION

PLATFORM = "windows" if sys.platform.startswith("win") else (
    "macos" if sys.platform == "darwin" else "linux")
TITLE = "Blimey %s setup" % VERSION


WARN_WORDS = ("FAILED", "not set", "Could not", "failed")


def warnings_in(text):
    return [ln.strip() for ln in text.splitlines() if any(w in ln for w in WARN_WORDS)]


def open_folder(folder):
    try:
        if PLATFORM == "windows":
            os.startfile(str(folder))  # noqa (Windows only)
        elif PLATFORM == "macos":
            subprocess.Popen(["open", str(folder)])
        else:
            subprocess.Popen(["xdg-open", str(folder)])
    except Exception as e:
        print("Could not open the folder: %s" % e)


def finished(folder, label, updated, warns, gui):
    """Short final message; the GUI offers to open the installed folder."""
    name = "Blimey-%s" % label
    if updated:
        text = ("%s was updated to %s.\nYour settings, session and chats were kept." %
                (name, VERSION))
    else:
        text = "Blimey %s is installed in:\n%s" % (VERSION, folder)
    text += "\n\nOpen the folder and start %s from there." % name
    if warns:
        text += "\n\nNote:\n" + "\n".join(warns[:6])
    print("\n" + text)
    if not gui:
        return
    try:
        import tkinter as tk
        from tkinter import ttk
        r = tk.Tk()
        r.title(TITLE)
        r.resizable(False, False)
        frm = ttk.Frame(r, padding=16)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text=text, justify="left", wraplength=460).pack(anchor="w")
        row = ttk.Frame(frm)
        row.pack(fill="x", pady=(14, 0))
        ttk.Button(row, text="Close", command=r.destroy).pack(side="right")
        b = ttk.Button(row, text="Open Folder", command=lambda: (open_folder(folder), r.destroy()))
        b.pack(side="right", padx=6)
        b.focus_set()
        r.bind("<Return>", lambda e: b.invoke())
        r.bind("<Escape>", lambda e: r.destroy())
        r.mainloop()
    except Exception:
        pass
