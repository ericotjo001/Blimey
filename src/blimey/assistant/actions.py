"""Ollama menu actions: code-block buttons, undo AI changes, reset, settings."""
import tkinter as tk
from tkinter import messagebox

from . import store


def _target(panel):
    tab = panel.app.current_tab()
    if tab is None:
        panel.set_status("Open a file first.", error=True)
    return tab


def apply_code(panel, kind, code, lang):
    app = panel.app
    if kind == "copy":
        app.copy_text(code)
        return
    if kind == "new_tab":
        tab = app.new_file()
        if tab is None:
            tab = app.current_tab()
        if tab is not None:
            tab.text.insert("1.0", code)
            tab.text.mark_set("insert", "1.0")
        return
    tab = _target(panel)
    if tab is None:
        return
    t = tab.text
    if kind == "replace_file" and not messagebox.askyesno(
            "Replace File", "Replace the whole content of %s with this code block?\n"
            "(Ctrl+Z undoes it.)" % tab.name(), parent=app.root):
        return
    auto = t.cget("autoseparators")
    t.configure(autoseparators=False)   # the whole change = one undo step
    try:
        _apply(t, kind, code)
    finally:
        t.configure(autoseparators=auto)
    t.see("insert")
    t.focus_set()
    app.set_status("Applied code to %s (Ctrl+Z to undo)" % tab.name())


def _apply(t, kind, code):
    t.edit_separator()
    if kind == "insert":
        t.insert("insert", code)
    elif kind == "replace_sel":
        if t.tag_ranges("sel"):
            first = t.index("sel.first")
            t.delete("sel.first", "sel.last")
            t.insert(first, code)
        else:
            t.insert("insert", code)
    elif kind == "replace_file":
        t.delete("1.0", "end-1c")
        t.insert("1.0", code)
        t.mark_set("insert", "1.0")
    t.edit_separator()


def undo_changes(panel):
    from .agent import undo_last
    panel.sync_project()
    if not panel.project.folder:
        panel.set_status("No project open.", error=True)
        return
    done = undo_last(panel.app, panel.project)
    if done:
        panel.show(focus=False)
        panel.add_message({"role": "user", "tool": True,
                           "content": "The user undid your last file changes:\n" + done,
                           "display": "undone: " + done.replace("\n", ", ")})


def reset_project(panel):
    """Forget this project's chats, notes and undo history; files stay."""
    panel.sync_project()
    if not messagebox.askyesno(
            "Reset Project AI", "Reset the assistant for %s?\n\nAll chats, project notes "
            "and the AI undo history are deleted. Your files stay as they are; the "
            "assistant starts fresh and will have to look at them again." % panel.project.name,
            parent=panel.win):
        return
    if panel.stream is not None:
        panel.stop()
        panel.stream = None
    panel.project.reset()
    panel.sync_project(force=True)
    panel.set_status("Project AI state reset.")


def settings_dialog(panel):
    s = panel.settings
    top = tk.Toplevel(panel.app.root)
    top.title("Ollama Settings")
    top.transient(panel.win)
    fields = (("url", "Server URL"), ("temperature", "Temperature (0-1)"),
              ("num_ctx", "Context window (tokens)"), ("keep_alive", "Keep model loaded for"),
              ("max_file_chars", "Max characters of a file to send"),
              ("max_steps", "Max chained steps per message"))
    vars_ = {}
    for i, (key, label) in enumerate(fields):
        tk.Label(top, text=label, anchor="w").grid(row=i, column=0, sticky="w", padx=10, pady=4)
        v = tk.StringVar(value=str(s.get(key, "")))
        tk.Entry(top, textvariable=v, width=34).grid(row=i, column=1, padx=10, pady=4)
        vars_[key] = v

    def save():
        try:
            new = {"url": vars_["url"].get().strip() or store.DEFAULT_SETTINGS["url"],
                   "temperature": float(vars_["temperature"].get()),
                   "num_ctx": int(vars_["num_ctx"].get()),
                   "keep_alive": vars_["keep_alive"].get().strip(),
                   "max_file_chars": int(vars_["max_file_chars"].get()),
                   "max_steps": max(1, int(vars_["max_steps"].get()))}
        except ValueError:
            messagebox.showerror("Ollama Settings", "Temperature must be a number; context "
                                 "window, max characters and steps whole numbers.", parent=top)
            return
        s.update(new)
        panel.save_settings()
        top.destroy()
        panel.refresh_models()
    row = tk.Frame(top)
    row.grid(row=len(fields), column=0, columnspan=2, sticky="e", padx=10, pady=8)
    tk.Button(row, text="Cancel", command=top.destroy).pack(side="right")
    tk.Button(row, text="Save", command=save).pack(side="right", padx=6)
