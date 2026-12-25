"""Sidebar file tree (lazy-loaded ttk.Treeview)."""
import os
import subprocess
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from .pane import RIGHT_CLICK
from .log import log
from .paths import IS_MAC, IS_WIN

IGNORED = {".git", ".hg", ".svn", "__pycache__", ".DS_Store"}
DUMMY = os.sep + ":loading:"


class Sidebar:
    def __init__(self, master, app):
        self.app = app
        self.root_path = None
        self.frame = ttk.Frame(master)
        self.header = ttk.Label(self.frame, text="FOLDER", style="Header.TLabel")
        self.header.pack(side="top", fill="x")
        body = ttk.Frame(self.frame)
        body.pack(side="top", fill="both", expand=True)
        self.tree = ttk.Treeview(body, show="tree", selectmode="browse")
        self.tree.column("#0", width=230, stretch=True)
        vsb = ttk.Scrollbar(body, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewOpen>>", self._on_open)
        self.tree.bind("<Double-Button-1>", self._on_activate)
        self.tree.bind("<Return>", self._on_activate)
        for seq in RIGHT_CLICK:
            self.tree.bind(seq, self._on_context)
        self._placeholder()

    def _placeholder(self):
        self.tree.delete(*self.tree.get_children())
        self.tree.insert("", "end", iid=":hint:", text="File ▸ Open Folder…",
                         tags=("hint",))
        self.header.configure(text="FOLDER")

    def set_folder(self, path):
        self.tree.delete(*self.tree.get_children())
        if not path:
            self.root_path = None
            self._placeholder()
            return
        self.root_path = Path(os.path.abspath(str(path)))
        iid = self._insert("", self.root_path, True, self.root_path.name or str(self.root_path))
        self._populate(iid)
        self.tree.item(iid, open=True)
        self.header.configure(text=(self.root_path.name or str(self.root_path)).upper())

    def _insert(self, parent, path, is_dir, text=None):
        iid = str(path)
        self.tree.insert(parent, "end", iid=iid, text=text or path.name,
                         tags=("dir" if is_dir else "file",))
        if is_dir:
            self.tree.insert(iid, "end", iid=iid + DUMMY, text="")
        return iid

    def _populate(self, iid):
        self.tree.delete(*self.tree.get_children(iid))
        try:
            entries = list(os.scandir(iid))
        except OSError as e:
            log.info("Cannot list %s: %s", iid, e)
            return
        dirs, files = [], []
        for entry in entries:
            if entry.name in IGNORED:
                continue
            try:
                (dirs if entry.is_dir() else files).append(entry.name)
            except OSError:
                files.append(entry.name)
        for name in sorted(dirs, key=str.lower):
            self._insert(iid, Path(iid) / name, True)
        for name in sorted(files, key=str.lower):
            self._insert(iid, Path(iid) / name, False)

    def _on_open(self, event=None):
        iid = self.tree.focus()
        kids = self.tree.get_children(iid)
        if kids and kids[0].endswith(DUMMY):
            self._populate(iid)

    def _selected_file(self):
        iid = self.tree.focus()
        if iid and "file" in self.tree.item(iid, "tags"):
            return iid
        return None

    def _on_activate(self, event=None):
        path = self._selected_file()
        if path:
            self.app.open_file(path)
            return "break"
        return None

    def refresh(self):
        if self.root_path is None:
            return
        opened = [iid for iid in self._all_items() if self.tree.item(iid, "open")]
        self.set_folder(self.root_path)
        for iid in sorted(opened, key=len):
            if self.tree.exists(iid):
                self._populate(iid)
                self.tree.item(iid, open=True)

    def _all_items(self, parent=""):
        for iid in self.tree.get_children(parent):
            yield iid
            yield from self._all_items(iid)

    def _on_context(self, event):
        iid = self.tree.identify_row(event.y)
        if not iid or iid == ":hint:" or iid.endswith(DUMMY):
            return
        self.tree.selection_set(iid)
        self.tree.focus(iid)
        is_file = "file" in self.tree.item(iid, "tags")
        menu = tk.Menu(self.tree, tearoff=0)
        if is_file:
            menu.add_command(label="Open", command=lambda: self.app.open_file(iid))
        folder = str(Path(iid).parent) if is_file else iid
        menu.add_command(label="Show in File Manager", command=lambda: self.reveal(folder))
        menu.add_command(label="Copy Path", command=lambda: self.app.copy_text(iid))
        if not is_file:
            menu.add_command(label="Use as Ollama Context", command=lambda: self._ollama(iid))
        menu.add_separator()
        menu.add_command(label="Refresh", command=self.refresh)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _ollama(self, folder):
        from .assistant import scope
        self.app.assistant.show(focus=False)
        scope.use_folder(self.app.assistant, folder)

    def reveal(self, folder):
        try:
            if IS_WIN:
                os.startfile(folder)  # noqa: (Windows only)
            elif IS_MAC:
                subprocess.Popen(["open", folder])
            else:
                subprocess.Popen(["xdg-open", folder])
        except Exception as e:
            self.app.set_status("Could not open file manager: %s" % e)
