"""Setup helper: put the Blimey folder where the user wants it (default: the
Desktop). The main folder is copied there; runtime files (states, launchers,
caches) are not. Kept compatible with Python 3.6+."""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent   # the main folder
NAME = "Blimey"
# the installer's own files never go into an installed copy
SKIP_TOP = {".git", ".gitignore", "CLAUDE.md", "installer-windows", "installer-macos",
            "installer-linux", "setup.bat", "setup.command", "setup.sh"}
LAUNCHER_EXT = (".app", ".desktop", ".sh", ".bat", ".pyw", ".lnk")


def desktop():
    """The user's Desktop folder (handles OneDrive / localised names)."""
    home = Path.home()
    try:
        if sys.platform.startswith("win"):
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "[Environment]::GetFolderPath('Desktop')"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True,
                timeout=30, creationflags=0x08000000)
            p = out.stdout.strip()
            if p and Path(p).is_dir():
                return Path(p)
        elif sys.platform != "darwin" and shutil.which("xdg-user-dir"):
            out = subprocess.run(["xdg-user-dir", "DESKTOP"], stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, universal_newlines=True, timeout=10)
            p = out.stdout.strip()
            if p and Path(p).is_dir() and Path(p) != home:
                return Path(p)
    except (OSError, subprocess.SubprocessError):
        pass
    d = home / "Desktop"
    return d if d.is_dir() else home


def same(a, b):
    try:
        return os.path.realpath(str(a)) == os.path.realpath(str(b))
    except OSError:
        return False


LABEL_RE = re.compile(r"^[A-Za-z0-9_-]{1,24}$")


def current_label():
    try:
        with open(str(HERE / "states" / "config.json"), encoding="utf-8") as f:
            lab = json.load(f).get("label")
        if isinstance(lab, str) and LABEL_RE.match(lab):
            return lab
    except (OSError, ValueError, AttributeError):
        pass
    return "00"


def check_label(label):
    if LABEL_RE.match(label or ""):
        return ""
    return ("The label may only use letters, digits, '-' and '_' (1-24 characters),\n"
            "e.g. 00, 01, work, py312.")


def target_for(parent, label):
    """Folder Blimey will live in: <parent>/Blimey-<label>. Picking this
    copy's own folder (\"Keep Here\") keeps it where it is."""
    parent = Path(os.path.expanduser(str(parent).strip() or "."))
    if same(parent, HERE):
        return HERE
    dest = parent / ("%s-%s" % (NAME, label))
    return HERE if same(dest, HERE) else dest


def check_target(dest):
    """Return an error message, or "" if `dest` can be used."""
    if dest == HERE:
        return ""
    try:
        Path(os.path.realpath(str(dest))).relative_to(os.path.realpath(str(HERE)))
        return "The new location can't be inside the current Blimey folder."
    except ValueError:
        pass
    if dest.exists():
        if not dest.is_dir():
            return "%s exists and is not a folder." % dest
        if any(dest.iterdir()) and not (dest / "src" / "main.py").is_file():
            return ("%s already exists and is not a Blimey folder.\n"
                    "Choose another location." % dest)
    if not dest.parent.is_dir():
        return "The folder %s does not exist." % dest.parent
    return ""


def _ignore(dirpath, names):
    d = Path(dirpath)
    skip = set()
    for n in names:
        if n == "__pycache__":
            skip.add(n)
        elif same(d, HERE) and (n in SKIP_TOP or (n.startswith("Blimey")
                                                  and n.endswith(LAUNCHER_EXT))):
            skip.add(n)
        elif same(d, HERE / "states") and n != "README.txt":
            skip.add(n)   # never copy (or overwrite) session/config files
    return skip


def _copytree(src, dst):
    """copytree that merges into an existing folder (an older Blimey copy:
    code is updated, its states/ is kept)."""
    os.makedirs(str(dst), exist_ok=True)
    names = os.listdir(str(src))
    skip = _ignore(str(src), names)
    for n in names:
        if n in skip:
            continue
        s, d = os.path.join(str(src), n), os.path.join(str(dst), n)
        if os.path.islink(s):
            if os.path.lexists(d):
                os.remove(d)
            os.symlink(os.readlink(s), d)
        elif os.path.isdir(s):
            _copytree(s, d)
        else:
            shutil.copy2(s, d)


def is_install(dest):
    return (Path(dest) / "src" / "main.py").is_file()


def existing_config(dest):
    """states/config.json of an existing copy at `dest` ({} if none)."""
    try:
        with open(str(Path(dest) / "states" / "config.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        return cfg if isinstance(cfg, dict) else {}
    except (OSError, ValueError):
        return {}


def copy_to(dest):
    """Copy the program to `dest`. An existing copy there is UPDATED: its src/
    is replaced (so removed files don't linger), states/ (config, session,
    settings, log, icons), pythonemb/ and pyembx/ are kept. Returns True for an update."""
    update = is_install(dest) and not same(dest, HERE)
    old = None
    if update:
        # Move the old program aside first: on Windows this fails while that copy
        # is running (its files are in use), before anything has been changed.
        old = Path(dest) / ("src.old-%d" % os.getpid())
        try:
            os.rename(str(Path(dest) / "src"), str(old))
        except OSError as e:
            raise RuntimeError("%s seems to be running (%s).\nClose it and run setup again."
                               % (Path(dest).name, e))
    try:
        _copytree(HERE, dest)
    except Exception:
        if old is not None:   # put the old program back
            shutil.rmtree(str(Path(dest) / "src"), ignore_errors=True)
            os.rename(str(old), str(Path(dest) / "src"))
        raise
    if old is not None:
        shutil.rmtree(str(old), ignore_errors=True)
    for f in ("setup.bat", "setup.sh", "setup.command", "CLAUDE.md"):   # left by old versions
        try:
            (Path(dest) / f).unlink()
        except OSError:
            pass
    return update
