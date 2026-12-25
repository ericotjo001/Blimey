"""Find/replace, go-to-line and custom-grid dialogs."""
import bisect
import re
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from .layout import MAX_SIDE

MAX_MARKS = 5000


def _line_starts(content):
    starts = [0]
    i = content.find("\n")
    while i != -1:
        starts.append(i + 1)
        i = content.find("\n", i + 1)
    return starts


def _to_index(starts, off):
    line = bisect.bisect_right(starts, off) - 1
    return "%d.%d" % (line + 1, off - starts[line])


def _to_offset(text, starts, index):
    line, col = (int(x) for x in text.index(index).split("."))
    if line - 1 >= len(starts):
        return starts[-1]
    return starts[line - 1] + col


class FindDialog:
    def __init__(self, app):
        self.app = app
        self.win = w = tk.Toplevel(app.root)
        w.withdraw()
        w.title("Find & Replace")
        w.transient(app.root)
        w.resizable(True, False)
        w.configure(background=app.palette["ui_bg"])
        w.protocol("WM_DELETE_WINDOW", self.hide)
        self.find_var, self.repl_var = tk.StringVar(), tk.StringVar()
        self.case, self.regex, self.word = tk.BooleanVar(), tk.BooleanVar(), tk.BooleanVar()

        frm = ttk.Frame(w, padding=10)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text="Find:").grid(row=0, column=0, sticky="w", padx=(0, 6))
        self.find_entry = ttk.Entry(frm, textvariable=self.find_var, width=38)
        self.find_entry.grid(row=0, column=1, sticky="ew", pady=2)
        ttk.Label(frm, text="Replace:").grid(row=1, column=0, sticky="w", padx=(0, 6))
        self.repl_entry = ttk.Entry(frm, textvariable=self.repl_var, width=38)
        self.repl_entry.grid(row=1, column=1, sticky="ew", pady=2)
        opts = ttk.Frame(frm)
        opts.grid(row=2, column=1, sticky="w", pady=(4, 0))
        for label, var in (("Match case", self.case), ("Regex", self.regex),
                           ("Whole word", self.word)):
            ttk.Checkbutton(opts, text=label, variable=var,
                            command=self.mark_all).pack(side="left", padx=(0, 10))
        btns = ttk.Frame(frm)
        btns.grid(row=0, column=2, rowspan=3, sticky="n", padx=(10, 0))
        for label, cmd in (("Find Next", self.find_next), ("Find Previous", self.find_prev),
                           ("Replace", self.replace), ("Replace All", self.replace_all)):
            ttk.Button(btns, text=label, command=cmd).pack(fill="x", pady=1)
        self.info = ttk.Label(frm, text="")
        self.info.grid(row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))
        frm.columnconfigure(1, weight=1)

        self.find_entry.bind("<Return>", lambda e: self.find_next())
        self.find_entry.bind("<Shift-Return>", lambda e: self.find_prev())
        self.repl_entry.bind("<Return>", lambda e: self.replace())
        w.bind("<Escape>", lambda e: self.hide())
        w.bind("<F3>", lambda e: self.find_next())
        w.bind("<Shift-F3>", lambda e: self.find_prev())
        self.find_var.trace_add("write", lambda *a: self.mark_all())
        self._placed = False

    # ----- show / hide --------------------------------------------------
    def show(self, replace=False):
        tab = self.app.current_tab()
        if tab is not None:
            try:
                sel = tab.text.get("sel.first", "sel.last")
                if sel and "\n" not in sel:
                    self.find_var.set(sel)
            except tk.TclError:
                pass
        if not self._placed:
            r = self.app.root
            r.update_idletasks()
            self.win.geometry("+%d+%d" % (r.winfo_rootx() + max(0, r.winfo_width() - 600),
                                          r.winfo_rooty() + 60))
            self._placed = True
        self.win.deiconify()
        self.win.lift()
        entry = self.repl_entry if replace else self.find_entry
        entry.focus_set()
        entry.select_range(0, "end")
        self.mark_all()

    def hide(self):
        for tab in self.app.all_tabs():
            tab.text.tag_remove("found", "1.0", "end")
        self.win.withdraw()
        tab = self.app.current_tab()
        if tab is not None:
            tab.text.focus_set()

    # ----- core ---------------------------------------------------------
    def _compile(self):
        s = self.find_var.get()
        if not s:
            return None
        flags = re.MULTILINE | (0 if self.case.get() else re.IGNORECASE)
        pat = s if self.regex.get() else re.escape(s)
        if self.word.get():
            pat = r"\b(?:%s)\b" % pat
        try:
            return re.compile(pat, flags)
        except re.error as e:
            self.info.configure(text="Bad pattern: %s" % e)
            return None

    def _matches(self, tab, pat):
        content = tab.get_content()
        return content, _line_starts(content), [
            m for m in pat.finditer(content) if m.end() > m.start()]

    def mark_all(self):
        tab = self.app.current_tab()
        if tab is None:
            return []
        tab.text.tag_remove("found", "1.0", "end")
        pat = self._compile()
        if pat is None:
            if not self.find_var.get():
                self.info.configure(text="")
            return []
        _content, starts, matches = self._matches(tab, pat)
        idx = []
        for m in matches[:MAX_MARKS]:
            idx.extend((_to_index(starts, m.start()), _to_index(starts, m.end())))
        if idx:
            tab.text.tag_add("found", *idx)
        self.info.configure(text="%d match%s" % (len(matches), "" if len(matches) == 1 else "es"))
        return matches

    def find_next(self):
        return self._find(False)

    def find_prev(self):
        return self._find(True)

    def _find(self, backwards):
        tab, pat = self.app.current_tab(), self._compile()
        if tab is None or pat is None:
            return False
        t = tab.text
        self.mark_all()
        _content, starts, matches = self._matches(tab, pat)
        if not matches:
            self.info.configure(text="No matches")
            t.bell()
            return False
        if backwards:
            try:
                pos = _to_offset(t, starts, "sel.first")
            except tk.TclError:
                pos = _to_offset(t, starts, "insert")
            before = [k for k, m in enumerate(matches) if m.start() < pos]
            i = before[-1] if before else len(matches) - 1
        else:
            pos = _to_offset(t, starts, "insert")
            i = next((k for k, m in enumerate(matches) if m.start() >= pos), 0)
        m = matches[i]
        a, b = _to_index(starts, m.start()), _to_index(starts, m.end())
        t.tag_remove("sel", "1.0", "end")
        t.tag_add("sel", a, b)
        t.mark_set("insert", b)
        t.see(a)
        self.info.configure(text="%d of %d" % (i + 1, len(matches)))
        return True

    def _expand(self, m):
        repl = self.repl_var.get()
        if not self.regex.get():
            return repl
        try:
            return m.expand(repl)
        except (re.error, IndexError) as e:
            self.info.configure(text="Bad replacement: %s" % e)
            return None

    def replace(self):
        tab, pat = self.app.current_tab(), self._compile()
        if tab is None or pat is None:
            return
        t = tab.text
        try:
            first, last = t.index("sel.first"), t.index("sel.last")
            m = pat.fullmatch(t.get(first, last))
        except tk.TclError:
            m = None
        if m is not None:
            repl = self._expand(m)
            if repl is None:
                return
            t.edit_separator()
            t.delete(first, last)
            t.insert(first, repl)
            t.mark_set("insert", "%s+%dc" % (first, len(repl)))
            t.edit_separator()
        self.find_next()

    def replace_all(self):
        tab, pat = self.app.current_tab(), self._compile()
        if tab is None or pat is None:
            return
        t = tab.text
        _content, starts, matches = self._matches(tab, pat)
        if not matches:
            self.info.configure(text="No matches")
            return
        repls = [self._expand(m) for m in matches]
        if any(r is None for r in repls):
            return
        t.configure(autoseparators=False)
        t.edit_separator()
        try:
            for m, r in zip(reversed(matches), reversed(repls)):
                a, b = _to_index(starts, m.start()), _to_index(starts, m.end())
                t.delete(a, b)
                t.insert(a, r)
        finally:
            t.edit_separator()
            t.configure(autoseparators=True)
        self.mark_all()
        self.info.configure(text="Replaced %d occurrence%s" % (len(matches), "" if len(matches) == 1 else "s"))


def ask_goto_line(app):
    tab = app.current_tab()
    if tab is None:
        return
    s = simpledialog.askstring("Go to Line", "Line number (or line:column):", parent=app.root)
    if not s:
        return
    try:
        parts = [int(x) for x in s.replace(",", ":").split(":") if x.strip()]
    except ValueError:
        app.set_status("Not a line number: %s" % s)
        return
    if parts:
        tab.goto(parts[0], (parts[1] - 1) if len(parts) > 1 else 0)


class GridDialog(simpledialog.Dialog):
    def __init__(self, parent, rows, cols):
        self.init = (rows, cols)
        self.result = None
        simpledialog.Dialog.__init__(self, parent, "Custom Layout")

    def body(self, master):
        tk.Label(master, text="Rows:").grid(row=0, column=0, sticky="w", padx=4, pady=4)
        tk.Label(master, text="Columns:").grid(row=1, column=0, sticky="w", padx=4, pady=4)
        self.r = tk.Spinbox(master, from_=1, to=MAX_SIDE, width=5)
        self.c = tk.Spinbox(master, from_=1, to=MAX_SIDE, width=5)
        for box, val in ((self.r, self.init[0]), (self.c, self.init[1])):
            box.delete(0, "end")
            box.insert(0, str(val))
        self.r.grid(row=0, column=1, padx=4, pady=4)
        self.c.grid(row=1, column=1, padx=4, pady=4)
        return self.r

    def validate(self):
        try:
            r, c = int(self.r.get()), int(self.c.get())
            if not (1 <= r <= MAX_SIDE and 1 <= c <= MAX_SIDE):
                raise ValueError
        except ValueError:
            messagebox.showerror("Custom Layout",
                                 "Rows and columns must be 1 to %d." % MAX_SIDE, parent=self)
            return False
        self.values = (r, c)
        return True

    def apply(self):
        self.result = self.values
