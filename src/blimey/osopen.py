"""Show a file in the OS file manager, or open it in the default web browser.

The browser is looked up explicitly: handing a file:// URL to the generic
"open" of the OS would start the program registered for the file type
(for a .py file that could even run it) instead of the browser."""
import os
import re
import shutil
import subprocess
import webbrowser
from pathlib import Path

from .paths import IS_MAC, IS_WIN

NO_WINDOW = 0x08000000 if IS_WIN else 0


def _popen(cmd):
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=NO_WINDOW)


# ---------------------------------------------------------------- file manager
def reveal(path):
    """Open the folder containing `path` with the file selected (where possible)."""
    path = Path(path)
    if IS_WIN:
        _popen(["explorer", "/select,", str(path)])
    elif IS_MAC:
        _popen(["open", "-R", str(path)])
    else:
        uri = path.as_uri()
        if shutil.which("dbus-send"):
            r = subprocess.run(
                ["dbus-send", "--session", "--print-reply", "--dest=org.freedesktop.FileManager1",
                 "/org/freedesktop/FileManager1", "org.freedesktop.FileManager1.ShowItems",
                 "array:string:%s" % uri, "string:"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
            if r.returncode == 0:
                return
        _popen(["xdg-open", str(path.parent)])


# --------------------------------------------------------------------- browser
def _windows_browser():
    import winreg  # noqa: Windows only
    key = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
        progid = winreg.QueryValueEx(k, "ProgId")[0]
    with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, progid + r"\shell\open\command") as k:
        cmd = winreg.QueryValueEx(k, "")[0]
    m = re.match(r'\s*"([^"]+)"|\s*(\S+)', cmd)
    return m.group(1) or m.group(2)


def _mac_browser():
    out = subprocess.run(
        ["defaults", "read",
         os.path.expanduser("~/Library/Preferences/com.apple.LaunchServices/"
                            "com.apple.launchservices.secure"), "LSHandlers"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True, timeout=5).stdout
    for block in out.split("}"):
        if re.search(r'LSHandlerURLScheme\s*=\s*"?https?"?;', block):
            m = re.search(r'LSHandlerRoleAll\s*=\s*"?([\w.\-]+)"?;', block)
            if m:
                return m.group(1)
    return "com.apple.Safari"


def _linux_browser_cmd(uri):
    try:
        desktop = subprocess.run(["xdg-settings", "get", "default-web-browser"],
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 universal_newlines=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        desktop = ""
    if desktop:
        if shutil.which("gtk-launch"):
            return ["gtk-launch", desktop, uri]
        if shutil.which("gio"):
            for d in ("~/.local/share/applications", "/usr/local/share/applications",
                      "/usr/share/applications", "/var/lib/flatpak/exports/share/applications"):
                f = Path(os.path.expanduser(d)) / desktop
                if f.is_file():
                    return ["gio", "launch", str(f), uri]
    for name in ("firefox", "google-chrome", "chromium", "chromium-browser", "brave-browser",
                 "microsoft-edge", "opera", "vivaldi"):
        exe = shutil.which(name)
        if exe:
            return [exe, uri]
    return None


def open_in_browser(path):
    uri = Path(path).resolve().as_uri()
    try:
        if IS_WIN:
            _popen([_windows_browser(), uri])
            return
        if IS_MAC:
            _popen(["open", "-b", _mac_browser(), uri])
            return
        cmd = _linux_browser_cmd(uri)
        if cmd:
            _popen(cmd)
            return
    except Exception:
        pass
    webbrowser.open(uri)
