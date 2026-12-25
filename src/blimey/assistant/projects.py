"""Start here: New Project (name + location -> a new folder) or Open Project.
The project folder becomes the sidebar folder and the assistant's workspace."""
import os
import re
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

NAME_RE = re.compile(r"^[^\\/:*?\"<>|]+$")


def default_parent(panel):
    p = panel.settings.get("projects_dir")
    if p and os.path.isdir(p):
        return p
    home = os.path.expanduser("~")
    docs = os.path.join(home, "Documents")
    return os.path.join(docs if os.path.isdir(docs) else home, "BlimeyProjects")


def start(panel, folder):
    app = panel.app
    app.open_folder(folder)
    panel.show()
    panel.sync_project()
    app.set_status("Project: %s" % folder, 6000)


def open_project(panel):
    d = filedialog.askdirectory(parent=panel.app.root, title="Open Project Folder",
                                initialdir=panel.settings.get("projects_dir")
                                or os.path.expanduser("~"))
    if d:
        start(panel, d)


def close_project(panel):
    panel.app.close_folder()
    panel.sync_project()


def new_project(panel):
    app = panel.app
    top = tk.Toplevel(app.root)
    top.title("New Project")
    top.transient(app.root)
    top.resizable(False, False)
    w = ttk.Frame(top)
    w.pack(fill="both", expand=True)
    name = tk.StringVar()
    where = tk.StringVar(value=default_parent(panel))
    target = tk.StringVar()
    ttk.Label(w, text="Project name").grid(row=0, column=0, sticky="w", padx=10, pady=(10, 4))
    e = ttk.Entry(w, textvariable=name, width=44)
    e.grid(row=0, column=1, columnspan=2, sticky="ew", padx=10, pady=(10, 4))
    ttk.Label(w, text="Location").grid(row=1, column=0, sticky="w", padx=10, pady=4)
    ttk.Entry(w, textvariable=where, width=44).grid(row=1, column=1, sticky="ew", padx=(10, 4))

    def browse():
        d = filedialog.askdirectory(parent=top, initialdir=where.get() if os.path.isdir(
            where.get()) else os.path.expanduser("~"))
        if d:
            where.set(d)
    ttk.Button(w, text="Browse…", command=browse).grid(row=1, column=2, padx=(0, 10))
    ttk.Label(w, textvariable=target, foreground=app.palette["ui_dim"]).grid(
        row=2, column=0, columnspan=3, sticky="w", padx=10, pady=4)

    def update(*_a):
        n = name.get().strip()
        target.set("Folder: " + os.path.join(where.get().strip(), n) if n else
                   "The assistant edits files in this folder; creating/deleting asks first.")
    name.trace_add("write", update)
    where.trace_add("write", update)
    update()

    def create():
        n, parent = name.get().strip(), where.get().strip()
        if not n or not NAME_RE.match(n) or n in (".", ".."):
            messagebox.showerror("New Project", "Enter a project name (no / \\ : * ? \" < > |).",
                                 parent=top)
            return
        folder = os.path.join(os.path.expanduser(parent), n)
        if os.path.exists(folder):
            if not os.path.isdir(folder) or not messagebox.askyesno(
                    "New Project", "%s already exists.\nOpen it as the project?" % folder,
                    parent=top):
                return
        else:
            try:
                os.makedirs(folder)
            except OSError as err:
                messagebox.showerror("New Project", str(err), parent=top)
                return
        panel.settings["projects_dir"] = os.path.dirname(folder)
        panel.save_settings()
        top.destroy()
        start(panel, folder)
    row = ttk.Frame(w)
    row.grid(row=3, column=0, columnspan=3, sticky="e", padx=10, pady=10)
    ttk.Button(row, text="Cancel", command=top.destroy).pack(side="right")
    ttk.Button(row, text="Create", command=create).pack(side="right", padx=6)
    e.bind("<Return>", lambda ev: create())
    e.focus_set()
