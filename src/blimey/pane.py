"""A pane: a TabBar on top and the selected tab's editor below."""
import tkinter as tk

from .paths import IS_MAC
from . import dnd
from .tabbar import TabBar

RIGHT_CLICK = ("<Button-2>", "<Control-Button-1>") if IS_MAC else ("<Button-3>",)
MIDDLE_CLICK = "<Button-3>" if IS_MAC else "<Button-2>"
HINT = "Empty pane\n\nDouble-click or press + for a new file,\ndrag a tab here, or drop files from your file manager"


def _inside(widget, container):
    while widget is not None:
        if widget is container:
            return True
        widget = widget.master
    return False


class Pane:
    """A group of tabs: a TabBar on top, the selected tab's editor below."""

    def __init__(self, app, parent, index, window=None):
        self.app = app
        self.index = index      # position in the main grid (None in a window)
        self.window = window    # DetachedWindow or None
        pal = app.palette
        self.frame = tk.Frame(parent, bg=pal["ui_bg"])
        self.bar = TabBar(self, self.frame, RIGHT_CLICK, MIDDLE_CLICK)
        self.bar.pack(side="top", fill="x")
        self.body = tk.Frame(self.frame, bg=pal["bg"])
        self.body.pack(side="top", fill="both", expand=True)
        self.body.rowconfigure(0, weight=1)
        self.body.columnconfigure(0, weight=1)
        self.hint = tk.Label(self.body, text=HINT, justify="center", bg=pal["bg"],
                             fg=pal["ui_dim"])
        for w in (self.body, self.hint):
            w.bind("<ButtonPress-1>", lambda e: self.activate())
            w.bind("<Double-Button-1>", lambda e: self.app.new_file(self))
        self._tabs = []
        self._current = None
        self._drag = None
        self._update_hint()
        dnd.register(self.frame)

    def label(self):
        if self.window is not None:
            return "Window %d" % (self.app.windows.index(self.window) + 1)
        return "Pane %d" % (self.index + 1)

    # ----- tabs -------------------------------------------------------
    def tabs(self):
        return list(self._tabs)

    def current(self):
        return self._current

    def is_active(self):
        return self.app.layout.active is self

    def add(self, tab, select=True, index=None):
        index = len(self._tabs) if index is None else index
        self._tabs.insert(index, tab)
        self.bar.add(tab, index)
        tab.pane = self
        if select or self._current is None:
            self.select(tab)
        self._update_hint()

    def remove(self, tab):
        if tab not in self._tabs:
            return
        i = self._tabs.index(tab)
        self._tabs.remove(tab)
        self.bar.remove(tab)
        tab.grid_forget()
        tab.pane = None
        if self._current is tab:
            self._current = None
            if self._tabs:
                self.select(self._tabs[max(0, i - 1)])
        self._update_hint()

    def select(self, tab):
        if tab not in self._tabs:
            return
        if self._current is not tab:
            if self._current is not None:
                self._current.grid_remove()
            tab.grid(row=0, column=0, sticky="nsew")
            self._current = tab
            tab.on_shown()
        self.restyle()
        self.app.on_pane_tab_changed(self, tab)

    def move_to_index(self, tab, index):
        self._tabs.remove(tab)
        index = max(0, min(index, len(self._tabs)))
        self._tabs.insert(index, tab)
        self.bar.move(tab, index)

    def set_title(self, tab):
        self.bar.refresh(tab)
        if self.window is not None:
            self.window.refresh_title()

    def restyle(self):
        self.bar.restyle(self._current, self.is_active())

    def _update_hint(self):
        if self._tabs:
            self.hint.place_forget()
        else:
            self.hint.place(relx=0.5, rely=0.45, anchor="center")

    def activate(self):
        self.app.layout.set_active(self)
        tab = self.current()
        if tab is not None:
            tab.text.after_idle(tab.text.focus_set)
        else:
            self.body.focus_set()

    # ----- tab events (called by TabItem) ----------------------------------
    def tab_press(self, tab, event):
        self.app.layout.set_active(self)
        self.select(tab)
        self._drag = (tab, event.x_root, event.y_root, False)

    def tab_motion(self, tab, event):
        if self._drag and not self._drag[3]:
            t, x0, y0, _moved = self._drag
            if abs(event.x_root - x0) + abs(event.y_root - y0) > 12:
                self._drag = (t, x0, y0, True)
                self.bar.configure(cursor="fleur")

    def tab_release(self, tab, event):
        drag, self._drag = self._drag, None
        self.bar.configure(cursor="")
        if not drag or not drag[3] or drag[0] not in self._tabs:
            if tab.winfo_exists():
                tab.text.focus_set()
            return
        tab = drag[0]
        try:
            widget = self.frame.winfo_containing(event.x_root, event.y_root)
        except (KeyError, tk.TclError):
            return
        layout = self.app.layout
        if widget is None:  # dropped outside every Blimey window: detach
            layout.detach_tab(tab, event.x_root - 60, event.y_root - 20)
            return
        target = layout.pane_from_widget(widget)
        if target is None:
            return
        if target is self:
            new = self.bar.index_at(event.x_root)
            old = self._tabs.index(tab)
            self.move_to_index(tab, new - 1 if new > old else new)
        else:
            on_bar = _inside(widget, target.bar)
            layout.move_tab(tab, target,
                            index=target.bar.index_at(event.x_root) if on_bar else None)

    def tab_context(self, tab, event):
        self.select(tab)
        app, layout = self.app, self.app.layout
        menu = tk.Menu(self.frame, tearoff=0)
        menu.add_command(label="Close", command=lambda: app.close_tab(tab))
        menu.add_command(label="Close Others", command=lambda: app.close_others(tab))
        menu.add_separator()
        move = tk.Menu(menu, tearoff=0)
        layout.fill_move_menu(move, tab)
        menu.add_cascade(label="Move to", menu=move)
        menu.add_command(label="Detach to New Window", command=lambda: layout.detach_tab(tab))
        menu.add_command(label="Split View", command=lambda: self.app.split_view(tab))
        menu.add_separator()
        has = "normal" if tab.path else "disabled"
        menu.add_command(label="Open in Folder", state=has,
                         command=lambda: app.os_action("reveal", tab))
        menu.add_command(label="Open in Browser", state=has,
                         command=lambda: app.os_action("browser", tab))
        menu.add_command(label="Copy Path", state=has,
                         command=lambda: app.copy_text(str(tab.path)))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def show_tab_list(self, anchor):
        self.activate()
        menu = tk.Menu(self.frame, tearoff=0)
        cur = self.current()
        for tab in self.tabs():
            menu.add_command(label=("\u2713 " if tab is cur else "    ") + tab.display_title(),
                             command=lambda t=tab: self.app.focus_tab(t))
        if not self._tabs:
            menu.add_command(label="(no tabs)", state="disabled")
        menu.add_separator()
        menu.add_command(label="New Tab", command=lambda: self.app.new_file(self))
        try:
            menu.tk_popup(anchor.winfo_rootx(), anchor.winfo_rooty() + anchor.winfo_height())
        finally:
            menu.grab_release()
