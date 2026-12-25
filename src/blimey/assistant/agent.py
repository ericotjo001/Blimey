"""Project agent: the model works on the files of the project folder through
fenced blocks in its reply (see PROTOCOL).

- edit:/file: on an existing file -> applied at once (backup kept; the open tab
  is updated as one undo step and saved).
- file: on a new path, delete: -> listed in an approval dialog; approved ones are
  carried out by running Python (the configured engine), shown in the Console.
- read: -> the file's content is sent back to the model automatically.
Each reply's changes form one batch that "Undo Last AI Changes" reverts."""
import os
import re
import shutil
import subprocess
import sys
import time

from .. import fileio
from ..log import log

PROTOCOL = """You work directly on the files of this project folder. You change
files ONLY with these blocks (paths relative to the project folder, e.g. main.py
or src/util.py; never prefix the project's own folder name):

Create a new file, or rewrite a whole file (always the COMPLETE content, never
"..." or "rest unchanged"):
```file:main.py
<the complete file content>
```

Change part of an existing file (one or more SEARCH/REPLACE pairs; SEARCH is
copied exactly from the current file):
```edit:main.py
<<<<<<< SEARCH
exact lines from the file
=======
the new lines
>>>>>>> REPLACE
```

Delete a file:
```delete:old.py
```

Read a file you have not seen yet (its content comes back to you, then continue):
```read:src/util.py
```

Rules: a plain ```python block changes nothing - use file: or edit:. For a file
under ~150 lines, prefer rewriting it with file:. Edits are applied immediately;
creating and deleting files needs the user's approval. Only touch files the task
needs.

You work in steps: after your blocks are carried out you get the results and
take the next step yourself (e.g. create a file, then read another, then edit it).
Do not stop to ask the user between steps. When the whole task is done, reply
with a short summary and NO action blocks - that ends your turn."""

FENCE = re.compile(r"^```[ \t]*([^\n`]*?)[ \t]*\n(.*?)(?:^```[ \t]*$|\Z)", re.M | re.S)
OP_INFO = re.compile(r"^(?:[\w+#.-]+[ \t]+)?(file|edit|delete|read)(?:[ \t]*:[ \t]*|[ \t]+)"
                     r"[`'\"]?([^`'\"\s]+)", re.I)
PATH_RE = re.compile(r"[\w][\w./\\-]*\.[A-Za-z0-9]{1,8}\b")
HEADER_RE = re.compile(r"^\s*(?:#|//|--|/\*|<!--)\s*(?:file(?:name)?\s*:\s*)?([\w./-]+\.\w{1,8})"
                       r"\s*(?:\*/|-->)?\s*$", re.I)
PAIR = re.compile(r"<{5,9} ?SEARCH[ \t]*\n(.*?)\n?={5,9}[ \t]*\n(.*?)>{5,9} ?REPLACE", re.S)
PLACEHOLDER = re.compile(r"(\.\.\.\s*\(?(rest|existing|unchanged|same)|rest of (the )?(file|code)|"
                         r"^\s*(#|//)\s*\.\.\.\s*$|(existing|other) code (here|unchanged))", re.I | re.M)
LANG_EXT = {"python": (".py", ".pyw"), "py": (".py", ".pyw"), "javascript": (".js", ".mjs"),
            "js": (".js", ".mjs"), "typescript": (".ts",), "ts": (".ts",), "html": (".html", ".htm"),
            "css": (".css",), "json": (".json",), "markdown": (".md",), "md": (".md",),
            "bash": (".sh",), "sh": (".sh",), "shell": (".sh",), "toml": (".toml",),
            "yaml": (".yml", ".yaml"), "yml": (".yml", ".yaml")}
MAX_AUTO_STEPS = 12   # default for settings["max_steps"]
MAX_BATCHES = 30
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

PY_CREATE = ("import pathlib, sys\np = pathlib.Path(sys.argv[1])\n"
             "p.parent.mkdir(parents=True, exist_ok=True)\n"
             "p.write_bytes(sys.stdin.buffer.read())\nprint('created', p)")
PY_DELETE = "import os, sys\nos.remove(sys.argv[1])\nprint('deleted', sys.argv[1])"


def op_label(info):
    m = OP_INFO.match(info or "")
    return (m.group(1).lower(), m.group(2).strip()) if m else None


def parse_ops(reply, folder=None):
    """[(op, relpath, body, explicit)] in reply order. Explicit blocks use the
    protocol; with a project folder, plain code blocks are also recognised when
    the text right above them (or their first comment line) names a file:
    op "guess" (a whole-file write, checked more strictly by the caller)."""
    ops, prev = [], 0
    for m in FENCE.finditer(reply):
        info, body = m.group(1), m.group(2)
        before, prev = reply[prev:m.start()], m.end()
        lab = op_label(info)
        if lab:
            ops.append((lab[0], lab[1], body, True))
            continue
        if not folder:
            continue
        lang = info.split()[0].lower() if info.split() else ""
        path, first = None, body.split("\n", 1)[0]
        h = HEADER_RE.match(first)
        if h:
            path = h.group(1)
        else:
            lines = [ln for ln in before.strip().splitlines() if ln.strip()][-2:]
            found = PATH_RE.findall(" ".join(lines))
            path = found[-1] if found else None
        if not path:
            continue
        ext = os.path.splitext(path)[1].lower()
        if lang in LANG_EXT and ext not in LANG_EXT[lang]:
            continue   # e.g. a bash command that mentions main.py
        ops.append(("edit" if PAIR.search(body) else "guess", path, body, False))
    return ops


def fix_rel(folder, rel):
    """Forgive common path slips: ./x, the project's own folder name as prefix,
    or an absolute path inside the project."""
    rel = rel.replace("\\", "/").strip().strip("`'\"")
    base = os.path.realpath(folder)
    if os.path.isabs(rel) or re.match(r"^[A-Za-z]:", rel):
        full = os.path.realpath(rel)
        if os.path.commonpath([base, full]) == base:
            rel = os.path.relpath(full, base).replace(os.sep, "/")
    while rel.startswith("./"):
        rel = rel[2:]
    name = os.path.basename(base)
    if rel.startswith(name + "/") and not os.path.isdir(os.path.join(base, name)):
        rel = rel[len(name) + 1:]
    return rel


def looks_partial(new, old):
    """A 'whole file' that is really an excerpt ("# ... rest unchanged")."""
    return (bool(PLACEHOLDER.search(new)) and not PLACEHOLDER.search(old)
            and len(new) < 0.8 * len(old))


def safe_path(folder, rel):
    """Absolute path of `rel` inside `folder`, or raise ValueError."""
    rel = rel.replace("\\", "/").strip()
    if not rel or os.path.isabs(rel) or re.match(r"^[A-Za-z]:", rel):
        raise ValueError("use a path relative to the project folder")
    base = os.path.realpath(folder)
    full = os.path.realpath(os.path.join(base, *rel.split("/")))
    if os.path.commonpath([base, full]) != base or full == base:
        raise ValueError("path is outside the project folder")
    return full


def apply_pairs(content, body):
    """Apply SEARCH/REPLACE pairs; returns new content or raises ValueError."""
    pairs = PAIR.findall(body)
    if not pairs:
        raise ValueError("no <<<<<<< SEARCH / ======= / >>>>>>> REPLACE pairs found")
    for search, replace in pairs:
        replace = replace[:-1] if replace.endswith("\n") else replace
        if search and search in content:
            content = content.replace(search, replace, 1)
            continue
        content = _fuzzy_replace(content, search, replace)
    return content


def _indent(s):
    return s[:len(s) - len(s.lstrip())]


def _fuzzy_replace(content, search, replace):
    """Match ignoring indentation/trailing spaces and blank edge lines; the
    replacement is re-indented by the difference."""
    want = [x.strip() for x in search.strip("\n").split("\n")]
    if not any(want):
        raise ValueError("empty SEARCH text")
    lines = content.split("\n")
    for i in range(len(lines) - len(want) + 1):
        if [x.strip() for x in lines[i:i + len(want)]] == want:
            have = _indent(lines[i])
            src = _indent(search.strip("\n").split("\n")[0])
            rep = replace.strip("\n").split("\n") if replace.strip() else []
            if have != src:   # shift the replacement to the file's indentation
                rep = [have + r[len(src):] if r.startswith(src) else r for r in rep]
            lines[i:i + len(want)] = rep
            return "\n".join(lines)
    raise ValueError("SEARCH text not found in the file:\n%s" % search[:300])


class Batch:
    """The changes made for one reply (for Undo Last AI Changes)."""

    def __init__(self, project, chat_id=None, msg=None):
        self.project = project
        now = time.time()   # unique: chained steps can finish within one second
        self.stamp = "%s-%06d" % (time.strftime("%Y%m%d-%H%M%S", time.localtime(now)),
                                  int(now * 1e6) % 1000000)
        self.chat_id, self.msg = chat_id, msg   # which chat reply made these changes
        self.items = []

    def backup(self, path, rel):
        dest = self.project.dir / "backups" / self.stamp / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, str(dest))
        return str(dest)

    def save(self):
        if not self.items:
            return
        data = self.project.data.setdefault("changes", [])
        data.append({"time": self.stamp, "items": self.items, "chat": self.chat_id,
                     "msg": self.msg})
        for old in data[:-MAX_BATCHES]:
            shutil.rmtree(str(self.project.dir / "backups" / old["time"]), ignore_errors=True)
        del data[:-MAX_BATCHES]
        self.project.save()


# ----- file operations ---------------------------------------------------------
def current_text(app, path):
    tab = app.find_tab(path)
    if tab is not None:
        return tab.get_content()
    return fileio.read_file(path)[0]


def write_existing(app, path, content):
    """Write via the open tab (one undo step, then save) or straight to disk."""
    tab = app.find_tab(path)
    if tab is None:
        _text, enc, newline = fileio.read_file(path)
        fileio.write_file(path, content, enc, newline)
        return
    t = tab.text
    pos, top = t.index("insert"), t.yview()[0]
    auto = t.cget("autoseparators")
    t.configure(autoseparators=False)
    try:
        t.edit_separator()
        t.delete("1.0", "end-1c")
        t.insert("1.0", content)
        t.edit_separator()
    finally:
        t.configure(autoseparators=auto)
    t.mark_set("insert", pos)
    t.yview_moveto(top)
    app.save(tab)


def run_python(app, script, path, data=None):
    """Create/delete through Python (the configured engine), logged to the Console."""
    engine = str(app.engine()[0] or sys.executable)
    if not os.path.isfile(engine):
        engine = sys.executable
    app.console.write("[Ollama] %s -c <%s> %s\n" % (
        os.path.basename(engine), "create" if data is not None else "delete", path), "info")
    r = subprocess.run([engine, "-c", script, path], input=data, capture_output=True,
                       timeout=60, creationflags=NO_WINDOW)
    out = (r.stdout + r.stderr).decode("utf-8", "replace")
    app.console.write(out, "err" if r.returncode else None)
    if r.returncode:
        raise OSError(out.strip().splitlines()[-1] if out.strip() else "python failed")


def create_file(app, path, content):
    run_python(app, PY_CREATE, path, content.encode("utf-8"))


def delete_file(app, path):
    tab = app.find_tab(path)
    if tab is not None:
        tab.text.edit_modified(False)
        app.close_tab(tab)
    run_python(app, PY_DELETE, path)


def read_for_model(path, cap):
    try:
        return _read_for_model(path, cap)
    except (OSError, UnicodeError) as e:
        return "(could not read: %s)" % e


def _read_for_model(path, cap):
    if os.path.isdir(path):
        return "(a folder) " + ", ".join(sorted(os.listdir(path))[:200])
    if fileio.looks_binary(path):
        return "(binary file, %d bytes)" % os.path.getsize(path)
    text = fileio.read_file(path)[0]
    return text if len(text) <= cap else text[:cap] + "\n... (truncated)"


# ----- undo -----------------------------------------------------------------------
def undo_last(app, project):
    from tkinter import messagebox
    changes = project.data.get("changes") or []
    if not changes:
        messagebox.showinfo("Undo AI Changes", "No AI changes to undo in this project.",
                            parent=app.root)
        return None
    batch = changes[-1]
    desc = "\n".join("%s %s" % (i["op"], i["path"]) for i in batch["items"])
    if not messagebox.askyesno("Undo AI Changes", "Undo the last AI changes (%s)?\n\n%s" % (
            batch["time"], desc), parent=app.root):
        return None
    errors = undo_batch(app, project, batch)
    app.sidebar.refresh()
    if errors:
        messagebox.showerror("Undo AI Changes", "\n".join(errors), parent=app.root)
    return desc


def undo_batch(app, project, batch):
    """Revert one batch of AI changes (no questions asked); returns error lines."""
    errors = []
    for it in reversed(batch["items"]):
        try:
            path = safe_path(project.folder, it["path"])
            if it["op"] == "edit":
                write_existing(app, path, fileio.read_file(it["backup"])[0])
            elif it["op"] == "create" and os.path.exists(path):
                delete_file(app, path)
            elif it["op"] == "delete":
                os.makedirs(os.path.dirname(path), exist_ok=True)
                shutil.copy2(it["backup"], path)
        except (OSError, ValueError, UnicodeError, subprocess.SubprocessError) as e:
            errors.append("%s: %s" % (it["path"], e))
    changes = project.data.get("changes") or []
    if batch in changes:
        changes.remove(batch)
    shutil.rmtree(str(project.dir / "backups" / batch["time"]), ignore_errors=True)
    project.save()
    if errors:
        log.warning("undo AI changes: %s", errors)
    return errors
