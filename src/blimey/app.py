"""Main application window."""
import os
import platform
import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox, ttk

from . import VERSION, dialogs, dnd, editing, menus, session, settings, theme
from .highlight import HAVE_PYGMENTS, Styler
from .layout import LayoutManager
from .log import log
from .console import Console, Runner
from .paths import app_title, icon_dir, wm_class, CHECKERS_DIR, IS_MAC, IS_WIN, LOG_FILE, ROOT
from .plugins import PluginManager
from .problems import ProblemsPanel
from .running import RunMixin
from .sidebar import Sidebar
from .statusbar import StatusBar
from .tabs import TabsMixin

MONO_FONTS = ["JetBrains Mono", "Cascadia Mono", "Consolas", "SF Mono", "Menlo", "Monaco",
              "DejaVu Sans Mono", "Ubuntu Mono", "Liberation Mono", "Noto Sans Mono",
              "Courier New"]


class BlimeyApp(TabsMixin, RunMixin):
    def __init__(self, files=()):
        self.root = tk.Tk(className=wm_class())
        self.root.withdraw()
        self.root.title(app_title())
        self.root.report_callback_exception = self._on_tk_error
        self._set_icon()
        self.root.after_idle(lambda: self.taskbar_identity(self.root))
        if dnd.enable(self):
            dnd.register(self.root)
        self.is_windows = IS_WIN
        self.settings = settings.load_settings()
        self.session = settings.load_session()
        self.recent = [p for p in self.session.get("recent", []) if isinstance(p, str)]
        self._make_fonts()
        self.styler = Styler(self.settings["pygments_style"], self.fonts)
        self.palette = theme.make_palette(*self.styler.colors())
        theme.apply(self.root, self.palette)
        wrap = self.session.get("word_wrap", self.settings["word_wrap"])
        self.word_wrap = tk.BooleanVar(value=bool(wrap))
        self.show_sidebar = bool(self.session.get("sidebar", True))
        self.show_problems = bool(self.session.get("problems", True))
        self.checkers = PluginManager(self.root, CHECKERS_DIR, self._on_check_result)
        self.find_dialog = None
        self.windows = []
        self._disk_busy = False
        self._disk_job = None
        self.runner = Runner(self)
        self._build_ui()
        self.layout = LayoutManager(self, self.editor_area)
        self.menubar = menus.build(self)
        self.root.protocol("WM_DELETE_WINDOW", self.quit)
        if IS_MAC:
            self.root.createcommand("tk::mac::Quit", self.quit)
            self.root.createcommand("::tk::mac::OpenDocument", self._open_documents)
        session.restore(self)
        self._open_documents(*files)
        if not self.all_tabs():
            self.new_file()
        self.root.deiconify()
        self.layout.apply_sashes(self.session.get("sashes"))
        if (self.session.get("assistant") or {}).get("visible"):
            self.root.after_idle(lambda: self.assistant.show(focus=False))
        self.root.bind_all("<FocusIn>", self._on_focus_in, add="+")
        self.root.bind_all("<ButtonPress>", self._on_focus_in, add="+")

    # ----- setup ------------------------------------------------------
    def _make_fonts(self):
        family = self.settings["font_family"]
        if not family:
            available = set(tkfont.families(self.root))
            family = next((f for f in MONO_FONTS if f in available), None)
            if family is None:
                family = tkfont.nametofont("TkFixedFont").actual("family")
        size = self.session.get("font_size")
        if not isinstance(size, int) or not 6 <= size <= 72:
            size = self.settings["font_size"]
        self.fonts = {
            "normal": tkfont.Font(self.root, family=family, size=size),
            "bold": tkfont.Font(self.root, family=family, size=size, weight="bold"),
            "italic": tkfont.Font(self.root, family=family, size=size, slant="italic"),
            "bolditalic": tkfont.Font(self.root, family=family, size=size,
                                      weight="bold", slant="italic"),
        }

    def taskbar_identity(self, top):
        from .taskbar import apply_identity
        apply_identity(self, top)

    def _set_icon(self):
        try:
            self._icons = [tk.PhotoImage(master=self.root, file=str(icon_dir() / name))
                           for name in ("icon-256.png", "icon-64.png", "icon-32.png",
                                        "icon-16.png")]
            self.root.iconphoto(True, *self._icons)  # default for every window
        except tk.TclError as e:
            log.info("Window icon not set: %s", e)

    def _build_ui(self):
        self.status = StatusBar(self.root, self)
        self.status.frame.pack(side="bottom", fill="x")
        self.main_pw = ttk.PanedWindow(self.root, orient="horizontal")
        self.main_pw.pack(side="top", fill="both", expand=True)
        self.sidebar = Sidebar(self.main_pw, self)
        self.right_pw = ttk.PanedWindow(self.main_pw, orient="vertical")
        self.editor_area = ttk.Frame(self.right_pw, style="Editor.TFrame")
        # Bottom "problem panel": Problems + Console tabs (Ctrl+J toggles it)
        self.panel = ttk.Notebook(self.right_pw)
        self.problems = ProblemsPanel(self.panel, self, on_count=self._on_problem_count)
        self.console = Console(self.panel, self)
        self.panel.add(self.problems.frame, text="Problems")
        self.panel.add(self.console.frame, text="Console")
        if self.session.get("panel_tab") == "console":
            self.panel.select(self.console.frame)
        self.right_pw.add(self.editor_area, weight=1)
        if self.show_problems:
            self.right_pw.add(self.panel, weight=0)
        if self.show_sidebar:
            self.main_pw.add(self.sidebar.frame, weight=0)
        self.main_pw.add(self.right_pw, weight=1)
        # Ollama assistant (own window; Ollama menu)
        from .assistant.panel import AssistantPanel
        self.assistant = AssistantPanel(self.root, self)

    def _open_documents(self, *paths):
        for p in paths:
            if os.path.isdir(p):
                self.open_folder(p)
            else:
                self.open_file(p)

    def _on_focus_in(self, event=None):
        """Coming back to the editor (or into a pane): pick up changes on disk."""
        if self._disk_job is None:
            self._disk_job = self.root.after(150, self._run_disk_check)

    def _run_disk_check(self):
        self._disk_job = None
        self.check_disk()

    def run(self):
        self.root.mainloop()

    def _on_tk_error(self, exc, val, tb):
        log.error("Unhandled UI error", exc_info=(exc, val, tb))
        try:
            self.set_status("Internal error: %s (details in states/blimey.log)" % val, 8000)
        except Exception:
            pass

    # ----- callbacks from tabs/panes ------------------------------------
    def on_dirty_changed(self, tab):
        for t in [tab] + tab.siblings():
            if t.pane is not None:
                t.pane.set_title(t)
        self.refresh_title()

    def on_cursor_moved(self, tab):
        if tab is self.current_tab():
            self.update_status()

    def on_tab_focus(self, tab):
        if tab.pane is not None:
            self.layout.set_active(tab.pane)
        self.refresh_title()
        self.update_status()

    def on_pane_tab_changed(self, pane, tab):
        if pane.window is not None:
            pane.window.refresh_title()
        self.root.after_idle(lambda: self.check_disk([tab]))
        if pane is self.layout.active:
            tab.text.focus_set()
        if self.find_dialog is not None and self.find_dialog.win.winfo_viewable():
            self.find_dialog.mark_all()
        self.refresh_title()
        self.update_status()

    def on_problems_changed(self, tab):
        self.problems.refresh()
        self.update_status()

    def _on_check_result(self, uid, gen, problems):
        for tab in self.all_tabs():
            if tab.uid == uid and tab._check_gen == gen:   # the view that asked
                tab.on_check_result(gen, problems)
                return

    # ----- status/title -----------------------------------------------
    def refresh_title(self):
        tab = self.current_tab()
        if tab is None:
            self.root.title(app_title())
        else:
            where = " — %s" % tab.path.parent if tab.path else ""
            self.root.title("%s%s — %s" % (tab.display_title(), where, app_title()))

    def update_status(self):
        tabs = self.all_tabs()
        tabs = list({t.uid: t for t in tabs}.values())   # split views: count once
        errors = sum(1 for t in tabs for p in t.problems if p["severity"] == "error")
        warnings = sum(1 for t in tabs for p in t.problems if p["severity"] == "warning")
        self.status.update(self.current_tab(), errors, warnings)

    def set_status(self, text, ms=4000):
        self.status.flash(text, ms)

    # ----- edit commands ----------------------------------------------
    def _focused_text(self):
        w = self.root.focus_get()
        if isinstance(w, tk.Text):
            return w
        tab = self.current_tab()
        return tab.text if tab is not None else None

    def undo(self):
        t = self._focused_text()
        try:
            t and t.edit_undo()
        except tk.TclError:
            pass

    def redo(self):
        t = self._focused_text()
        try:
            t and t.edit_redo()
        except tk.TclError:
            pass

    def select_all(self):
        t = self._focused_text()
        if t is not None:
            t.tag_add("sel", "1.0", "end-1c")
            t.mark_set("insert", "end-1c")

    def virtual(self, event):
        w = self.root.focus_get()
        if w is not None:
            w.event_generate(event)

    def indent(self):
        tab = self.current_tab()
        if tab is not None:
            editing.indent_lines(tab)

    def dedent(self):
        tab = self.current_tab()
        if tab is not None:
            editing.dedent_lines(tab)

    def copy_text(self, text):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.set_status("Copied to clipboard")

    def show_find(self, replace=False):
        if self.find_dialog is None:
            self.find_dialog = dialogs.FindDialog(self)
        self.find_dialog.show(replace)

    def find_next(self):
        if self.find_dialog is None or not self.find_dialog.find_var.get():
            return self.show_find()
        self.find_dialog.find_next()

    def find_prev(self):
        if self.find_dialog is None or not self.find_dialog.find_var.get():
            return self.show_find()
        self.find_dialog.find_prev()

    def goto_line(self):
        dialogs.ask_goto_line(self)

    # ----- view -------------------------------------------------------
    def toggle_sidebar(self):
        if self.show_sidebar:
            self.main_pw.forget(self.sidebar.frame)
        else:
            self.main_pw.insert(0, self.sidebar.frame, weight=0)
        self.show_sidebar = not self.show_sidebar

    def _on_problem_count(self, count):
        self.panel.tab(self.problems.frame, text="Problems (%d)" % count if count else "Problems")

    def toggle_problems(self):
        if self.show_problems:
            self.right_pw.forget(self.panel)
        else:
            self.right_pw.add(self.panel, weight=0)
        self.show_problems = not self.show_problems

    def apply_wrap(self):
        for t in self.all_tabs():
            t.set_wrap(self.word_wrap.get())

    def wheel_zoom(self, event):
        """Ctrl + mouse wheel (Cmd on macOS also works)."""
        if event.num == 4:
            step = 1
        elif event.num == 5:
            step = -1
        else:
            step = 1 if event.delta > 0 else -1 if event.delta < 0 else 0
        now = event.time or 0
        if step and abs(now - getattr(self, "_last_wheel", -999)) > 40:
            self._last_wheel = now
            self.zoom(step)
        return "break"

    def zoom(self, delta):
        size = self.fonts["normal"].cget("size")
        size = self.settings["font_size"] if delta == 0 else max(6, min(72, size + delta))
        for f in self.fonts.values():
            f.configure(size=size)
        for t in self.all_tabs():
            t.update_tabstops()
            t.highlighter.invalidate()
            t.gutter.schedule()
        self.set_status("Font size %d" % size, 1500)

    def move_lines(self, delta):
        tab = self.current_tab()
        if tab is not None:
            from . import editing
            editing.move_lines(tab, delta)

    def set_layout(self, rows, cols):
        self.layout.build(rows, cols)

    def split_view(self, tab=None):
        """Open a second view of the current file in the next pane (Sublime's
        "New View into File"): both views edit the same text and stay in sync."""
        tab = tab or self.current_tab()
        if tab is None:
            return
        if len(self.layout.panes) < 2:
            uid, cursor = tab.uid, tab.view_state()
            self.set_layout(1, 2)       # rebuilds the panes (new tab objects)
            tab = next((t for t in self.all_tabs() if t.uid == uid), None)
            if tab is None:
                return
        panes = self.layout.panes
        i = panes.index(tab.pane) if tab.pane in panes else -1
        target = panes[(i + 1) % len(panes)]
        new = tab.clone_into(target)
        target.add(new, select=True)
        self.focus_tab(new)
        self.problems.refresh()
        self.set_status("Split view: %s is open in two panes; edits show in both." % tab.name())

    def custom_layout(self):
        d = dialogs.GridDialog(self.root, self.layout.rows, self.layout.cols)
        if d.result:
            self.set_layout(*d.result)

    # ----- folder -----------------------------------------------------
    def open_folder_dialog(self):
        from tkinter import filedialog
        d = filedialog.askdirectory(parent=self.root, initialdir=self._initial_dir())
        if d:
            self.open_folder(d)

    def open_folder(self, path):
        self.sidebar.set_folder(path)
        if not self.show_sidebar:
            self.toggle_sidebar()
        if self.assistant.visible:
            self.assistant.sync_project()

    def close_folder(self):
        self.sidebar.set_folder(None)
        if self.assistant.visible:
            self.assistant.sync_project()

    # ----- tools ------------------------------------------------------
    def check_now(self):
        tab = self.current_tab()
        if tab is None:
            return
        if self.checkers.checker_for(tab.path) is None:
            self.set_status("No checker for this file type.")
        tab.schedule_check(0)

    def reload_checkers(self):
        loaded = self.checkers.reload()
        for t in self.all_tabs():
            t.schedule_check(0)
        self.set_status("Loaded %d checker(s): %s" % (
            len(loaded), ", ".join(c.name for c in loaded) or "none"))

    def open_settings(self):
        self.open_file(settings.ensure_settings_file())

    def open_log(self):
        if LOG_FILE.exists():
            self.open_file(LOG_FILE)
        else:
            self.set_status("No log file yet.")

    def about(self):
        try:
            import pygments
            pyg = pygments.__version__
        except Exception:
            pyg = "not available"
        messagebox.showinfo("About " + app_title(), app_title() + " " + VERSION + " \u2014 portable Python text editor\n\n"
                            "Python %s (%s)\nTk %s\nPygments %s%s\nCheckers: %s\n\n%s" % (
                                platform.python_version(), sys.executable,
                                self.root.tk.call("info", "patchlevel"), pyg,
                                "" if HAVE_PYGMENTS else " (highlighting off)",
                                ", ".join(c.name for c in self.checkers.checkers) or "none",
                                "Main folder: %s" % ROOT), parent=self.root)

    # ----- quit -------------------------------------------------------
    def quit(self):
        dirty = list({t.uid: t for t in self.all_tabs() if t.dirty}.values())
        if dirty and not self.settings["hot_exit"]:
            names = ", ".join(t.name() for t in dirty[:5]) + (", …" if len(dirty) > 5 else "")
            ans = messagebox.askyesnocancel(
                "Unsaved changes", "Save changes before quitting?\n\n%s" % names,
                parent=self.root)
            if ans is None:
                return
            if ans:
                for t in dirty:
                    if not self.save(t):
                        return
        self.assistant.stop()
        try:
            session.save(self)
        except Exception:
            log.exception("Saving session failed")
        self.runner.stop(quiet=True)
        self.root.destroy()
