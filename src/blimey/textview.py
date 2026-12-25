"""One editor tab: text widget + gutter + scrollbars + highlighting + problems."""
import itertools
import os
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from . import diskwatch, editing, fileio, textmenu
from .gutter import Gutter
from .highlight import Highlighter
from .theme import mix

# Tcl-level proxy: reports edits and cursor moves as virtual events while
# letting every error propagate exactly like the real widget command.
_PROXY = """
proc %(w)s {args} {
    set result [%(orig)s {*}$args]
    switch -exact -- [lindex $args 0] {
        insert - delete - replace {
            event generate %(w)s <<Change>> -when tail
        }
        mark {
            if {[lindex $args 1] eq "set" && [lindex $args 2] eq "insert"} {
                event generate %(w)s <<CursorMove>> -when tail
            }
        }
    }
    return $result
}
"""


_PEER = "proc ::editor_text_peer {path src args} {$src peer create $path {*}$args}"


class ProxyText(tk.Text):
    def __init__(self, master, peer_of=None, **kw):
        if peer_of is None:
            tk.Text.__init__(self, master, **kw)
        else:  # a peer view sharing text, undo stack and tags with peer_of
            if not master.tk.call("info", "procs", "::editor_text_peer"):
                master.tk.eval(_PEER)
            tk.Widget.__init__(self, master, "::editor_text_peer", kw, extra=(str(peer_of),))
        orig = self._w + "_orig"
        self.tk.call("rename", self._w, orig)
        self.tk.eval(_PROXY % {"w": self._w, "orig": orig})

    def destroy(self):
        try:
            self.tk.call("rename", self._w, "")
        except tk.TclError:
            pass
        tk.Text.destroy(self)


class EditorTab(ttk.Frame):
    _ids = itertools.count(1)       # one per document (shared by its split views)
    _views = itertools.count(1)     # one per view

    def __init__(self, master, app, peer=None):
        ttk.Frame.__init__(self, master, style="Editor.TFrame")
        self.app = app
        self.uid = peer.uid if peer is not None else next(EditorTab._ids)
        self.pane = None
        self.path = None
        self.encoding = "utf-8"
        self.newline = "\n"
        self.problems = []
        self._check_gen = 0
        self._check_job = None
        self._cursor_job = None
        self.mtime = None
        self._missing = False
        self._curtag = "curline%d" % next(EditorTab._views)  # per view: tags are shared
        pal = app.palette

        shared = {} if peer is not None else dict(undo=True, maxundo=-1, autoseparators=True)
        self.text = t = ProxyText(
            self, peer_of=peer.text if peer is not None else None,
            width=1, height=1, **shared,
            wrap="word" if app.word_wrap.get() else "none", font=app.fonts["normal"],
            bg=pal["bg"], fg=pal["fg"], insertbackground=pal["cursor"], insertwidth=2,
            selectbackground=pal["select"], inactiveselectbackground=pal["select_inactive"],
            borderwidth=0, highlightthickness=0, relief="flat", padx=6, pady=0,
            spacing1=1, spacing3=1)
        self.gutter = Gutter(self, t, app)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=t.yview)
        self.hsb = ttk.Scrollbar(self, orient="horizontal", command=t.xview)
        t.configure(yscrollcommand=self._on_yscroll, xscrollcommand=self.hsb.set)
        self.gutter.grid(row=0, column=0, sticky="ns")
        t.grid(row=0, column=1, sticky="nsew")
        self.vsb.grid(row=0, column=2, sticky="ns")
        self.hsb.grid(row=1, column=1, sticky="ew")
        if app.word_wrap.get():
            self.hsb.grid_remove()
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        t.tag_configure("sel", foreground="")  # keep syntax colours when selected
        t.tag_configure(self._curtag, background=pal["curline"])
        t.tag_configure("found", background=pal["found"])
        for sev in ("error", "warning"):
            t.tag_configure("problem_" + sev, underline=True,
                            background=mix(pal["bg"], pal[sev], 0.18))
            try:
                t.tag_configure("problem_" + sev, underlinefg=pal[sev])
            except tk.TclError:
                pass  # older Tk: underline uses the text colour
        self.update_tabstops()

        self.highlighter = Highlighter(t, app.styler, self.raise_overlays)
        t.bind("<<Change>>", self._on_change)
        t.bind("<<Modified>>", lambda e: app.on_dirty_changed(self))
        t.bind("<<CursorMove>>", lambda e: self._schedule_cursor())
        t.bind("<FocusIn>", lambda e: app.on_tab_focus(self))
        t.bind("<FocusIn>", lambda e: self._refresh_curlines(), add="+")
        t.bind("<Configure>", lambda e: self.highlighter.schedule_view())
        editing.install(self)
        textmenu.install(self)
        t.bindtags((str(t), "EditorShortcuts", "Text", str(self.winfo_toplevel()), "all"))
        if peer is not None:
            self._adopt(peer)
        self._schedule_cursor()

    def _adopt(self, old):
        """Take over state from the view this one replaces."""
        self.path, self.encoding, self.newline = old.path, old.encoding, old.newline
        self.mtime, self._missing = old.mtime, old._missing
        self.problems, self._check_gen = list(old.problems), old._check_gen
        self.gutter.markers = dict(old.gutter.markers)
        self.highlighter.lexer = old.highlighter.lexer
        self.highlighter._configured = set(old.highlighter._configured)
        st = old.view_state()
        self.restore_view(st["cursor"], st["top"], st.get("sel"), st["xview"])
        if old._check_job is not None:
            self.schedule_check()

    def clone_into(self, pane):
        """Create a view of this document inside another pane's notebook."""
        return EditorTab(pane.body, self.app, peer=self)

    def destroy(self):
        for job in (self._check_job, self._cursor_job):
            if job is not None:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
        self._check_job = self._cursor_job = None
        try:
            self.text.tag_delete(self._curtag)
        except tk.TclError:
            pass
        ttk.Frame.destroy(self)

    # ----- split views (Tk text peers: shared text, undo, tags) ------------
    def siblings(self):
        """Other open views of this document (View > Split View)."""
        return [t for t in self.app.all_tabs() if t.uid == self.uid and t is not self]

    def sync_meta(self):
        """Copy document-level state (path, encoding, disk stamp, lexer) to sibling views."""
        for s in self.siblings():
            s.path, s.encoding, s.newline = self.path, self.encoding, self.newline
            s.mtime, s._missing = self.mtime, self._missing
            if s.highlighter.lexer is not self.highlighter.lexer:
                s.highlighter.lexer = self.highlighter.lexer
                s.highlighter._configured |= self.highlighter._configured
                s.highlighter.invalidate()
            if s.pane is not None:
                s.pane.set_title(s)

    # ----- info -------------------------------------------------------
    @property
    def dirty(self):
        return bool(self.text.edit_modified())

    def name(self):
        return self.path.name if self.path else "untitled"

    def display_title(self):
        return self.name() + (" ●" if self.dirty else "")

    def get_content(self):
        return self.text.get("1.0", "end-1c")

    def is_pristine(self):
        return (self.path is None and not self.dirty
                and self.text.compare("end-1c", "==", "1.0"))

    def language(self):
        return self.highlighter.language()

    def cursor_pos(self):
        line, col = self.text.index("insert").split(".")
        return int(line), int(col) + 1

    # ----- file ops ---------------------------------------------------
    def load(self, path):
        content, enc, newline = fileio.read_file(path)
        t = self.text
        t.delete("1.0", "end")
        t.insert("1.0", content)
        t.edit_reset()
        t.edit_modified(False)
        t.mark_set("insert", "1.0")
        t.see("1.0")
        self.encoding, self.newline = enc, newline
        self.set_path(path)
        self._stamp()

    def _stamp(self):
        self._stamp_only()
        self.sync_meta()

    def _stamp_only(self):
        try:
            self.mtime = os.stat(str(self.path)).st_mtime_ns
            self._missing = False
        except OSError:
            self.mtime = None

    def set_buffer(self, content, dirty=True):
        """Replace the text (restoring unsaved work from the session)."""
        t = self.text
        t.delete("1.0", "end")
        t.insert("1.0", content)
        t.edit_reset()
        t.edit_modified(dirty)

    def check_disk(self):
        diskwatch.check(self)

    def reload(self):
        diskwatch.reload(self)

    def set_path(self, path):
        self.path = Path(os.path.abspath(str(path)))
        self.highlighter.set_lexer(self.app.styler.lexer_for(self.path))
        self.sync_meta()
        self.schedule_check(0)

    def save_to(self, path):
        fileio.write_file(path, self.get_content(), self.encoding, self.newline)
        self.text.edit_modified(False)
        if self.path is None or Path(os.path.abspath(str(path))) != self.path:
            self.set_path(path)
        else:
            self.schedule_check(0)
        self._stamp()

    # ----- view -------------------------------------------------------
    def goto(self, line, col=0):
        t = self.text
        idx = "%d.%d" % (max(1, line), max(0, col))
        t.tag_remove("sel", "1.0", "end")
        t.mark_set("insert", idx)
        t.see(idx)
        t.focus_set()

    def view_state(self):
        t = self.text
        state = {"cursor": t.index("insert"), "top": t.index("@0,0"),
                 "xview": round(t.xview()[0], 4)}
        rng = t.tag_ranges("sel")
        if rng:
            state["sel"] = [str(rng[0]), str(rng[1])]
        return state

    def restore_view(self, cursor, top, sel=None, xview=None):
        def apply():
            t = self.text
            try:
                if cursor:
                    t.mark_set("insert", cursor)
                if isinstance(sel, (list, tuple)) and len(sel) == 2:
                    t.tag_remove("sel", "1.0", "end")
                    t.tag_add("sel", sel[0], sel[1])
                if top:
                    t.yview(top)
                if isinstance(xview, (int, float)):
                    t.xview_moveto(xview)
            except tk.TclError:
                pass
            self.gutter.schedule()
            self.highlighter.schedule_view()
        self.after(60, apply)

    def set_wrap(self, on):
        self.text.configure(wrap="word" if on else "none")
        if on:
            self.hsb.grid_remove()
        else:
            self.hsb.grid()
        self.gutter.schedule()

    def update_tabstops(self):
        font = self.app.fonts["normal"]
        self.text.configure(tabs=(font.measure(" ") * self.app.settings["tab_size"],))

    def on_shown(self):
        self.highlighter.schedule_view()
        self.gutter.schedule()

    def raise_overlays(self):
        t = self.text
        for tag in ("found", "problem_warning", "problem_error", "sel"):
            t.tag_raise(tag)
        for s in [self] + self.siblings():
            t.tag_lower(s._curtag)

    def _on_yscroll(self, first, last):
        self.vsb.set(first, last)
        self.gutter.schedule()
        self.highlighter.schedule_view()

    def _on_change(self, event=None):
        self.highlighter.on_edit()
        self.gutter.schedule()
        self._schedule_cursor()
        self.schedule_check()
        for s in self.siblings():   # the other views show the same text
            s.highlighter.on_edit()
            s.gutter.schedule()
            s._schedule_cursor()

    _last_focus = False

    def _refresh_curlines(self):
        for s in [self] + self.siblings():
            s._last_focus = s is self
            s._schedule_cursor()

    def _schedule_cursor(self):
        if self._cursor_job is None:
            self._cursor_job = self.after_idle(self._update_cursor)

    def _update_cursor(self):
        self._cursor_job = None
        try:
            t = self.text
            t.tag_remove(self._curtag, "1.0", "end")
            # tags are shared by split views: then only the focused view marks its line
            if self._last_focus or not self.siblings():
                t.tag_add(self._curtag, "insert linestart", "insert lineend+1c")
        except tk.TclError:
            return
        self.gutter.schedule()
        self.app.on_cursor_moved(self)

    # ----- syntax checking --------------------------------------------
    def schedule_check(self, delay=None):
        if self._check_job is not None:
            self.after_cancel(self._check_job)
            self._check_job = None
        if self.app.checkers.checker_for(self.path) is None:
            if self.problems:
                self.set_problems([])
            return
        if delay is None:
            delay = self.app.settings["check_delay_ms"]
        self._check_job = self.after(delay, self._run_check)

    def _run_check(self):
        self._check_job = None
        self._check_gen += 1
        self.app.checkers.request(self.uid, self._check_gen, self.get_content(),
                                  str(self.path))

    def on_check_result(self, gen, problems):
        if gen == self._check_gen:
            self.set_problems(problems)

    def set_problems(self, problems):
        t = self.text
        t.tag_remove("problem_error", "1.0", "end")
        t.tag_remove("problem_warning", "1.0", "end")
        last = int(t.index("end-1c").split(".")[0])
        markers, clean = {}, []
        for p in problems:
            line = min(max(1, p["line"]), last)
            p = dict(p, line=line)
            clean.append(p)
            if markers.get(line) != "error":
                markers[line] = p["severity"]
            start, end = self._problem_range(line, p["col"])
            if start:
                t.tag_add("problem_" + p["severity"], start, end)
        self.problems = clean
        self.gutter.markers = markers
        self.gutter.schedule()
        for s in self.siblings():   # problem tags are shared; markers are per view
            s.problems, s.gutter.markers = list(clean), dict(markers)
            s.gutter.schedule()
        self.app.on_problems_changed(self)

    def _problem_range(self, line, col):
        t = self.text
        length = int(t.index("%d.end" % line).split(".")[1])
        if length == 0:
            return None, None
        c = col - 1
        if c < 0 or c > length:
            return "%d.0" % line, "%d.end" % line
        c = min(c, length - 1)
        start = "%d.%d" % (line, c)
        end = t.index(start + " wordend")
        if t.compare(end, "<=", start) or t.get(start).isspace():
            end = t.index(start + "+1c")
        if int(end.split(".")[0]) != line:
            end = "%d.end" % line
        return start, end

    def problem_message(self, line):
        msgs = [p["msg"] for p in self.problems if p["line"] == line]
        return msgs[0] if msgs else ""
