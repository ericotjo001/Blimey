"""Setup helper: put a portable Python WITH Tkinter into pyembx/.

Source: python-build-standalone (github.com/astral-sh/python-build-standalone),
the "install_only" builds used by uv and others: complete CPython with Tkinter
for Windows, macOS and Linux. Setup asks before downloading (~30-45 MB, once).

  1. latest-release.json (on the repo's "latest-release" branch) names the newest
     release and its download prefix;
  2. that release's SHA256SUMS lists every build: we pick the one for this OS/CPU
     (Python 3.12, else 3.13) and verify the download against its checksum;
  3. the .tar.gz holds a top folder "python/" -> pyembx/python/.

    python src/embx.py            download into pyembx/ (console)
Kept compatible with Python 3.6+ (it may run on an old or Tk-less Python).
"""
import hashlib
import os
import platform
import re
import shutil
import sys
import tarfile
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent   # the main folder
EMBX = HERE / "pyembx"
WORK = HERE / "states" / "tmp" / "pyembx"
LATEST = ("https://raw.githubusercontent.com/astral-sh/python-build-standalone/"
          "latest-release/latest-release.json")
PREFER = (12, 13)          # Python minor versions, in order of preference
SIZE_HINT = "about 30-60 MB"
CANDIDATES = ["python/python.exe", "python/bin/python3"]


def find():
    """The interpreter in pyembx/, or None."""
    for c in CANDIDATES:
        p = EMBX / c
        if p.is_file():
            return p
    for p in sorted(EMBX.glob("*/python.exe")) + sorted(EMBX.glob("*/bin/python3")):
        if p.is_file():
            return p
    return None


def triple():
    """python-build-standalone target name for this computer."""
    m = platform.machine().lower()
    arch = {"amd64": "x86_64", "x86_64": "x86_64", "x64": "x86_64", "arm64": "aarch64",
            "aarch64": "aarch64", "x86": "i686", "i386": "i686", "i686": "i686"}.get(m)
    if sys.platform.startswith("win"):
        if os.environ.get("PROCESSOR_ARCHITEW6432", "").upper() == "ARM64" or \
                os.environ.get("PROCESSOR_ARCHITECTURE", "").upper() == "ARM64":
            arch = "aarch64"
        os_part = "pc-windows-msvc"
    elif sys.platform == "darwin":
        os_part = "apple-darwin"
    else:
        os_part = "unknown-linux-gnu"
    if arch is None:
        raise RuntimeError("no portable Python build for this CPU (%s)" % platform.machine())
    return "%s-%s" % (arch, os_part)


def _get(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": "portable-app-setup"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def pick(sums_text, target):
    """(name, sha256) of the best build for `target` from a SHA256SUMS listing."""
    pat = re.compile(r"^([0-9a-f]{64})\s+\*?(cpython-3\.(\d+)\.(\d+)\+\d+-%s-install_only\.tar\.gz)$"
                     % re.escape(target))
    found = {}
    for line in sums_text.splitlines():
        m = pat.match(line.strip())
        if m:
            minor, patch = int(m.group(3)), int(m.group(4))
            if patch >= found.get(minor, (-1,))[0]:
                found[minor] = (patch, m.group(2), m.group(1))
    for minor in PREFER + tuple(sorted(found, reverse=True)):
        if minor in found:
            return found[minor][1], found[minor][2]
    raise RuntimeError("no build for %s in this release" % target)


def locate():
    """(url, name, sha256) of the build to download."""
    import json
    info = json.loads(_get(LATEST).decode("utf-8"))
    prefix = info["asset_url_prefix"].rstrip("/")
    sums = _get(prefix + "/SHA256SUMS").decode("utf-8", "replace")
    name, sha = pick(sums, triple())
    return "%s/%s" % (prefix, name.replace("+", "%2B")), name, sha


def _download(url, dest, say):
    req = urllib.request.Request(url, headers={"User-Agent": "portable-app-setup"})
    h = hashlib.sha256()
    with urllib.request.urlopen(req, timeout=120) as r, open(str(dest), "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done, last = 0, -10
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            f.write(chunk)
            h.update(chunk)
            done += len(chunk)
            pct = done * 100 // total if total else 0
            if pct >= last + 10:
                last = pct
                say("  %d MB%s" % (done >> 20, " (%d%%)" % pct if total else ""))
    return h.hexdigest()


def _safe_members(tar, root):
    """Refuse absolute paths, '..' and links pointing outside (older Pythons
    have no tarfile filters)."""
    root = os.path.realpath(root)
    for m in tar.getmembers():
        target = os.path.realpath(os.path.join(root, m.name))
        if not (target == root or target.startswith(root + os.sep)):
            raise RuntimeError("unsafe path in archive: %s" % m.name)
        if m.issym() or m.islnk():
            link = os.path.realpath(os.path.join(os.path.dirname(target), m.linkname)) \
                if m.issym() else os.path.realpath(os.path.join(root, m.linkname))
            if not (link == root or link.startswith(root + os.sep)):
                raise RuntimeError("unsafe link in archive: %s" % m.name)
        elif not (m.isfile() or m.isdir()):
            raise RuntimeError("unexpected entry in archive: %s" % m.name)
    return tar.getmembers()


def fetch(say=print):
    """Download and unpack the build into pyembx/python. Returns the interpreter."""
    say("Looking up the newest portable Python (python-build-standalone) ...")
    url, name, sha = locate()
    shutil.rmtree(str(WORK), ignore_errors=True)
    WORK.mkdir(parents=True)
    try:
        arc = WORK / "python.tar.gz"
        say("Downloading %s ..." % name)
        if _download(url, arc, say) != sha:
            raise RuntimeError("the download is damaged (SHA-256 checksum does not match)")
        say("Unpacking ...")
        out = WORK / "x"
        out.mkdir()
        with tarfile.open(str(arc), "r:gz") as tar:
            members = _safe_members(tar, str(out))
            tar.extractall(str(out), members=members)
        if not (out / "python").is_dir():
            raise RuntimeError("unexpected archive layout (no python/ folder)")
        EMBX.mkdir(exist_ok=True)
        old = EMBX / "python"
        if old.exists():
            shutil.rmtree(str(old))
        shutil.move(str(out / "python"), str(old))
    finally:
        shutil.rmtree(str(WORK), ignore_errors=True)
    py = find()
    if py is None:
        raise RuntimeError("the unpacked Python was not found in %s" % EMBX)
    say("Portable Python ready: %s" % py)
    return py


def offer(yes, ask, help_text):
    """Console: ask, then download. Returns True when pyembx/ has a Python."""
    print("\nSetup can download a portable Python WITH Tkinter (python-build-standalone,\n"
          "%s, once) into:\n  %s" % (SIZE_HINT, EMBX))
    if not yes and not ask("Download it now? [Y/n]: ", "y").lower().startswith("y"):
        return False
    try:
        fetch()
        return True
    except Exception as e:
        print("\nCould not get the portable Python: %s\n%s" % (e, help_text))
        return False


if __name__ == "__main__":
    try:
        fetch()
    except Exception as e:
        sys.exit("Failed: %s" % e)
