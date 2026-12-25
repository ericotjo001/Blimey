"""Setup helper: make the python.org Windows *embeddable* package usable.

That package ships without Tkinter. python.org publishes Tkinter for every
Windows release as one installer part, e.g.
    https://www.python.org/ftp/python/3.15.2/amd64/tcltk.msi
We download the part that matches the embedded Python exactly (version and
CPU), unpack it with "msiexec /a" (an administrative extract: no install,
no admin rights, nothing registered) and copy its files into the embedded
Python using the same layout as a normal install:
    DLLs/  _tkinter.pyd + Tcl/Tk DLLs      tcl/  Tcl/Tk library
    Lib/tkinter/                            python3XX._pth  += DLLs, Lib
Kept compatible with Python 3.6+."""
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent   # the main folder
WORK = HERE / "states" / "tmp" / "tcltk"
MSI_LOG = HERE / "states" / "tcltk-msiexec.log"
BASE = "https://www.python.org/ftp/python/"
NO_WINDOW = 0x08000000 if sys.platform.startswith("win") else 0

PROBE = r'''
import json, sys
v = sys.version_info
arch = "arm64" if "ARM64" in sys.version else ("amd64" if "AMD64" in sys.version else "win32")
print("@@" + json.dumps({"ver": "%d.%d.%d" % v[:3], "level": v.releaselevel,
                         "serial": v.serial, "arch": arch}))
'''


def pth_file(py):
    found = sorted(Path(py).parent.glob("python3*._pth"))
    return found[0] if found else None


def is_embeddable(py):
    """True for the python.org Windows embeddable package."""
    return sys.platform.startswith("win") and py is not None and pth_file(py) is not None


def msi_url(py):
    out = subprocess.run([str(py), "-c", PROBE], stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, universal_newlines=True, timeout=60,
                         creationflags=NO_WINDOW)
    line = [l for l in out.stdout.splitlines() if l.startswith("@@")]
    if not line:
        raise RuntimeError("could not ask the embedded Python for its version: %s"
                           % out.stderr.strip()[-300:])
    info = json.loads(line[-1][2:])
    folder = info["arch"]
    if info["level"] != "final":   # pre-releases live in e.g. amd64b4/
        folder += {"alpha": "a", "beta": "b", "candidate": "rc"}[info["level"]] + str(info["serial"])
    return "%s%s/%s/tcltk.msi" % (BASE, info["ver"], folder), info


def download(url, dest, say):
    say("Downloading %s ..." % url)
    try:
        with urllib.request.urlopen(url, timeout=120) as r, open(str(dest), "wb") as f:
            shutil.copyfileobj(r, f)
        return
    except Exception as e:
        say("  Python download failed (%s); trying PowerShell ..." % e)
    ps = ("$ProgressPreference='SilentlyContinue';[Net.ServicePointManager]::SecurityProtocol="
          "[Net.SecurityProtocolType]::Tls12;Invoke-WebRequest -UseBasicParsing -Uri '%s' "
          "-OutFile '%s'" % (url, str(dest).replace("'", "''")))
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       universal_newlines=True, timeout=600, creationflags=NO_WINDOW)
    if r.returncode != 0 or not dest.is_file():
        raise RuntimeError("download failed: %s" % r.stdout.strip()[-400:])


def extract(msi, target, say):
    say("Unpacking with msiexec (no installation) ...")
    if target.exists():
        shutil.rmtree(str(target))
    target.mkdir(parents=True)
    # msiexec parses its own command line: pass one string with quoted values
    cmd = 'msiexec /a "%s" /qn TARGETDIR="%s" /L*v "%s"' % (msi, target, MSI_LOG)
    r = subprocess.run(cmd, timeout=600)
    if r.returncode != 0 or not (target / "DLLs" / "_tkinter.pyd").is_file():
        raise RuntimeError("msiexec exit code %s; details in %s" % (r.returncode, MSI_LOG))


def _merge(src, dst):
    for root, _dirs, files in os.walk(str(src)):
        out = dst / Path(root).relative_to(src)
        out.mkdir(parents=True, exist_ok=True)
        for name in files:
            shutil.copy2(os.path.join(root, name), str(out / name))


def install_files(unpacked, py, say):
    emb = Path(py).parent
    _merge(unpacked / "DLLs", emb / "DLLs")
    _merge(unpacked / "tcl", emb / "tcl")
    _merge(unpacked / "Lib" / "tkinter", emb / "Lib" / "tkinter")
    pth = pth_file(py)
    lines = pth.read_text(encoding="utf-8").splitlines()
    for entry in ("DLLs", "Lib"):
        if entry not in (l.strip() for l in lines):
            lines.insert(lines.index(".") + 1 if "." in lines else len(lines), entry)
    pth.write_text("\n".join(lines) + "\n", encoding="utf-8")
    say("Added Tkinter to %s (DLLs, tcl, Lib\\tkinter; %s updated)." % (emb, pth.name))


def add_tkinter(py, say=print):
    """Download and add Tkinter to the embeddable Python `py`. Raises on failure."""
    url, info = msi_url(py)
    WORK.mkdir(parents=True, exist_ok=True)
    msi = WORK / "tcltk.msi"
    try:
        download(url, msi, say)
        extract(msi, WORK / "x", say)
        install_files(WORK / "x", py, say)
    finally:
        shutil.rmtree(str(WORK), ignore_errors=True)
    return info


def offer(py, msg, yes, ask, help_text):
    """python.org embeddable package without Tkinter: offer to add it."""
    if not (is_embeddable(py) and "Tkinter" in msg):
        return False
    print("\nThe embedded Python is the python.org \"embeddable package\", which has no\n"
          "Tkinter. Setup can download the matching Tkinter part (tcltk.msi, ~5 MB)\n"
          "from www.python.org and add it to:\n  %s" % py.parent)
    if not yes and not ask("Add Tkinter now? [Y/n]: ", "y").lower().startswith("y"):
        return False
    try:
        add_tkinter(py)
        if os.path.realpath(sys.executable) == os.path.realpath(str(py)):   # setup itself runs on it: use Tk now
            sys.path[:0] = [str(py.parent / "DLLs"), str(py.parent / "Lib")]
        return True
    except Exception as e:
        print("\nCould not add Tkinter: %s\n%s" % (e, help_text))
        return False
