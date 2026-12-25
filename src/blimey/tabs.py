"""Tab and file operations, mixed into BlimeyApp."""
import os
from tkinter import filedialog, messagebox

from . import fileio
from .log import log
from .paths import SETTINGS_FILE
from .textview import EditorTab

BIG_FILE = 20 * 1024 * 1024


def _same(a, b):
    return os.path.normcase(os.path.abspath(str(a))) == os.path.normcase(os.path.abspath(str(b)))


class TabsMixin:
    # ----- queries ----------------------------------------------------
    def all_tabs(self):
        return [t for p in self.layout.all_panes() for t in p.tabs()]

    def visible_tabs(self):
        return [p.current() for p in self.layout.all_panes() if p.current() is not None]

    def current_tab(self):
        pane = self.layout.active
        tab = pane.current() if pane else None
        if tab is None:
            for p in self.layout.all_panes():
                if p.current() is not None:
                    return p.current()
        return tab

    def find_tab(self, path):
        for t in self.all_tabs():
            if t.path is not None and _same(t.path, path):
                return t
        return None

    def _initial_dir(self):
        tab = self.current_tab()
        if tab is not None and tab.path is not None:
            return str(tab.path.parent)
        if self.sidebar.root_path is not None:
            return str(self.sidebar.root_path)
        return os.path.expanduser("~")

    # ----- open/new ---------------------------------------------------
    def new_file(self, pane=None, focus=True):
        pane = pane or self.layout.active
        tab = EditorTab(pane.body, self)
        pane.add(tab, select=focus)
        if focus:
            self.focus_tab(tab)
        return tab

    def open_dialog(self):
        paths = filedialog.askopenfilenames(parent=self.root, initialdir=self._initial_dir())
        for p in paths or ():
            self.open_file(p)

    def open_file(self, path, pane=None, focus=True, remember=True):
        path = os.path.abspath(str(path))
        existing = self.find_tab(path)
        if existing is not None:
            if focus:
                self.focus_tab(existing)
            return existing
        if not os.path.isfile(path):
            messagebox.showerror("Open", "File not found:\n%s" % path, parent=self.root)
            self.recent = [p for p in self.recent if not _same(p, path)]
            return None
        try:
            size = os.path.getsize(path)
        except OSError:
            size = 0
        if size > BIG_FILE and not messagebox.askyesno(
                "Open", "This file is %d MB. Open anyway?" % (size // 2 ** 20), parent=self.root):
            return None
        if fileio.looks_binary(path) and not messagebox.askyesno(
                "Open", "%s looks like a binary file. Open anyway?" % os.path.basename(path),
                parent=self.root):
            return None
        pane = pane or self.layout.active
        cur = pane.current()
        reuse = cur if (focus and cur is not None and cur.is_pristine()) else None
        tab = reuse or EditorTab(pane.body, self)
        try:
            tab.load(path)
        except (OSError, UnicodeError) as e:
            log.warning("Open failed for %s: %s", path, e)
            messagebox.showerror("Open", "Could not open file:\n%s" % e, parent=self.root)
            if reuse is None:
                tab.destroy()
            return None
        if reuse is None:
            pane.add(tab, select=focus)
        else:
            pane.set_title(tab)
        if remember:
            self.add_recent(path)
        if focus:
            self.focus_tab(tab)
        return tab

    def focus_tab(self, tab):
        if tab.pane is None:
            return
        self.layout.set_active(tab.pane)
        tab.pane.select(tab)
        tab.text.focus_set()
        if tab.pane.window is not None:
            tab.pane.window.refresh_title()
        self.refresh_title()
        self.update_status()

    # ----- save -------------------------------------------------------
    def save(self, tab=None):
        tab = tab or self.current_tab()
        if tab is None:
            return False
        if tab.path is None:
            return self.save_as(tab)
        return self._write(tab, tab.path)

    def save_as(self, tab=None):
        tab = tab or self.current_tab()
        if tab is None:
            return False
        path = filedialog.asksaveasfilename(parent=self.root, initialdir=self._initial_dir(),
                                            initialfile=tab.name())
        if not path:
            return False
        return self._write(tab, path)

    def _write(self, tab, path):
        try:
            tab.save_to(path)
        except UnicodeEncodeError:
            if not messagebox.askyesno(
                    "Save", "The text cannot be saved as %s.\nSave as UTF-8 instead?"
                    % tab.encoding, parent=self.root):
                return False
            tab.encoding = "utf-8"
            return self._write(tab, path)
        except OSError as e:
            messagebox.showerror("Save", "Could not save file:\n%s" % e, parent=self.root)
            return False
        if tab.pane is not None:
            tab.pane.set_title(tab)
        self.add_recent(path)
        self.refresh_title()
        self.update_status()
        if _same(path, SETTINGS_FILE):
            self.set_status("Settings saved — restart Blimey to apply them.", 8000)
        else:
            self.set_status("Saved %s" % os.path.basename(str(path)))
        return True

    def save_all(self):
        for t in self.all_tabs():
            if t.dirty and not self.save(t):
                return False
        return True

    # ----- close ------------------------------------------------------
    def close_tab(self, tab=None):
        tab = tab or self.current_tab()
        if tab is None:
            return True
        others = tab.siblings()
        if tab.dirty and not others:
            self.focus_tab(tab)
            ans = messagebox.askyesnocancel(
                "Unsaved changes", "Save changes to %s before closing?" % tab.name(),
                parent=self.root)
            if ans is None or (ans and not self.save(tab)):
                return False
        pane = tab.pane
        if others:
            others[0].schedule_check(0)   # results went to this view; ask again
        else:
            self.checkers.cancel(tab.uid)
        if pane is not None:
            pane.remove(tab)
        tab.destroy()
        self.problems.refresh()
        nxt = pane.current() if pane is not None else None
        if nxt is not None and pane is self.layout.active:
            self.focus_tab(nxt)
        if pane is not None:
            self.pane_emptied(pane)
        self.refresh_title()
        self.update_status()
        return True

    def pane_emptied(self, pane):
        """Detached windows disappear when their last tab leaves."""
        if pane.window is not None and not pane.tabs() and pane.window in self.windows:
            pane.window.destroy()

    # ----- external changes ---------------------------------------------
    def check_disk(self, tabs=None):
        if self._disk_busy:
            return
        self._disk_busy = True
        try:
            for t in tabs if tabs is not None else self.visible_tabs():
                if t.winfo_exists():
                    t.check_disk()
        finally:
            self._disk_busy = False

    def close_others(self, keep):
        for t in keep.pane.tabs() if keep.pane else []:
            if t is not keep and not self.close_tab(t):
                return

    def close_all(self):
        for t in self.all_tabs():
            if not self.close_tab(t):
                return False
        return True

    # ----- recent files -----------------------------------------------
    def add_recent(self, path):
        path = os.path.abspath(str(path))
        self.recent = [path] + [p for p in self.recent if not _same(p, path)]
        del self.recent[self.settings["max_recent"]:]

    def fill_recent_menu(self, menu):
        menu.delete(0, "end")
        if not self.recent:
            menu.add_command(label="(empty)", state="disabled")
            return
        for p in self.recent:
            menu.add_command(label=p, command=lambda p=p: self.open_file(p))
        menu.add_separator()
        menu.add_command(label="Clear Recent", command=lambda: setattr(self, "recent", []))

    # ----- navigation -------------------------------------------------
    def next_tab(self, delta):
        pane = self.layout.active
        tabs = pane.tabs() if pane else []
        cur = pane.current() if pane else None
        if len(tabs) > 1 and cur in tabs:
            self.focus_tab(tabs[(tabs.index(cur) + delta) % len(tabs)])

    def move_tab_by(self, delta):
        tab = self.current_tab()
        panes = self.layout.all_panes()
        if tab is None or len(panes) < 2:
            self.set_status("Only one pane — choose a layout from the Layout menu.")
            return
        i = panes.index(tab.pane)
        self.layout.move_tab(tab, panes[(i + delta) % len(panes)])

    def detach_current(self):
        tab = self.current_tab()
        if tab is not None:
            self.layout.detach_tab(tab)

    def fill_move_menu(self, menu):
        self.layout.fill_move_menu(menu, self.current_tab())
