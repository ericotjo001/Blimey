"""OS launchers created by setup.py in the main folder (Windows/macOS/Linux)."""
import os
import shlex
import shutil
import stat
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from blimey import winshell  # noqa: E402

HERE = Path(__file__).resolve().parent.parent   # the main folder
EMB = HERE / "pythonemb"
EMBX = HERE / "pyembx"
EMBEDDED = ("embedded", "embx")   # interpreter inside the main folder: relative paths
MAIN = HERE / "src" / "main.py"
ICON_DIRS = (HERE / "states" / "icons",   # made by setup (iconmaker.py) for the label
             HERE / "src" / "assets")     # default "00" icon


def icon(name):
    for d in ICON_DIRS:
        if (d / name).is_file():
            return d / name
    return ICON_DIRS[-1] / name
PLATFORM = "windows" if sys.platform.startswith("win") else (
    "macos" if sys.platform == "darwin" else "linux")


def real(path):
    """Resolve symlinked directories but not the file itself."""
    path = Path(os.path.abspath(str(path)))
    return Path(os.path.realpath(str(path.parent))) / path.name


def write(path, text, executable=False, newline="\n"):
    with open(str(path), "w", encoding="utf-8", newline=newline) as f:
        f.write(text)
    if executable:
        os.chmod(str(path), os.stat(str(path)).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def rel(path):
    return real(path).relative_to(HERE).as_posix()


def unquarantine(path):
    if PLATFORM == "macos" and shutil.which("xattr"):
        subprocess.run(["xattr", "-dr", "com.apple.quarantine", str(path)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


PYW = '''"""Windows launcher: double-click to start Blimey with the configured Python."""
import json, subprocess, sys, runpy
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from blimey import winshell  # noqa: E402
HERE = Path(__file__).resolve().parent
MAIN = HERE / "src" / "main.py"
try:
    py = Path(json.loads((HERE / "states" / "config.json").read_text(encoding="utf-8"))["python"])
    if not py.is_absolute():
        py = HERE / py
    pyw = py.with_name("pythonw.exe")
    target = pyw if pyw.exists() else py
    if target.exists() and Path(sys.executable).resolve() not in (py.resolve(), pyw.resolve()):
        subprocess.Popen([str(target), str(MAIN)] + sys.argv[1:], cwd=str(HERE))
        sys.exit(0)
except (OSError, ValueError, KeyError):
    pass
sys.argv[0] = str(MAIN)
runpy.run_path(str(MAIN), run_name="__main__")
'''


def ps_quote(s):
    return "'" + str(s).replace("'", "''") + "'"


def make_lnk(lnk_expr, target, args, workdir, title):
    script = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut(%s);"
              "$s.TargetPath=%s;$s.Arguments=%s;$s.WorkingDirectory=%s;"
              "$s.IconLocation=%s;$s.Description=%s;$s.Save()"
              % (lnk_expr, ps_quote(target), ps_quote(args), ps_quote(workdir),
                 ps_quote(str(icon("blimey.ico")) + ",0"), ps_quote(title)))
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                            "-Command", script], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, universal_newlines=True, timeout=60)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def remove_old_launchers():
    """Launchers from an earlier setup (maybe another label) in the main folder."""
    for p in HERE.iterdir():
        n = p.name
        if n == "Blimey" or not n.startswith("Blimey"):
            continue
        if p.suffix in (".lnk", ".bat", ".pyw", ".desktop", ".sh") and p.is_file():
            p.unlink()
        elif p.suffix == ".app" and p.is_dir():
            shutil.rmtree(str(p))


def start_menu():
    base = os.environ.get("APPDATA")
    return Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs" if base else None


def _lnk(path, runner, args, title, aumid, notes, what):
    if not make_lnk(ps_quote(path), runner, args, HERE, title):
        notes.append("%s: FAILED to create %s" % (what, path))
        return False
    try:
        winshell.set_shortcut_app_id(path, aumid)
        notes.append("%s: %s" % (what, path))
    except Exception as e:
        notes.append("%s: %s (taskbar id not set: %r)" % (what, path, e))
    return True


def make_windows(py, mode, extra, label):
    title = "Blimey-" + label
    pyw = py.with_name("pythonw.exe")
    runner = pyw if pyw.exists() else py
    write(HERE / (title + ".pyw"), PYW)
    if mode in EMBEDDED:
        exe = '"%~dp0' + rel(runner).replace("/", "\\") + '"'
    else:
        exe = '"' + str(runner) + '"'
    write(HERE / (title + ".bat"), '@echo off\r\nstart "" ' + exe + ' "%~dp0src\\main.py" %*\r\n',
          newline="")
    notes = []
    args = '"%s"' % MAIN
    aumid = winshell.app_id(title)   # the same id the running app uses
    main_ok = _lnk(HERE / (title + ".lnk"), runner, args, title, aumid, notes, "Shortcut")
    if extra:
        # A Start-menu shortcut with the app id is what Windows uses for a taskbar
        # pin of the running window (so the pin keeps the Blimey icon).
        sm = start_menu()
        if sm is not None:
            sm.mkdir(parents=True, exist_ok=True)
            _lnk(sm / (title + ".lnk"), runner, args, title, aumid, notes, "Start menu")
        from install import desktop
        _lnk(desktop() / (title + ".lnk"), runner, args, title, aumid, notes, "Desktop")
    start = title + (".lnk" if main_ok else ".bat")
    return ("Start Blimey by double-clicking %s in the main folder.\n%s"
            % (start, "\n".join(notes)))


INFO_PLIST = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>{title}</string>
  <key>CFBundleDisplayName</key><string>{title}</string>
  <key>CFBundleIdentifier</key><string>local.portable.blimey.{ident}</string>
  <key>CFBundleExecutable</key><string>Blimey</string>
  <key>CFBundleIconFile</key><string>blimey</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleVersion</key><string>1.0</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>CFBundleDocumentTypes</key>
  <array><dict>
    <key>CFBundleTypeRole</key><string>Editor</string>
    <key>LSItemContentTypes</key>
    <array><string>public.text</string><string>public.source-code</string></array>
  </dict></array>
</dict>
</plist>
"""


def make_macos(py, mode, extra, label):
    app = HERE / ("Blimey-%s.app" % label)
    if app.exists():
        shutil.rmtree(str(app))
    (app / "Contents" / "MacOS").mkdir(parents=True)
    (app / "Contents" / "Resources").mkdir(parents=True)
    shutil.copy(str(icon("blimey.icns")), str(app / "Contents" / "Resources" / "blimey.icns"))
    ident = "".join(c if c.isalnum() else "-" for c in label)
    write(app / "Contents" / "Info.plist", INFO_PLIST.replace("{title}", "Blimey-" + label)
          .replace("{ident}", ident))
    pyref = ('"$ROOT/%s"' % rel(py)) if mode in EMBEDDED else shlex.quote(str(py))
    write(app / "Contents" / "MacOS" / "Blimey",
          '#!/bin/sh\nROOT="$(cd "$(dirname "$0")/../../.." && pwd)"\n'
          'exec %s "$ROOT/src/main.py" "$@"\n' % pyref, executable=True)
    unquarantine(app)
    unquarantine(HERE / "src" / "vendor")  # tkdnd .dylib for drag and drop
    if mode in EMBEDDED:
        unquarantine(EMB if mode == "embedded" else EMBX)
    return ("Start Blimey by double-clicking %s in the main folder.\n"
            "First launch: right-click it > Open, then confirm (macOS warns\n"
            "about apps from unidentified developers)." % app.name)


def desktop_quote(s):
    if any(c in s for c in ' \t"\'\\$`<>~|&;*?#()'):
        return '"' + "".join("\\" + c if c in '"`$\\' else c for c in s) + '"'
    return s


def make_linux(py, mode, extra, label):
    py_abs = str(py if py.is_absolute() else HERE / py)
    wmclass = "Blimey-" + label
    entry = ("[Desktop Entry]\nType=Application\nName=Blimey-%s\nComment=Portable text editor\n"
             "Exec=%s %s %%F\nPath=%s\nIcon=%s\nTerminal=false\n"
             "Categories=Development;TextEditor;Utility;\nMimeType=text/plain;\n"
             "StartupWMClass=%s\n" % (label, desktop_quote(py_abs), desktop_quote(str(MAIN)),
                                       HERE, icon("icon-256.png"), wmclass))
    desk = HERE / ("%s.desktop" % wmclass)
    write(desk, entry, executable=True)
    if shutil.which("gio"):
        subprocess.run(["gio", "set", str(desk), "metadata::trusted", "true"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pyref = ('"$ROOT/%s"' % rel(py)) if mode in EMBEDDED else shlex.quote(py_abs)
    write(HERE / ("%s.sh" % wmclass), '#!/bin/sh\nROOT="$(cd "$(dirname "$0")" && pwd)"\n'
          'exec %s "$ROOT/src/main.py" "$@"\n' % pyref, executable=True)
    msg = ("Start Blimey by double-clicking %s.desktop in the main folder (if\n"
           "your file manager asks, choose 'Allow Launching' / 'Trust'), or run ./%s.sh"
           % (wmclass, wmclass))
    if extra:
        apps = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "applications"
        apps.mkdir(parents=True, exist_ok=True)
        menu_file = apps / ("blimey-%s.desktop" % label)
        write(menu_file, entry, executable=True)
        msg += "\nAdded to the applications menu: %s" % menu_file
    return msg


