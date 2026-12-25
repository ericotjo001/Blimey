"""Discovery and background execution of syntax-checker plugins (checkers/*.py)."""
import importlib.util
import queue
import re
import sys
import threading
from pathlib import Path

from .log import log


class Checker:
    def __init__(self, name, extensions, func, path):
        self.name, self.extensions, self.func, self.path = name, extensions, func, path


def discover(folder):
    found = []
    if not folder.is_dir():
        return found
    for f in sorted(folder.glob("*.py")):
        if f.name.startswith(("_", ".")):
            continue
        modname = "editor_checker_" + re.sub(r"\W", "_", f.stem)
        try:
            spec = importlib.util.spec_from_file_location(modname, str(f))
            mod = importlib.util.module_from_spec(spec)
            sys.modules[modname] = mod
            spec.loader.exec_module(mod)
            exts, func = getattr(mod, "EXTENSIONS", None), getattr(mod, "check", None)
            if not isinstance(exts, (list, tuple)) or not callable(func):
                raise TypeError("plugin needs an EXTENSIONS list and a check() function")
            exts = [(e if e.startswith(".") else "." + e).lower()
                    for e in exts if isinstance(e, str) and e]
            found.append(Checker(f.stem, exts, func, f))
            log.info("Loaded checker %s for %s", f.name, ", ".join(exts))
        except BaseException as e:  # a broken plugin must never stop the app
            if isinstance(e, KeyboardInterrupt):
                raise
            sys.modules.pop(modname, None)
            log.exception("Skipping broken checker plugin %s", f)
    return found


def normalize(raw, source):
    if not isinstance(raw, (list, tuple)):
        raise TypeError("check() must return a list, got %s" % type(raw).__name__)
    out = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        try:
            line = int(item.get("line", 1))
        except (TypeError, ValueError):
            line = 1
        try:
            col = int(item.get("col", 0))
        except (TypeError, ValueError):
            col = 0
        sev = item.get("severity", "error")
        out.append({"line": line, "col": col,
                    "msg": str(item.get("msg", "")) or "(no message)",
                    "severity": sev if sev in ("error", "warning") else "error",
                    "source": source})
    return out


class PluginManager:
    def __init__(self, root, folder, on_result):
        self.root = root
        self.folder = Path(folder)
        self.on_result = on_result
        self.checkers = []
        self._by_ext = {}
        self._lock = threading.Lock()
        self._pending = {}
        self._wake = threading.Event()
        self._results = queue.Queue()
        self.reload()
        threading.Thread(target=self._worker, name="checker", daemon=True).start()
        root.after(100, self._poll)

    def reload(self):
        checkers = discover(self.folder)
        by_ext = {}
        for c in checkers:
            for ext in c.extensions:
                by_ext.setdefault(ext, c)
        self.checkers, self._by_ext = checkers, by_ext
        return checkers

    def checker_for(self, path):
        if not path:
            return None
        return self._by_ext.get(Path(str(path)).suffix.lower())

    def request(self, uid, gen, text, path):
        checker = self.checker_for(path)
        if checker is None:
            return False
        with self._lock:
            self._pending[uid] = (gen, text, path, checker)
        self._wake.set()
        return True

    def cancel(self, uid):
        with self._lock:
            self._pending.pop(uid, None)

    def _worker(self):
        while True:
            self._wake.wait()
            with self._lock:
                if not self._pending:
                    self._wake.clear()
                    continue
                uid = next(iter(self._pending))
                gen, text, path, checker = self._pending.pop(uid)
            try:
                problems = normalize(checker.func(text, path), checker.name)
            except BaseException as e:
                if isinstance(e, KeyboardInterrupt):
                    raise
                log.exception("Checker %s crashed", checker.name)
                problems = [{"line": 1, "col": 0, "severity": "warning",
                             "source": checker.name,
                             "msg": "Checker '%s' failed: %s" % (checker.name, e)}]
            self._results.put((uid, gen, problems))

    def _poll(self):
        try:
            while True:
                uid, gen, problems = self._results.get_nowait()
                try:
                    self.on_result(uid, gen, problems)
                except Exception:
                    log.exception("Applying checker result failed")
        except queue.Empty:
            pass
        self.root.after(100, self._poll)
