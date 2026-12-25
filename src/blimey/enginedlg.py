"""Tools > Engine: pick which Python runs your code."""
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import engines
from .paths import IS_WIN


class EngineDialog:
    def __init__(self, app):
        self.app = app
        self.win = w = tk.Toplevel(app.root)
        w.title("Choose Engine")
        w.transient(app.root)
        w.configure(background=app.palette["ui_bg"])
        frm = ttk.Frame(w, padding=10)
        frm.pack(fill="both", expand=True)
        cur, src = app.engine()
        ttk.Label(frm, text="Python used by Run (Ctrl+B).  Current: %s  (%s)" % (cur, src),
                  wraplength=640).pack(anchor="w", pady=(0, 6))
        self.tree = ttk.Treeview(frm, columns=("ver", "src", "path"), show="headings",
                                 height=8, selectmode="browse")
        for col, label, width in (("ver", "Version", 80), ("src", "Found via", 120),
                                  ("path", "Path", 440)):
            self.tree.heading(col, text=label, anchor="w")
            self.tree.column(col, width=width, anchor="w", stretch=(col == "path"))
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-Button-1>", lambda e: self.use_selected())
        self.info = ttk.Label(frm, text="Scanning…")
        self.info.pack(anchor="w", pady=4)
        btns = ttk.Frame(frm)
        btns.pack(fill="x", pady=(4, 0))
        ttk.Button(btns, text="Cancel", command=w.destroy).pack(side="right")
        ttk.Button(btns, text="Use Selected", command=self.use_selected).pack(side="right", padx=4)
        ttk.Button(btns, text="Browse…", command=self.browse).pack(side="left")
        ttk.Button(btns, text="Setup Default", command=self.use_default).pack(side="left", padx=4)
        ttk.Button(btns, text="Rescan", command=self.scan).pack(side="left")
        w.bind("<Escape>", lambda e: w.destroy())
        w.after(50, self.scan)

    def scan(self):
        self.info.configure(text="Scanning for Python interpreters…")
        self.win.configure(cursor="watch")
        self.win.update_idletasks()
        self.tree.delete(*self.tree.get_children())
        cur = str(self.app.engine()[0])
        found = engines.discover()
        for e in found:
            iid = self.tree.insert("", "end", values=(e["version"], e["source"], e["path"]))
            if e["path"] == cur:
                self.tree.selection_set(iid)
                self.tree.focus(iid)
        self.win.configure(cursor="")
        self.info.configure(text="%d interpreter(s) found." % len(found))

    def use_selected(self):
        sel = self.tree.focus()
        if not sel:
            return
        self.app.set_engine(self.tree.item(sel, "values")[2])
        self.win.destroy()

    def use_default(self):
        self.app.set_engine(None)
        self.win.destroy()

    def browse(self):
        types = [("Python", "python*.exe"), ("All files", "*.*")] if IS_WIN else []
        path = filedialog.askopenfilename(parent=self.win, title="Python interpreter",
                                          filetypes=types or [("All files", "*")])
        if not path:
            return
        version = engines.probe(path)
        if not version:
            messagebox.showerror("Engine", "That program did not run as Python:\n%s" % path,
                                 parent=self.win)
            return
        self.app.set_engine(path)
        self.app.set_status("Engine: Python %s (%s)" % (version, path))
        self.win.destroy()
