"""Custom tab bar: bordered tabs, overflow arrows at both ends, tab list and
new-tab buttons. Tabs are drawn as small frames inside a clipped, scrollable
strip so any number of tabs can be reached."""
import tkinter as tk
import tkinter.font as tkfont

from .paths import IS_LINUX
from .theme import mix

SCROLL_STEP = 140


def tab_colors(pal, state):
    """state: 'active' (selected, focused pane), 'selected', 'normal'."""
    bg, fg, ui_bg = pal["bg"], pal["fg"], pal["ui_bg"]
    toward = "#ffffff" if pal["dark"] else "#000000"
    if state == "active":
        return mix(bg, toward, 0.16), fg, mix(fg, bg, 0.15)
    if state == "selected":
        return mix(bg, toward, 0.08), pal["ui_fg"], mix(fg, bg, 0.55)
    return ui_bg, pal["ui_dim"], mix(ui_bg, fg, 0.14)


class TabItem(tk.Frame):
    def __init__(self, bar, tab):
        self.bar, self.tab = bar, tab
        tk.Frame.__init__(self, bar.strip, highlightthickness=1, borderwidth=0)
        self.label = tk.Label(self, text=tab.name(), padx=10, pady=3, font=bar.font)
        self.close = tk.Label(self, text="×", padx=3, font=bar.font, cursor="hand2")
        self.label.pack(side="left")
        self.close.pack(side="left", padx=(0, 5))
        pane = bar.pane
        for w in (self, self.label):
            w.bind("<ButtonPress-1>", lambda e: pane.tab_press(self.tab, e))
            w.bind("<B1-Motion>", lambda e: pane.tab_motion(self.tab, e))
            w.bind("<ButtonRelease-1>", lambda e: pane.tab_release(self.tab, e))
            for seq in bar.right_click:
                w.bind(seq, lambda e: pane.tab_context(self.tab, e))
            w.bind(bar.middle_click, lambda e: pane.app.close_tab(self.tab))
        self.close.bind("<ButtonRelease-1>", lambda e: pane.app.close_tab(self.tab))
        self.close.bind("<Enter>", lambda e: self.close.configure(text="×"))
        self.close.bind("<Leave>", lambda e: self.refresh())
        bar.bind_wheel(self, self.label, self.close)
        self.state = "normal"
        self.refresh()

    def refresh(self, state=None):
        if state is not None:
            self.state = state
        bg, fg, border = tab_colors(self.bar.pal, self.state)
        self.configure(bg=bg, highlightbackground=border, highlightcolor=border)
        self.label.configure(bg=bg, fg=fg, text=self.tab.name())
        self.close.configure(bg=bg, fg=fg, text="●" if self.tab.dirty else "×")


class TabBar(tk.Frame):
    def __init__(self, pane, parent, right_click, middle_click):
        app = pane.app
        self.pane, self.pal = pane, app.palette
        self.right_click, self.middle_click = right_click, middle_click
        tk.Frame.__init__(self, parent, bg=self.pal["ui_bg"])
        base = tkfont.nametofont("TkDefaultFont")
        self.font = tkfont.Font(self, family=base.actual("family"), size=base.actual("size"))
        self.btn_font = tkfont.Font(self, family=base.actual("family"),
                                    size=base.actual("size") + 3, weight="bold")
        self.left = self._button("‹", lambda: self.scroll(-SCROLL_STEP))
        self.viewport = tk.Frame(self, bg=self.pal["ui_bg"],
                                 height=self.font.metrics("linespace") + 14)
        self.right = self._button("›", lambda: self.scroll(SCROLL_STEP))
        self.more = self._button("▾", lambda: pane.show_tab_list(self.more))
        self.plus = self._button("+", lambda: app.new_file(pane))
        self.left.grid(row=0, column=0, sticky="ns")
        self.viewport.grid(row=0, column=1, sticky="nsew")
        self.right.grid(row=0, column=2, sticky="ns")
        self.more.grid(row=0, column=3, sticky="ns")
        self.plus.grid(row=0, column=4, sticky="ns", padx=(0, 2))
        self.columnconfigure(1, weight=1)
        self.left.grid_remove()
        self.right.grid_remove()
        self.strip = tk.Frame(self.viewport, bg=self.pal["ui_bg"])
        self.strip.place(x=0, y=0, relheight=1.0)
        self.offset = 0
        self.items = []
        self.viewport.bind("<Configure>", lambda e: self.relayout())
        self.strip.bind("<Configure>", lambda e: self.relayout())
        for w in (self.viewport, self.strip):
            w.bind("<Double-Button-1>", lambda e: app.new_file(pane))
            w.bind("<ButtonPress-1>", lambda e: pane.activate())
        self.bind_wheel(self, self.viewport, self.strip)

    def _button(self, text, command):
        pal = self.pal
        b = tk.Label(self, text=text, font=self.btn_font, bg=pal["ui_bg"], fg=pal["ui_dim"],
                     padx=6, cursor="hand2")
        b.bind("<ButtonRelease-1>", lambda e: command())
        b.bind("<Enter>", lambda e: b.configure(bg=pal["ui_alt"], fg=pal["fg"]))
        b.bind("<Leave>", lambda e: b.configure(bg=pal["ui_bg"], fg=pal["ui_dim"]))
        return b

    def bind_wheel(self, *widgets):
        for w in widgets:
            if IS_LINUX:
                w.bind("<Button-4>", lambda e: self.scroll(-SCROLL_STEP // 2))
                w.bind("<Button-5>", lambda e: self.scroll(SCROLL_STEP // 2))
            else:
                w.bind("<MouseWheel>", lambda e: self.scroll(
                    -SCROLL_STEP // 2 if e.delta > 0 else SCROLL_STEP // 2))
                w.bind("<Shift-MouseWheel>", lambda e: self.scroll(
                    -SCROLL_STEP // 2 if e.delta > 0 else SCROLL_STEP // 2))

    # ----- items --------------------------------------------------------
    def _repack(self):
        for it in self.items:
            it.pack_forget()
        for it in self.items:
            it.pack(side="left", fill="y", padx=(0, 3), pady=(4, 0))

    def item_for(self, tab):
        for it in self.items:
            if it.tab is tab:
                return it
        return None

    def add(self, tab, index):
        item = TabItem(self, tab)
        self.items.insert(index, item)
        self._repack()

    def remove(self, tab):
        item = self.item_for(tab)
        if item is not None:
            self.items.remove(item)
            item.destroy()
            self._repack()

    def move(self, tab, index):
        item = self.item_for(tab)
        self.items.remove(item)
        self.items.insert(index, item)
        self._repack()

    def refresh(self, tab=None):
        item = self.item_for(tab) if tab is not None else None
        for it in [item] if item else self.items:
            it.refresh()

    def restyle(self, selected, active_pane):
        for it in self.items:
            state = "normal"
            if it.tab is selected:
                state = "active" if active_pane else "selected"
            it.refresh(state)
        if selected is not None:
            self.after_idle(lambda: self.ensure_visible(selected))

    def index_at(self, x_root):
        for i, it in enumerate(self.items):
            if x_root < it.winfo_rootx() + it.winfo_width() / 2:
                return i
        return len(self.items)

    # ----- scrolling ------------------------------------------------------
    def relayout(self):
        try:
            total, view = self.strip.winfo_reqwidth(), self.viewport.winfo_width()
        except tk.TclError:
            return
        overflow = total > view + 1 and view > 1
        for b in (self.left, self.right):
            if overflow and not b.winfo_ismapped():
                b.grid()
            elif not overflow and b.winfo_ismapped():
                b.grid_remove()
        self.offset = max(0, min(self.offset, total - view)) if overflow else 0
        self.strip.place_configure(x=-self.offset)

    def scroll(self, delta):
        self.offset += delta
        self.relayout()

    def ensure_visible(self, tab):
        item = self.item_for(tab)
        if item is None:
            return
        try:
            x, w = item.winfo_x(), item.winfo_width()
            view = self.viewport.winfo_width()
        except tk.TclError:
            return
        if x < self.offset:
            self.offset = x
        elif x + w > self.offset + view:
            self.offset = x + w - view
        self.relayout()
