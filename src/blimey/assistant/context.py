"""Builds what is sent to the model: a system prompt (role, project, project
notes = long-term memory, file list) plus the conversation, where the newest
user turn carries the editor context (current file, selection, problems).

The chat is stateful: every turn is saved, and the whole conversation is sent
again each time (trimmed to fit the context window). Older turns keep only
what the user typed; the bulky file/selection context is kept for the most
recent turns only."""
import os

from .agent import PROTOCOL

SKIP_DIRS = {".git", ".hg", ".svn", "__pycache__", "node_modules", ".venv", "venv", "env",
             ".mypy_cache", ".pytest_cache", ".idea", ".vscode", "dist", "build", ".tox"}
KEEP_CONTEXT_TURNS = 2

SYSTEM = """You are a careful coding assistant inside the Blimey text editor.
Project: {project}
Answer concisely. Do not invent files or APIs you have not seen; read them or
ask if something is missing."""
CHAT_ONLY = """When you change code, show complete, runnable code in fenced code
blocks with a language tag (```python ... ```). If you rewrite a whole file,
give the entire file in one block."""


def file_tree(folder, limit=300, depth=4):
    if not folder or not os.path.isdir(folder):
        return ""
    lines, base = [], os.path.abspath(folder)
    for root, dirs, files in os.walk(base):
        rel = os.path.relpath(root, base)
        level = 0 if rel == "." else rel.count(os.sep) + 1
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        if level >= depth:
            dirs[:] = []
        for f in sorted(files):
            if f.startswith("."):
                continue
            lines.append(f if rel == "." else os.path.join(rel, f).replace(os.sep, "/"))
            if len(lines) >= limit:
                return "\n".join(lines) + "\n... (more files not listed)"
    return "\n".join(lines)


def system_prompt(project, settings):
    where = "%s (%s)" % (project.name, project.folder) if project.folder else project.name
    parts = [SYSTEM.format(project=where)]
    parts.append(PROTOCOL if project.folder else CHAT_ONLY)
    if project.notes.strip():
        parts.append("Project notes (long-term memory; keep consistent with them):\n"
                     + project.notes.strip())
    if project.folder:
        tree = file_tree(project.folder)
        if tree:
            parts.append("Files in the project:\n" + tree)
    return "\n\n".join(parts)


SCOPES = (("file", "Current file"), ("selection", "Selection"), ("project", "Whole project"),
          ("folder", "Folder"), ("none", "Nothing"))
TEXT_MAX = 200 * 1024   # bigger files are only listed


def _rel(root, path):
    rel = os.path.relpath(str(path), str(root)) if root else str(path)
    return str(path) if rel.startswith("..") else rel.replace(os.sep, "/")


def _tab_name(app, tab):
    if not tab.path:
        return "untitled (%s)" % tab.language()
    return _rel(app.sidebar.root_path, tab.path)


def _file_block(app, tab, cap):
    name = _tab_name(app, tab)
    content = tab.get_content()
    cut = len(content) > cap
    cursor = tab.text.index("insert").split(".")[0]
    lang = tab.language().lower().split()[0] if tab.language() else ""
    block = "Current file: %s (%d lines, cursor on line %s)%s:\n```%s\n%s\n```" % (
        name, content.count("\n") + 1, cursor, " - truncated" if cut else "", lang,
        content[:cap])
    if tab.problems:
        block += "\n\nProblems reported by the syntax checker:\n" + "\n".join(
            "line %s: %s: %s" % (p["line"], p["severity"], p["msg"]) for p in tab.problems[:50])
    return block, os.path.basename(name) + (" (truncated)" if cut else "")


def _selection_block(app, tab):
    t = tab.text
    sel = t.tag_ranges("sel")
    if not sel:
        return None, None
    a, b = t.index(sel[0]), t.index(sel[1])
    la, lb = a.split(".")[0], b.split(".")[0]
    return ("Selected text in %s (lines %s-%s):\n```\n%s\n```" % (
        _tab_name(app, tab), la, lb, t.get(a, b)), "selection L%s-%s" % (la, lb))


def folder_files(folder):
    out = []
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        for f in sorted(files):
            if not f.startswith("."):
                out.append(os.path.join(root, f))
    return out


def _folder_block(app, folder, project_root, budget, label):
    """As many files of `folder` as fit in `budget` characters (open tabs count
    with their current, maybe unsaved, text); the rest are listed by name."""
    from ..fileio import looks_binary, read_file
    parts, skipped, used = [], [], 0
    files = folder_files(folder)
    for path in files:
        rel = _rel(project_root, path)
        tab = app.find_tab(path)
        try:
            if tab is not None:
                text = tab.get_content()
            elif os.path.getsize(path) > TEXT_MAX or looks_binary(path):
                skipped.append(rel)
                continue
            else:
                text = read_file(path)[0]
        except (OSError, UnicodeError):
            skipped.append(rel)
            continue
        if used + len(text) > budget:
            skipped.append(rel)
            continue
        used += len(text)
        parts.append("File: %s\n```\n%s\n```" % (rel, text))
    head = "%s (%d files):" % (label, len(files))
    if skipped:
        parts.append("Not included (too big or over the size limit; use read: if needed):\n"
                     + "\n".join(skipped[:200]))
    summary = "%s: %d of %d files" % (label.lower(), len(files) - len(skipped), len(files))
    return head + "\n\n" + "\n\n".join(parts), summary


def editor_context(app, settings, scope="file", folder=None):
    """(text block, short summary) for the chosen context scope."""
    root = app.sidebar.root_path
    num_ctx = int(settings.get("num_ctx") or 8192)
    cap = int(settings.get("max_file_chars") or 24000)
    budget = max(4000, int(num_ctx * 3.5 * 0.5))
    tab = app.current_tab()
    if scope == "none":
        return "", ""
    if scope in ("project", "folder") and root:
        target = str(root)
        label = "Whole project"
        if scope == "folder" and folder:
            target = os.path.join(str(root), *folder.split("/"))
            label = "Folder %s" % folder
        if os.path.isdir(target):
            return _folder_block(app, target, root, budget, label)
    if tab is None:
        return "", ""
    if scope == "selection":
        block, summary = _selection_block(app, tab)
        if block:
            return block, summary
    return _file_block(app, tab, cap)


def user_message(text, ctx_block, ctx_summary):
    content = text if not ctx_block else "%s\n\n---\nEditor context:\n%s" % (text, ctx_block)
    return {"role": "user", "content": content, "display": text, "ctx": ctx_summary}


def api_messages(system, history, num_ctx):
    """Messages for /api/chat: system + as much history as fits (~3.5 chars/token,
    with room left for the answer)."""
    budget = int(num_ctx * 3.5 * 0.7) - len(system)
    users_seen, out = 0, []
    for m in reversed(history):
        content = m.get("content", "")
        if m.get("role") == "user":
            users_seen += 1
            if users_seen > KEEP_CONTEXT_TURNS:
                content = m.get("display", content)
        if out and len(content) > budget:
            break
        budget -= len(content)
        out.append({"role": m["role"], "content": content})
    out.reverse()
    return [{"role": "system", "content": system}] + out
