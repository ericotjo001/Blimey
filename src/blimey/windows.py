"""Detached editor windows: a Toplevel holding one pane of tabs."""
import re
import tkinter as tk

from . import dnd
from .paths import app_title, wm_class


def clamp_geometry(root, geometry):
    """Keep a saved/dropped window on the visible screen."""
    m = re.match(r"^(\d+)x(\d+)([+-]-?\d+)([+-]-?\d+)$", geometry or "")
    if not m:
        return geometry
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    w, h = min(int(m.group(1)), sw), min(int(m.group(2)), sh)
    x = max(0, min(int(m.group(3).lstrip("+")), sw - w))
    y = max(0, min(int(m.group(4).lstrip("+")), sh - h))
    return "%dx%d+%d+%d" % (w, h, x, y)


class DetachedWindow:
    def __init__(self, app, geometry=None):
        from .pane import Pane
        self.app = app
        self.top = tk.Toplevel(app.root, class_=wm_class())
        self.top.configure(background=app.palette["ui_bg"], menu=app.menubar)
        self.top.protocol("WM_DELETE_WINDOW", self.close)
        dnd.register(self.top)
        self.top.after_idle(lambda: app.taskbar_identity(self.top))
        if geometry:
            self.top.geometry(clamp_geometry(app.root, geometry))
        app.windows.append(self)
        self.pane = Pane(app, self.top, None, window=self)
        self.pane.frame.pack(fill="both", expand=True)
        self.refresh_title()

    def refresh_title(self):
        tab = self.pane.current()
        self.top.title((tab.display_title() + " — " if tab else "") + app_title())

    def close(self):
        """Close the window like closing its tabs (prompts for unsaved work)."""
        for tab in list(self.pane.tabs()):
            if not self.app.close_tab(tab):
                return False
        if self in self.app.windows:
            self.destroy()
        return True

    def destroy(self):
        if self in self.app.windows:
            self.app.windows.remove(self)
        layout = self.app.layout
        if layout.active is self.pane:
            layout.set_active(layout.panes[0])
        self.top.destroy()
