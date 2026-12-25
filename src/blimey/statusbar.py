"""Bottom status bar."""
from tkinter import ttk

EOL_NAMES = {"\n": "LF", "\r\n": "CRLF", "\r": "CR"}


class StatusBar:
    def __init__(self, master, app):
        self.frame = ttk.Frame(master, style="Status.TFrame")
        self.message = ttk.Label(self.frame, style="Status.TLabel", anchor="w")
        self.lang = ttk.Label(self.frame, style="Status.TLabel")
        self.eol = ttk.Label(self.frame, style="Status.TLabel")
        self.enc = ttk.Label(self.frame, style="Status.TLabel")
        self.pos = ttk.Label(self.frame, style="Status.TLabel")
        self.counts = ttk.Label(self.frame, style="Status.TLabel")
        for w in (self.lang, self.eol, self.enc, self.pos, self.counts):
            w.pack(side="right")
        self.message.pack(side="left", fill="x", expand=True)
        self._hint = ""
        self._job = None

    def flash(self, text, ms=4000):
        if self._job is not None:
            self.frame.after_cancel(self._job)
            self._job = None
        self.message.configure(text=text)
        if ms:
            self._job = self.frame.after(ms, self._clear)

    def _clear(self):
        self._job = None
        self.message.configure(text=self._hint)

    def update(self, tab, errors, warnings):
        self.counts.configure(text="Errors: %d  Warnings: %d" % (errors, warnings))
        if tab is None:
            for w in (self.lang, self.eol, self.enc, self.pos):
                w.configure(text="")
            self._hint = ""
        else:
            line, col = tab.cursor_pos()
            self.pos.configure(text="Ln %d, Col %d" % (line, col))
            enc = tab.encoding.upper().replace("UTF-8-SIG", "UTF-8 BOM")
            self.enc.configure(text=enc)
            self.eol.configure(text=EOL_NAMES.get(tab.newline, "LF"))
            self.lang.configure(text=tab.language())
            self._hint = tab.problem_message(line)
        if self._job is None:
            self.message.configure(text=self._hint)
