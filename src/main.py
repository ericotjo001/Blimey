"""Blimey entry point: python src/main.py [files or folders...]"""
import sys
import traceback
from pathlib import Path

SRC = Path(__file__).resolve().parent
ROOT = SRC.parent
for _p in (str(SRC), str(SRC / "vendor")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _fatal(msg):
    try:
        (ROOT / "states").mkdir(exist_ok=True)
        with open(str(ROOT / "states" / "blimey.log"), "a", encoding="utf-8") as f:
            f.write(msg + "\n")
    except OSError:
        pass
    if sys.stderr is not None:
        sys.stderr.write(msg + "\n")
    try:
        import tkinter
        from tkinter import messagebox
        r = tkinter.Tk()
        r.withdraw()
        messagebox.showerror("Blimey", msg[-2000:])
        r.destroy()
    except Exception:
        pass
    sys.exit(1)


def main():
    if sys.version_info < (3, 9):
        _fatal("Blimey needs Python 3.9 or newer (this is %s). Re-run setup."
               % sys.version.split()[0])
    try:
        import tkinter  # noqa: F401
    except ImportError:
        _fatal("This Python has no Tkinter. Re-run setup and choose another interpreter.")
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    from blimey import log as app_log
    app_log.setup()
    if sys.platform.startswith("win"):
        # own taskbar identity (icon, pinning, grouping) per labelled copy
        try:
            from blimey import winshell
            from blimey.paths import wm_class
            winshell.set_process_app_id(winshell.app_id(wm_class()))
            app_log.log.info("taskbar: process AppUserModelID = %s", winshell.get_process_app_id())
        except Exception as e:
            app_log.log.warning("taskbar: process AppUserModelID not set: %r", e)
    from blimey.app import BlimeyApp
    files = [a for a in sys.argv[1:] if not a.startswith("-psn_")]  # macOS Finder arg
    BlimeyApp(files).run()


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except BaseException:
        _fatal("Blimey crashed:\n" + traceback.format_exc())
