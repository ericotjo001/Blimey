"""Windows taskbar identity for a top-level window (see winshell.py)."""
import sys
from pathlib import Path

from .log import log
from .paths import IS_WIN, SRC_DIR, app_title, icon_dir, wm_class


def apply_identity(app, top):
    """Windows: make a pinned Blimey window keep the Blimey icon (instead
    of pythonw.exe's) and share one taskbar button with Blimey.lnk."""
    if not IS_WIN:
        return
    from . import winshell
    state = {"hwnd": None}

    def apply(event=None):
        if event is not None and event.widget is not top:
            return
        try:
            hwnd = int(top.wm_frame(), 16)
            if not hwnd or hwnd == state["hwnd"]:
                return
            exe = Path(sys.executable)
            pyw = exe.with_name("pythonw.exe")
            exe = pyw if pyw.exists() else exe
            aumid = winshell.app_id(wm_class())
            winshell.set_window_identity(
                hwnd, aumid, '"%s" "%s"' % (exe, SRC_DIR / "main.py"), app_title(),
                "%s,0" % (icon_dir() / "blimey.ico"))
            state["hwnd"] = hwnd
            log.info("taskbar: window %#x identity set (%s)", hwnd, aumid)
        except Exception as e:
            log.warning("taskbar: window identity not set: %r", e)
    top.bind("<Map>", apply, add="+")   # the frame HWND exists once mapped
    top.after(500, apply)
