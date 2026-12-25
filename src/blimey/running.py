"""Run the current file with the chosen engine (Ctrl+B); Tools > Engine and
Tools > Directory. Mixed into BlimeyApp."""
from pathlib import Path
from tkinter import filedialog

from . import engines
from .paths import TMP_DIR, ensure_dir

RUNNABLE = (".py", ".pyw")


class RunMixin:
    # ----- engine -------------------------------------------------------
    def engine(self):
        """(path, description) of the engine used by Ctrl+B."""
        stored = self.session.get("engine")
        if isinstance(stored, str) and stored:
            p = engines.resolve(stored)
            if p.exists():
                return p, "chosen"
        return engines.setup_default()

    def set_engine(self, path):
        self.session["engine"] = engines.to_stored(path) if path else None
        p, _src = self.engine()
        self.set_status("Engine: %s" % p)

    def choose_engine(self):
        from .enginedlg import EngineDialog
        EngineDialog(self)

    def fill_engine_menu(self, menu):
        p, src = self.engine()
        menu.delete(0, "end")
        menu.add_command(label="Current: %s  (%s)" % (p, src), state="disabled")
        menu.add_separator()
        menu.add_command(label="Choose Engine…", command=self.choose_engine)
        menu.add_command(label="Reset to Setup Default", command=lambda: self.set_engine(None))

    # ----- run directory ------------------------------------------------------
    def fixed_run_dir(self):
        """The directory chosen in Tools > Directory, or None (= file's folder)."""
        stored = self.session.get("run_dir")
        if isinstance(stored, str) and stored:
            p = engines.resolve(stored)
            if p.is_dir():
                return p
        return None

    def run_dir(self, tab=None):
        """Where code runs: the fixed directory if one is chosen, else the
        folder of the file (untitled: the sidebar folder, else the user's home)."""
        fixed = self.fixed_run_dir()
        if fixed is not None:
            return fixed
        tab = tab or self.current_tab()
        if tab is not None and tab.path is not None:
            return tab.path.parent
        root = getattr(self.sidebar, "root_path", None)
        return root if root else Path.home()

    def choose_run_dir(self):
        d = filedialog.askdirectory(parent=self.root, initialdir=str(self.run_dir()),
                                    title="Directory to run code from")
        if d:
            self.session["run_dir"] = engines.to_stored(d)
            self.set_status("Run directory: %s" % d)

    def reset_run_dir(self):
        self.session["run_dir"] = None
        self.set_status("Run directory: %s" % self.run_dir())

    def fill_dir_menu(self, menu):
        menu.delete(0, "end")
        fixed = self.fixed_run_dir()
        menu.add_command(label="Current: %s" % (fixed if fixed else "the file's folder (default)"),
                         state="disabled")
        menu.add_separator()
        menu.add_command(label="Choose Directory…", command=self.choose_run_dir)
        menu.add_command(label="Reset to File's Folder", command=self.reset_run_dir,
                         state="normal" if fixed else "disabled")
        menu.add_command(label="Show in File Manager",
                         command=lambda: self.sidebar.reveal(str(self.run_dir())))

    # ----- OS helpers (tab context menu) -------------------------------------------
    def os_action(self, what, tab):
        from . import osopen
        if tab.path is None:
            return
        if what == "browser" and tab.dirty:
            self.save(tab)
        try:
            (osopen.reveal if what == "reveal" else osopen.open_in_browser)(tab.path)
        except Exception as e:
            self.set_status("Could not open: %s" % e, 6000)

    # ----- run / stop -----------------------------------------------------------
    def run_current(self):
        tab = self.current_tab()
        if tab is None:
            return
        if tab.path is not None and tab.path.suffix.lower() not in RUNNABLE:
            self.set_status("Ctrl+B runs Python files (.py). This is %s." % tab.language(), 6000)
            return
        if tab.path is None:  # untitled: run a copy kept in states/tmp
            target = ensure_dir(TMP_DIR) / ("untitled_%d.py" % tab.uid)
            try:
                with open(str(target), "w", encoding="utf-8") as f:
                    f.write(tab.get_content())
            except OSError as e:
                self.set_status("Could not write temp file: %s" % e)
                return
        else:
            if tab.dirty and not self.save(tab):
                return
            target = tab.path
        engine, _src = self.engine()
        cwd = self.run_dir(tab)
        self.show_console()
        self.runner.start([str(engine), "-u", str(target)], str(cwd),
                          "%s  —  %s" % (tab.name(), Path(engine).name))

    def stop_run(self):
        if not self.runner.stop():
            self.set_status("Nothing is running.")

    def show_console(self):
        if not self.show_problems:
            self.toggle_problems()
        self.panel.select(self.console.frame)

    def show_problems_tab(self):
        if not self.show_problems:
            self.toggle_problems()
        self.panel.select(self.problems.frame)

