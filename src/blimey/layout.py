"""Panes (a TabBar plus an editor area) in a rows x columns grid of nested
ttk.PanedWindows, plus panes living in detached windows.

Each tab widget is a child of its own pane. Moving a tab to another pane
(or window) creates a Tk "peer" text view in the target, which shares the
same text, undo history, modified flag and tags, then drops the old view.
"""
import time
import tkinter as tk
from tkinter import ttk

from .pane import Pane


MAX_SIDE = 6


class LayoutManager:
    def __init__(self, app, container):
        self.app = app
        self.container = container
        self.rows = self.cols = 0
        self.panes = []
        self.outer = None
        self.active = None
        self._want = None       # sash fractions we are trying to apply
        self._settle_until = 0.0
        self._sash_job = None

    def all_panes(self):
        return self.panes + [w.pane for w in self.app.windows]

    def build(self, rows, cols):
        rows = max(1, min(MAX_SIDE, int(rows)))
        cols = max(1, min(MAX_SIDE, int(cols)))
        was_detached = self.active is not None and self.active.window is not None
        active_index = self.active.index if (self.active and not was_detached) else 0
        old_outer, old_panes = self.outer, self.panes
        self.rows, self.cols = rows, cols
        self.outer = ttk.PanedWindow(self.container, orient="vertical")
        self.panes = []
        for _r in range(rows):
            row = ttk.PanedWindow(self.outer, orient="horizontal")
            self.outer.add(row, weight=1)
            row.bind("<ButtonPress-1>", self._user_resizing, add="+")
            for _c in range(cols):
                pane = Pane(self.app, row, len(self.panes))
                row.add(pane.frame, weight=1)
                self.panes.append(pane)
        n = len(self.panes)
        for p in old_panes:  # transplant tabs before the old widgets die
            target = self.panes[min(p.index, n - 1)]
            cur = p.current()
            for t in p.tabs():
                new = t.clone_into(target)
                target.add(new, select=t is cur)
            p.frame.destroy()
        if old_outer is not None:
            old_outer.destroy()
        self.outer.pack(fill="both", expand=True)
        self.outer.bind("<Configure>", self._on_outer_configure)
        self.outer.bind("<ButtonPress-1>", self._user_resizing, add="+")
        if not was_detached:
            self.set_active(self.panes[min(active_index, n - 1)])
        self.equalize()
        self.app.problems.refresh()
        tab = self.active.current()
        if tab is not None:
            self.app.focus_tab(tab)

    # ----- sashes -------------------------------------------------------
    # The window may be mapped/resized by the window manager well after we
    # build the grid, so sizes are (re)applied whenever the grid gets a real
    # size during a short settle period, instead of once on a timer.
    def equalize(self):
        self.apply_sashes(None)

    def apply_sashes(self, data, settle=3.0):
        self._want = data
        self._settle_until = time.monotonic() + settle
        self._schedule_sashes()

    def _user_resizing(self, event=None):
        self._settle_until = 0.0  # the user is dragging a sash: stop adjusting

    def _on_outer_configure(self, event=None):
        if time.monotonic() < self._settle_until:
            self._schedule_sashes()

    def _schedule_sashes(self):
        if self._sash_job is None:
            self._sash_job = self.container.after(40, self._apply_sashes)

    def _apply_sashes(self):
        self._sash_job = None
        try:
            ok = self.outer.winfo_width() > 50 and self.outer.winfo_height() > 50
        except tk.TclError:
            return
        if not ok:
            if time.monotonic() < self._settle_until + 5:
                self._sash_job = self.container.after(100, self._apply_sashes)
            return
        self.set_sashes(self._want)

    def get_sashes(self):
        try:
            h = max(1, self.outer.winfo_height())
            rows = [self.outer.sashpos(i) / h for i in range(self.rows - 1)]
            cols = []
            for name in self.outer.panes():
                row = self.outer.nametowidget(name)
                w = max(1, row.winfo_width())
                cols.append([row.sashpos(i) / w for i in range(self.cols - 1)])
            return {"rows": rows, "cols": cols}
        except tk.TclError:
            return None

    def set_sashes(self, data):
        def fracs(lst, n):
            """Validated sash fractions for n panes (equal split if invalid)."""
            try:
                vals = [float(v) for v in lst]
                gaps = [b - a for a, b in zip([0.0] + vals, vals + [1.0])]
                if len(vals) == n - 1 and min(gaps) >= 0.04:
                    return vals
            except (TypeError, ValueError):
                pass
            return [(i + 1) / float(n) for i in range(n - 1)]
        data = data if isinstance(data, dict) else {}
        try:
            self.container.update_idletasks()
            rows = fracs(data.get("rows"), self.rows)
            cols = data.get("cols") if isinstance(data.get("cols"), list) else []
            for _pass in range(3):  # sashes clamp against neighbours: repeat
                h = self.outer.winfo_height()
                for i, f in enumerate(rows):
                    self.outer.sashpos(i, int(h * f))
                self.container.update_idletasks()
                for r, name in enumerate(self.outer.panes()):
                    row = self.outer.nametowidget(name)
                    w = row.winfo_width()
                    rc = fracs(cols[r] if r < len(cols) else None, self.cols)
                    for i, f in enumerate(rc):
                        row.sashpos(i, int(w * f))
        except tk.TclError:
            pass

    # ----- active pane / moving -----------------------------------------
    def set_active(self, pane):
        if pane is None:
            return
        self.active = pane
        for p in self.all_panes():
            try:
                p.restyle()
            except tk.TclError:
                pass

    def pane_from_widget(self, widget):
        panes = self.all_panes()
        while widget is not None:
            for p in panes:
                if widget is p.frame:
                    return p
            widget = widget.master
        return None

    def move_tab(self, tab, target, index=None):
        src = tab.pane
        if target is None or src is target:
            return tab
        new = tab.clone_into(target)
        target.add(new, index=index)
        if src is not None:
            src.remove(tab)
        tab.destroy()
        self.set_active(target)
        self.app.focus_tab(new)
        self.app.problems.refresh()
        if src is not None:
            self.app.pane_emptied(src)
        return new

    def detach_tab(self, tab, x=None, y=None):
        if tab.pane is not None and tab.pane.window is not None and len(tab.pane.tabs()) == 1:
            return tab  # already alone in its own window
        from .windows import DetachedWindow
        w, h = max(500, tab.winfo_width()), max(350, tab.winfo_height() + 30)
        if x is None:
            x, y = self.app.root.winfo_rootx() + 60, self.app.root.winfo_rooty() + 60
        win = DetachedWindow(self.app, "%dx%d+%d+%d" % (w, h, max(0, x), max(0, y)))
        return self.move_tab(tab, win.pane)

    def fill_move_menu(self, menu, tab):
        menu.delete(0, "end")
        for p in self.all_panes():
            menu.add_command(label=p.label(),
                             state="disabled" if tab is None or p is tab.pane else "normal",
                             command=lambda p=p: self.move_tab(tab, p))
        menu.add_separator()
        menu.add_command(label="New Window", state="disabled" if tab is None else "normal",
                         command=lambda: self.detach_tab(tab))

    def focus_pane(self, delta):
        panes = self.all_panes()
        if not panes:
            return
        i = (panes.index(self.active) + delta) % len(panes) if self.active in panes else 0
        pane = panes[i]
        if pane.window is not None:
            pane.window.top.lift()
        pane.activate()
        self.app.set_status(pane.label(), 1500)
