"""Line-number gutter with problem markers."""
import tkinter as tk

from .paths import IS_LINUX


class Gutter(tk.Canvas):
    def __init__(self, master, text, app):
        pal = app.palette
        tk.Canvas.__init__(self, master, width=40, highlightthickness=0, borderwidth=0,
                           bg=pal["gutter_bg"], takefocus=0)
        self.text = text
        self.app = app
        self.markers = {}  # line -> "error" | "warning"
        self._job = None
        self.bind("<Button-1>", self._on_click)
        if IS_LINUX:
            self.bind("<Button-4>", lambda e: self._scroll(-3))
            self.bind("<Button-5>", lambda e: self._scroll(3))
        else:
            self.bind("<MouseWheel>", self._on_wheel)

    def _scroll(self, n):
        self.text.yview_scroll(n, "units")
        return "break"

    def _on_wheel(self, event):
        step = -event.delta if abs(event.delta) < 120 else -event.delta // 40
        return self._scroll(step)

    def _on_click(self, event):
        t = self.text
        line = t.index("@0,%d" % event.y).split(".")[0]
        t.tag_remove("sel", "1.0", "end")
        t.tag_add("sel", line + ".0", line + ".0+1line")
        t.mark_set("insert", line + ".0")
        t.focus_set()

    def schedule(self):
        if self._job is None:
            self._job = self.after_idle(self.redraw)

    def redraw(self):
        self._job = None
        try:
            self._redraw()
        except tk.TclError:
            pass

    def _redraw(self):
        t = self.text
        font = self.app.fonts["normal"]
        pal = self.app.palette
        self.delete("all")
        last_line = int(t.index("end-1c").split(".")[0])
        width = font.measure("0" * max(3, len(str(last_line)))) + 26
        if int(float(self.cget("width"))) != width:
            self.configure(width=width)
        cur = int(t.index("insert").split(".")[0])
        descent = font.metrics("descent")
        idx = t.index("@0,0")
        while True:
            info = t.dlineinfo(idx)
            if info is None:
                break
            line = int(idx.split(".")[0])
            _x, y, _w, h, base = info
            fill = pal["gutter_fg_active"] if line == cur else pal["gutter_fg"]
            self.create_text(width - 10, y + base + descent, anchor="se",
                             text=str(line), font=font, fill=fill)
            sev = self.markers.get(line)
            if sev:
                r = max(3, min(5, h // 4))
                cy = y + h / 2.0
                self.create_oval(5, cy - r, 5 + 2 * r, cy + r, fill=pal[sev], outline="")
            if line >= last_line:
                break
            idx = "%d.0" % (line + 1)
