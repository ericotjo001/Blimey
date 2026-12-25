"""Persistent assistant state, all under states/ollama/:

  settings.json                         server URL, model, options, context toggles
  projects/<key>/project.json           folder, project notes (memory), current chat
  projects/<key>/chats/<chat-id>.json   one conversation (title, model, messages)

<key> = folder name + short hash of its full path, so every project keeps its
own chats and notes; files opened without a project folder use "_scratch"."""
import hashlib
import json
import os
import re
import time
from pathlib import Path

from ..paths import STATES_DIR

ROOT = STATES_DIR / "ollama"
SETTINGS_FILE = ROOT / "settings.json"

DEFAULT_MODEL = "gemma4:latest"

DEFAULT_SETTINGS = {
    "url": "http://localhost:11434",
    "model": DEFAULT_MODEL,
    "temperature": 0.2,
    "num_ctx": 16384,
    "keep_alive": "30m",
    "max_file_chars": 24000,
    "max_steps": 12,         # how many steps the assistant may chain per message
}


def _read(path, default):
    try:
        with open(str(path), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(str(tmp), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.replace(str(tmp), str(path))


def load_settings():
    s = dict(DEFAULT_SETTINGS)
    s.update(_read(SETTINGS_FILE, {}))
    return s


def save_settings(s):
    _write(SETTINGS_FILE, s)


def project_key(folder):
    if not folder:
        return "_scratch"
    full = os.path.normcase(os.path.abspath(str(folder)))
    name = re.sub(r"[^A-Za-z0-9_.-]+", "_", Path(full).name or "root")[:40]
    return "%s-%s" % (name, hashlib.sha1(full.encode("utf-8")).hexdigest()[:8])


class Project:
    def __init__(self, folder):
        self.folder = str(folder) if folder else None
        self.key = project_key(folder)
        self.dir = ROOT / "projects" / self.key
        self.data = {"folder": self.folder, "notes": "", "current_chat": None}
        self.data.update(_read(self.dir / "project.json", {}))
        self.data["folder"] = self.folder

    @property
    def name(self):
        return Path(self.folder).name if self.folder else "(no project folder)"

    @property
    def notes(self):
        return self.data.get("notes", "")

    def set_notes(self, text):
        self.data["notes"] = text
        self.save()

    def save(self):
        _write(self.dir / "project.json", self.data)

    def reset(self):
        """Delete chats, notes, backups and undo history (not the project's files)."""
        import shutil
        shutil.rmtree(str(self.dir), ignore_errors=True)
        self.data = {"folder": self.folder, "notes": "", "current_chat": None}

    # ----- chats -----------------------------------------------------------
    def _chat_file(self, cid):
        return self.dir / "chats" / ("%s.json" % cid)

    def list_chats(self):
        out = []
        for p in (self.dir / "chats").glob("*.json"):
            c = _read(p, {})
            if c.get("id"):
                out.append((c.get("updated", 0), c["id"], c.get("title") or "Untitled chat"))
        out.sort(reverse=True)
        return [(cid, title) for _t, cid, title in out]

    def load_chat(self, cid):
        if not cid:
            return None
        c = _read(self._chat_file(cid), {})
        return c if c.get("id") == cid else None

    def new_chat(self, model):
        cid = time.strftime("%Y%m%d-%H%M%S") + "-%04x" % (int(time.time() * 1000) & 0xFFFF)
        chat = {"id": cid, "title": "", "model": model, "created": time.time(),
                "updated": time.time(), "messages": []}
        self.data["current_chat"] = cid
        self.save()
        return chat

    def save_chat(self, chat):
        chat["updated"] = time.time()
        _write(self._chat_file(chat["id"]), chat)
        if self.data.get("current_chat") != chat["id"]:
            self.data["current_chat"] = chat["id"]
            self.save()

    def delete_chat(self, cid):
        try:
            self._chat_file(cid).unlink()
        except OSError:
            pass
        if self.data.get("current_chat") == cid:
            self.data["current_chat"] = None
            self.save()

    def current_chat(self):
        return self.load_chat(self.data.get("current_chat"))
