"""The "Context:" picker of the chat window: what is sent with each message -
the current file, the selection, the whole project, one folder, or nothing.
Kept per project (project.json: ctx_scope, ctx_folder)."""
import os
from tkinter import filedialog

CHOOSE = "Choose folder…"


def current(panel):
    """(scope, folder) for context.editor_context."""
    d = panel.project.data if panel.project else {}
    scope, folder = d.get("ctx_scope", "file"), d.get("ctx_folder")
    if scope in ("project", "folder") and not (panel.project and panel.project.folder):
        scope = "file"
    if scope == "folder" and not folder:
        scope = "project"
    return scope, folder


def _choices(panel):
    has_project = bool(panel.project and panel.project.folder)
    out = [("file", None, "Current file"), ("selection", None, "Selection")]
    if has_project:
        out.append(("project", None, "Whole project"))
        folder = panel.project.data.get("ctx_folder")
        if folder:
            out.append(("folder", folder, "Folder: %s" % folder))
        out.append(("choose", None, CHOOSE))
    out.append(("none", None, "Nothing"))
    return out


def refresh(panel):
    choices = _choices(panel)
    panel.ctx_box.configure(values=[c[2] for c in choices])
    scope, folder = current(panel)
    for s, f, label in choices:
        if s == scope and (s != "folder" or f == folder):
            panel.ctx_var.set(label)
            return
    panel.ctx_var.set(choices[0][2])


def _store(panel, scope, folder=None):
    panel.project.data["ctx_scope"] = scope
    if folder is not None:
        panel.project.data["ctx_folder"] = folder
    panel.project.save()
    refresh(panel)


def chosen(panel, event=None):
    label = panel.ctx_var.get()
    for s, f, lab in _choices(panel):
        if lab != label:
            continue
        if s == "choose":
            d = filedialog.askdirectory(parent=panel.win, title="Folder to send as context",
                                        initialdir=panel.project.folder)
            if d:
                use_folder(panel, d)
            else:
                refresh(panel)
        else:
            _store(panel, s, f)
        return


def use_folder(panel, path):
    """Also used by the sidebar's right-click menu."""
    panel.sync_project()
    root = panel.project.folder
    if not root:
        return
    rel = os.path.relpath(os.path.realpath(path), os.path.realpath(root))
    if rel.startswith(".."):
        panel.set_status("That folder is outside the project.", error=True)
        refresh(panel)
        return
    if rel == ".":
        _store(panel, "project")
    else:
        _store(panel, "folder", rel.replace(os.sep, "/"))
    panel.set_status("Context: %s" % panel.ctx_var.get())
