"""Python "engines" used to run code (Ctrl+B): discovery and validation.

The default engine is the interpreter chosen during setup (states/config.json).
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .log import log
from .paths import CONFIG_FILE, EMB_DIR, EMBX_DIR, IS_WIN, ROOT

EMB_CANDIDATES = ["python.exe", "python/python.exe", "python/bin/python3", "bin/python3"]
_PROBE = "import sys, json; print('@@' + json.dumps([sys.version.split()[0], sys.executable]))"


def no_window():
    return {"creationflags": 0x08000000} if IS_WIN else {}  # CREATE_NO_WINDOW


def console_python(path):
    """Prefer python.exe over pythonw.exe for running scripts (needs stdout)."""
    p = Path(path)
    if p.name.lower() == "pythonw.exe" and p.with_name("python.exe").exists():
        return p.with_name("python.exe")
    return p


def resolve(path):
    """Paths may be stored relative to the main folder (embedded Python)."""
    p = Path(path)
    return p if p.is_absolute() else ROOT / p


def to_stored(path):
    """Store paths inside the main folder relative to it (portable)."""
    p = Path(os.path.abspath(str(path)))
    try:
        return p.relative_to(ROOT).as_posix()
    except ValueError:
        return str(p)


def setup_default():
    """The interpreter picked in setup, else the one running Blimey."""
    try:
        with open(str(CONFIG_FILE), encoding="utf-8") as f:
            cfg = json.load(f)
        p = resolve(cfg["python"])
        if p.exists():
            return console_python(p), "setup: %s Python" % cfg.get("mode", "?")
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return console_python(sys.executable), "running interpreter"


def probe(path, timeout=15):
    """Return the Python version string, or None if it does not run."""
    try:
        out = subprocess.run([str(path), "-c", _PROBE], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, universal_newlines=True,
                             timeout=timeout, **no_window())
    except (OSError, subprocess.SubprocessError):
        return None
    for line in out.stdout.splitlines():
        if line.startswith("@@"):
            try:
                return json.loads(line[2:])[0]
            except (ValueError, IndexError):
                return None
    return None


def _candidates():
    yield setup_default()[0], "setup default"
    found = []
    for d in (EMBX_DIR, EMB_DIR):
        found += [d / rel for rel in EMB_CANDIDATES]
        found += sorted(d.glob("*/python.exe")) + sorted(d.glob("*/bin/python3"))
    for p in found:
        if p.is_file():
            yield p, "embedded"
    yield console_python(sys.executable), "running Blimey"
    names = ["python3", "python"] + ["python3.%d" % m for m in range(8, 16)]
    for name in names:
        w = shutil.which(name)
        if w:
            yield Path(w), "PATH"
    if IS_WIN and shutil.which("py"):
        try:
            out = subprocess.run(["py", "-0p"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 universal_newlines=True, timeout=15, **no_window())
            for line in out.stdout.splitlines():
                m = re.search(r"([A-Za-z]:\\.*python(?:w)?\.exe)\s*$", line.strip())
                if m:
                    yield console_python(m.group(1)), "py launcher"
        except (OSError, subprocess.SubprocessError):
            pass


def discover():
    """List working interpreters: [{'path', 'version', 'source'}]."""
    seen, found = set(), []
    for path, source in _candidates():
        try:
            key = os.path.normcase(os.path.realpath(str(path)))
        except OSError:
            continue
        if key in seen or not Path(path).exists():
            continue
        seen.add(key)
        version = probe(path)
        if version:
            found.append({"path": str(path), "version": version, "source": source})
        else:
            log.info("Engine candidate %s did not run", path)
    return found
