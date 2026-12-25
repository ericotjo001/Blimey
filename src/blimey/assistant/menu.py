"""The "Ollama" menu on the menu bar: the core assistant commands only."""
import tkinter as tk

from . import actions, projects


def build(app, mb, item):
    """`item(menu, label, func, key=None, shift=False, ...)` is menus.build's helper
    (adds the entry and binds its shortcut)."""
    p = app.assistant
    m = tk.Menu(mb, tearoff=0)
    m.add_command(label="New Project…", command=lambda: projects.new_project(p))
    m.add_command(label="Open Project…", command=lambda: projects.open_project(p))
    m.add_separator()
    item(m, "Chat Window", p.toggle, "l")
    m.add_command(label="New Chat", command=p.new_chat)
    m.add_separator()
    m.add_command(label="Undo Last AI Changes", command=lambda: actions.undo_changes(p))
    m.add_command(label="Reset Project AI…", command=lambda: actions.reset_project(p))
    m.add_separator()
    models = tk.Menu(m, tearoff=0, postcommand=lambda: fill_models(p, models))
    m.add_cascade(label="Model", menu=models)
    m.add_command(label="Settings…", command=lambda: actions.settings_dialog(p))
    mb.add_cascade(label="Ollama", menu=m)
    return m


def fill_models(p, menu):
    menu.delete(0, "end")
    current = p.settings.get("model")
    for name in p.models:
        menu.add_command(label=("✓ " if name == current else "    ") + name,
                         command=lambda n=name: p.set_model(n))
    if not p.models:
        menu.add_command(label="(no models loaded - click Refresh)", state="disabled")
    menu.add_separator()
    menu.add_command(label="Refresh List", command=p.refresh_models)
