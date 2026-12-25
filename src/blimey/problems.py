"""Problems tab of the bottom panel: checker results for all open tabs."""
from tkinter import ttk


class ProblemsPanel:
    def __init__(self, master, app, on_count=None):
        self.app = app
        self.on_count = on_count
        self.frame = ttk.Frame(master)
        body = ttk.Frame(self.frame)
        body.pack(side="top", fill="both", expand=True)
        cols = ("sev", "file", "line", "msg")
        self.tree = ttk.Treeview(body, columns=cols, show="headings", height=5,
                                 selectmode="browse")
        for col, label, width, stretch in (("sev", "Type", 80, False),
                                           ("file", "File", 160, False),
                                           ("line", "Line", 60, False),
                                           ("msg", "Message", 400, True)):
            self.tree.heading(col, text=label, anchor="w")
            self.tree.column(col, width=width, stretch=stretch, anchor="w")
        pal = app.palette
        self.tree.tag_configure("error", foreground=pal["error"])
        self.tree.tag_configure("warning", foreground=pal["warning"])
        vsb = ttk.Scrollbar(body, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Double-Button-1>", self._jump)
        self.tree.bind("<Return>", self._jump)
        self._items = {}

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        self._items.clear()
        count = 0
        for tab in {t.uid: t for t in self.app.all_tabs()}.values():   # split views once
            for p in sorted(tab.problems, key=lambda p: (p["line"], p["col"])):
                msg = " ".join(p["msg"].split())
                iid = self.tree.insert("", "end", tags=(p["severity"],), values=(
                    p["severity"].capitalize(), tab.name(), p["line"], msg))
                self._items[iid] = (tab, p)
                count += 1
        if self.on_count is not None:
            self.on_count(count)

    def _jump(self, event=None):
        item = self._items.get(self.tree.focus())
        if not item:
            return
        tab, p = item
        if tab.winfo_exists() and tab.pane is not None:
            self.app.focus_tab(tab)
            tab.goto(p["line"], max(0, p["col"] - 1))
