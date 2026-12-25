#!/usr/bin/env python3
"""Blimey setup: pick an interpreter, write states/config.json and create
the OS launcher in the main folder. Started by installer-windows/setup.bat,
installer-macos/setup.command or installer-linux/setup.sh.

Options: --mode system|embedded|embx   choose without asking (embx = pyembx/,
                                  downloaded if missing)
         --label LABEL            label of this copy (default 00): folder Blimey-LABEL,
                                  icon text, window title; copies with different
                                  labels live side by side
         --dest FOLDER            put Blimey-LABEL in FOLDER (default: Desktop)
         --yes                    accept defaults, no questions
         --extra / --no-extra     also / don't create the optional OS-wide launcher
         --no-gui                 console prompts instead of a window
Kept compatible with Python 3.6+ so it can explain an old interpreter.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from launchers import (make_linux, make_macos, make_windows, rel,  # noqa: E402
                       remove_old_launchers, unquarantine)  # noqa: E402
import embfix  # noqa: E402
import embx  # noqa: E402
import install  # noqa: E402
from finish import finished, warnings_in  # noqa: E402
from blimey import VERSION  # noqa: E402

HERE = Path(__file__).resolve().parent.parent   # the main folder
SRC = HERE / "src"
EMB = HERE / "pythonemb"
EMBX = embx.EMBX   # pyembx/: python-build-standalone, includes Tkinter
STATES = HERE / "states"
CONFIG = STATES / "config.json"
MAIN = SRC / "main.py"
ASSETS = SRC / "assets"
NAME = "Blimey"
MIN = (3, 9)
EMB_CANDIDATES = ["python.exe", "python/python.exe", "python/bin/python3", "bin/python3"]
MODES = ("system", "embx", "embedded")
EMBEDDED = ("embedded", "embx")   # stored relative to the main folder
LABELS = {"system": "System Python",
          "embx": "Portable Python with Tkinter (pyembx/)",
          "embedded": "Embedded Python (pythonemb/)"}
TITLE = "Blimey %s setup" % VERSION
RUN = {"gui": False, "args": None}   # for the "Press Enter" pause in console mode
PLATFORM = "windows" if sys.platform.startswith("win") else (
    "macos" if sys.platform == "darwin" else "linux")
EXTRA_QUESTION = {
    "windows": ("Also add shortcuts to the Start menu and Desktop "
                "(recommended: lets a taskbar pin keep the Blimey icon)"),
    "linux": "Also add Blimey to the applications menu (~/.local/share/applications)",
    "macos": None,
}
HELP_NO_PYTHON = (
    "Install Python 3.9+ with Tkinter (python.org installers include it), OR let setup\n"
    "download a portable Python with Tkinter into pyembx (choose that option), OR unzip a\n"
    "python-build-standalone build into pyembx yourself (see pyembx/README.txt),\n"
    "then run setup again.")

CHECK = r'''
import json, sys
r = {"version": list(sys.version_info[:3]), "tk": False, "tkver": "", "error": ""}
try:
    import tkinter
    tkinter.Tcl()
    r["tk"] = True
    r["tkver"] = str(tkinter.TkVersion)
except Exception as e:
    r["error"] = "%s: %s" % (type(e).__name__, e)
print("@@" + json.dumps(r))
'''


# ----------------------------------------------------------------- discovery
def real(path):
    """Resolve symlinked directories but not the file itself (interpreters are
    often symlinks, e.g. bin/python3 -> python3.12)."""
    path = Path(os.path.abspath(str(path)))
    return Path(os.path.realpath(str(path.parent))) / path.name


def inside(path, folder):
    try:
        real(path).relative_to(Path(os.path.realpath(str(folder))))
        return True
    except (ValueError, OSError):
        return False


def find_embedded(folder=None):
    if folder is not None:   # pyembx/
        return embx.find()
    for cand in EMB_CANDIDATES:
        p = EMB / cand
        if p.is_file():
            return p
    # Windows "Extract All" puts a zip into its own subfolder, e.g.
    # pythonemb/python-3.15.2-embed-amd64/python.exe
    for p in sorted(EMB.glob("*/python.exe")) + sorted(EMB.glob("*/bin/python3")):
        if p.is_file():
            return p
    return None


def find_system():
    def ours(p):
        return inside(p, EMB) or inside(p, EMBX)
    if sys.executable and not ours(sys.executable):
        return Path(sys.executable)
    for name in ("python3", "python"):
        w = shutil.which(name)
        if w and not ours(w):
            return Path(w)
    if PLATFORM == "windows" and shutil.which("py"):
        try:
            out = subprocess.run(["py", "-3", "-c", "import sys; print(sys.executable)"],
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 universal_newlines=True, timeout=30)
            exe = out.stdout.strip()
            if exe and not ours(exe):
                return Path(exe)
        except (OSError, subprocess.SubprocessError):
            pass
    return None


def validate(py):
    """Return (ok, message)."""
    if py is None:
        return False, "not found"
    for d in (EMB, EMBX):
        if PLATFORM == "macos" and inside(py, d):
            unquarantine(d)
    try:
        out = subprocess.run([str(py), "-c", CHECK], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, universal_newlines=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        return False, "could not run it (%s)" % e
    lines = [l for l in out.stdout.splitlines() if l.startswith("@@")]
    if not lines:
        tail = (out.stderr or "").strip().splitlines()[-1:] or [""]
        return False, "it did not run correctly (exit code %s) %s" % (out.returncode, tail[0])
    info = json.loads(lines[-1][2:])
    ver = ".".join(str(x) for x in info["version"])
    if tuple(info["version"][:2]) < MIN:
        return False, "Python %s is too old (3.9 or newer is needed)" % ver
    if not info["tk"]:
        return False, "Python %s has no working Tkinter (%s)" % (ver, info["error"])
    return True, "Python %s with Tk %s" % (ver, info["tkver"])


# ------------------------------------------------------------------ choosing
def gui_choose(opts, default, extra_q, dest_default, label_default):
    import tkinter as tk
    from tkinter import messagebox, ttk
    result = {}
    root = tk.Tk()
    root.title(TITLE)
    try:
        root._icon = tk.PhotoImage(file=str(ASSETS / "icon-64.png"))
        root.iconphoto(True, root._icon)
    except tk.TclError:
        pass
    frm = ttk.Frame(root, padding=16)
    frm.pack(fill="both", expand=True)
    ttk.Label(frm, text=TITLE, font=("TkDefaultFont", 14, "bold")).pack(anchor="w")
    ttk.Label(frm, text="Detected OS: %s.  Which Python should run Blimey?" % PLATFORM
              ).pack(anchor="w", pady=(4, 10))
    var = tk.StringVar(value=default)
    extra = tk.BooleanVar(value=PLATFORM == "windows")
    infos = {}

    def describe(mode):
        o = opts[mode]
        txt = "%s %s\n%s" % ("✓" if o["ok"] else "✗", o["path"] or "(not found)", o["msg"])
        infos[mode].configure(text=txt, fg="#1a7f37" if o["ok"] else "#c62828")

    for mode in MODES:
        ttk.Radiobutton(frm, text=LABELS[mode] + ("  (default)" if mode == "system" else ""),
                        variable=var, value=mode).pack(anchor="w")
        infos[mode] = tk.Label(frm, justify="left", wraplength=560)
        infos[mode].pack(anchor="w", padx=(24, 0), pady=(0, 2 if mode == "embx" else 8))
        describe(mode)
        if mode == "embx" and not opts["embx"]["ok"]:
            dl = ttk.Button(frm, text="Download it (%s)" % embx.SIZE_HINT)
            dl.pack(anchor="w", padx=(24, 0), pady=(0, 8))
            dl.configure(command=lambda b=dl: download_embx(b))

    def download_embx(button):
        import threading
        state = {"msg": "", "done": False, "error": None}

        def work():
            try:
                embx.fetch(lambda s: state.update(msg=s))
            except Exception as e:
                state["error"] = e
            state["done"] = True

        def poll():
            if not state["done"]:
                infos["embx"].configure(text=state["msg"] or "Starting ...", fg="#555")
                root.after(200, poll)
                return
            button.configure(state="normal")
            if state["error"] is not None:
                describe("embx")
                messagebox.showerror(TITLE, "Could not get the portable Python:\n%s\n\n%s"
                                     % (state["error"], HELP_NO_PYTHON), parent=root)
                return
            path = embx.find()
            ok, msg = validate(path)
            opts["embx"] = {"path": str(path) if path else "", "ok": ok, "msg": msg}
            describe("embx")
            if ok:
                var.set("embx")
                button.pack_forget()
        button.configure(state="disabled")
        threading.Thread(target=work, daemon=True).start()
        poll()
    if extra_q:
        ttk.Checkbutton(frm, text=extra_q, variable=extra).pack(anchor="w", pady=(4, 0))

    lrow = ttk.Frame(frm)
    lrow.pack(fill="x", pady=(14, 0))
    ttk.Label(lrow, text="Label for this copy:").pack(side="left")
    label = tk.StringVar(value=label_default)
    ttk.Entry(lrow, textvariable=label, width=14).pack(side="left", padx=6)
    ttk.Label(lrow, text="(icon shows its first 2 characters; use a new label for another copy)",
              foreground="#555").pack(side="left")
    ttk.Label(frm, text="Where should the Blimey folder go?").pack(anchor="w", pady=(10, 2))
    row = ttk.Frame(frm)
    row.pack(fill="x")
    where = tk.StringVar(value=str(dest_default))
    ttk.Entry(row, textvariable=where, width=60).pack(side="left", fill="x", expand=True)

    def browse():
        from tkinter import filedialog
        d = filedialog.askdirectory(parent=root, initialdir=where.get(),
                                    title="Folder to put Blimey in")
        if d:
            where.set(d)
    ttk.Button(row, text="Browse…", command=browse).pack(side="left", padx=(6, 0))
    ttk.Button(row, text="Keep Here", command=lambda: where.set(str(HERE))
               ).pack(side="left", padx=(6, 0))
    result_lbl = ttk.Label(frm, text="", foreground="#555")
    result_lbl.pack(anchor="w", pady=(2, 0))

    def show_target(*_):
        if install.check_label(label.get()):
            result_lbl.configure(text="(invalid label: letters, digits, - and _ only)")
            return
        t = install.target_for(where.get(), label.get())
        existing = t != HERE and install.is_install(t)
        extra_txt = ("   (current location, nothing is copied)" if t == HERE else
                     "   (existing copy: program updated, states kept)" if existing else "")
        result_lbl.configure(text="→ %s%s" % (t, extra_txt))
        if existing and t != last["target"]:   # preselect the Python that copy uses
            old_mode = install.existing_config(t).get("mode")
            if old_mode in opts and opts[old_mode]["ok"]:
                var.set(old_mode)
        last["target"] = t
    last = {"target": None}
    for v in (where, label):
        v.trace_add("write", show_target) if hasattr(v, "trace_add") else \
            v.trace("w", show_target)
    show_target()

    def install_now():
        mode = var.get()
        others = [m for m in MODES if m != mode and opts[m]["ok"]]
        if not opts[mode]["ok"]:
            if not others:
                messagebox.showerror(TITLE, "No Python can be used yet.\n\n"
                                     + HELP_NO_PYTHON, parent=root)
                return
            other = others[0]
            if not messagebox.askyesno(TITLE, "%s can't be used: %s.\n\nUse %s instead?"
                                       % (LABELS[mode], opts[mode]["msg"], LABELS[other]),
                                       parent=root):
                return
            mode = other
        err = install.check_label(label.get())
        dest = None if err else install.target_for(where.get(), label.get())
        err = err or install.check_target(dest)
        if err:
            messagebox.showerror(TITLE, err, parent=root)
            return
        result.update(mode=mode, extra=extra.get(), dest=dest, label=label.get())
        root.destroy()

    btns = ttk.Frame(frm)
    btns.pack(fill="x", pady=(14, 0))
    ttk.Button(btns, text="Cancel", command=root.destroy).pack(side="right")
    ttk.Button(btns, text="Install", command=install_now).pack(side="right", padx=6)
    root.mainloop()
    return result or None


def ask(prompt, default=""):
    try:
        ans = input(prompt).strip()
    except EOFError:
        return default
    return ans or default


def get_embx(opts, yes):
    """Console: offer to download pyembx/; update opts. True if it can be used now."""
    if opts["embx"]["ok"] or not embx.offer(yes, ask, HELP_NO_PYTHON):
        return opts["embx"]["ok"]
    path = embx.find()
    ok, msg = validate(path)
    opts["embx"] = {"path": str(path) if path else "", "ok": ok, "msg": msg}
    print("%s %s" % ("OK " if ok else "NO ", msg))
    return ok


def console_choose(opts, default, extra_q, args, dest_default, label_default):
    print("\nBlimey setup  (OS: %s)\n" % PLATFORM)
    for i, mode in enumerate(MODES, 1):
        o = opts[mode]
        print("  %d) %s\n     %s %s\n     %s\n" % (i, LABELS[mode], "OK " if o["ok"] else "NO ",
                                                 o["path"] or "(not found)", o["msg"]))
    mode = args.mode
    if mode is None:
        mode = default
        if not args.yes:
            n = ask("Choose 1, 2 or 3 [%d]: " % (MODES.index(default) + 1))
            mode = dict(zip("123", MODES)).get(n, default)
    if not opts[mode]["ok"] and mode == "embx":
        get_embx(opts, args.yes)   # download it (asks first)
    others = [m for m in MODES if m != mode and opts[m]["ok"]]
    if not opts[mode]["ok"]:
        print("%s can't be used: %s." % (LABELS[mode], opts[mode]["msg"]))
        if not others and mode != "embx" and get_embx(opts, args.yes):
            others = ["embx"]
        if not others:
            print("\nNo Python can be used.\n" + HELP_NO_PYTHON)
            return None
        other = others[0]
        if args.yes or ask("Use %s instead? [Y/n]: " % LABELS[other], "y").lower().startswith("y"):
            mode = other
        else:
            return None
    win = PLATFORM == "windows"
    extra = win if args.extra is None else bool(args.extra)
    if extra_q and args.extra is None and not args.yes:
        extra = ask("%s? [%s]: " % (extra_q, "Y/n" if win else "y/N"),
                    "y" if win else "n").lower().startswith("y")
    label = args.label or label_default
    if args.label is None and not args.yes:
        label = ask("\nLabel for this copy (folder Blimey-LABEL, icon text) [%s]: "
                    % label_default, label_default)
    err = install.check_label(label)
    if err:
        print(err)
        return None
    dest = install.target_for(args.dest or dest_default, label)
    if args.dest is None and not args.yes and not args.here:
        print("\nWhere should Blimey-%s go? (Enter = %s, '.' = keep it here)"
              % (label, dest_default))
        ans = ask("Folder: ", str(dest_default))
        dest = install.target_for(HERE if ans == "." else ans, label)
    if args.here:
        dest = HERE
    err = install.check_target(dest)
    if err:
        print(err)
        return None
    return {"mode": mode, "extra": extra, "dest": dest, "label": label}


# ---------------------------------------------------------------------- main
def report(text, gui, error=False):
    print(("\nERROR: " if error else "\n") + text)
    if gui:
        try:
            import tkinter as tk
            from tkinter import messagebox
            r = tk.Tk()
            r.withdraw()
            (messagebox.showerror if error else messagebox.showinfo)(TITLE, text)
            r.destroy()
        except Exception:
            pass


def relocate(choice, mode, py, gui):
    """Copy the main folder to choice["dest"] and run setup there."""
    dest = choice["dest"]
    print("\nCopying Blimey to %s ..." % dest)
    try:
        updated = install.copy_to(dest)
    except Exception as e:
        report("Could not copy Blimey to %s:\n%s" % (dest, e), gui, error=True)
        return 1
    child_py = dest / rel(py) if mode in EMBEDDED else py
    cmd = [str(child_py), str(dest / "src" / "setup.py"), "--mode", mode, "--yes", "--here",
           "--label", choice["label"],
           "--extra" if choice["extra"] else "--no-extra"]
    out = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         universal_newlines=True)
    text = out.stdout.strip()
    if out.returncode != 0:
        report("Blimey was copied to %s, but setup there failed:\n\n%s" % (dest, text),
               gui, error=True)
        return 1
    finished(dest, choice["label"], updated, warnings_in(text), gui)
    return 0


def main():
    ap = argparse.ArgumentParser(description="Set up Blimey.")
    ap.add_argument("--mode", choices=list(MODES))
    ap.add_argument("--yes", action="store_true")
    ap.add_argument("--extra", dest="extra", action="store_true", default=None)
    ap.add_argument("--no-extra", dest="extra", action="store_false")
    ap.add_argument("--no-gui", action="store_true")
    ap.add_argument("--dest", help="folder to put Blimey-LABEL in (default: Desktop)")
    ap.add_argument("--label", help="label of this copy (default: 00)")
    ap.add_argument("--here", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()

    emb, system, emx = find_embedded(), find_system(), find_embedded(EMBX)
    opts = {}
    for mode, path in (("system", system), ("embx", emx), ("embedded", emb)):
        ok, msg = validate(path)
        if mode == "embedded" and path is not None and not ok and embfix.offer(
                path, msg, args.yes, ask, HELP_NO_PYTHON):
            ok, msg = validate(path)
        if path is None and mode == "embedded":
            msg = "pythonemb/ is empty - see pythonemb/README.txt"
        if path is None and mode == "embx":
            msg = "pyembx/ is empty - setup can download it (%s)" % embx.SIZE_HINT
        opts[mode] = {"path": str(path) if path else "", "ok": ok, "msg": msg}
    default = next((m for m in MODES if opts[m]["ok"]), "embx")

    gui = False
    dest_default = HERE.parent if args.here else install.desktop()
    if not (args.no_gui or args.yes or args.mode or args.here):
        try:
            import tkinter
            tkinter.Tk().destroy()
            gui = True
        except Exception:
            gui = False
    RUN.update(gui=gui, args=args)
    extra_q = EXTRA_QUESTION[PLATFORM]
    label_default = args.label or install.current_label()
    choice = (gui_choose(opts, default, extra_q, dest_default, label_default) if gui
              else console_choose(opts, default, extra_q, args, dest_default, label_default))
    if not choice:
        report("Setup cancelled - nothing was changed.", gui)
        return 1

    mode = choice["mode"]
    py = Path(opts[mode]["path"])
    if choice["dest"] != HERE:
        return relocate(choice, mode, py, gui)
    stored = rel(py) if mode in EMBEDDED else str(py)
    STATES.mkdir(exist_ok=True)
    cfg = install.existing_config(HERE)   # re-run / update: keep what is there
    old = cfg.get("python")
    keep = (cfg.get("mode") == mode and isinstance(old, str) and old
            and (Path(old) if Path(old).is_absolute() else HERE / old).is_file())
    if not keep:
        cfg["python"] = stored
    cfg.update(mode=mode, label=choice["label"])
    with open(str(CONFIG), "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    try:
        import iconmaker
        iconmaker.make_icons(choice["label"], STATES / "icons")
    except Exception as e:  # launchers fall back to src/assets icons
        print("Could not make the labelled icon (%s); using the default one." % e)
    try:
        remove_old_launchers()
        maker = {"windows": make_windows, "macos": make_macos, "linux": make_linux}[PLATFORM]
        note = maker(py, mode, choice["extra"], choice["label"])
    except Exception as e:
        report("config.json was written, but creating the launcher failed:\n%s\n\n"
               "You can still start Blimey with:\n  %s %s" % (e, py, MAIN), gui, error=True)
        return 1
    if args.here:   # child of relocate(): the parent shows the final message
        print("Setup complete (%s: %s).\n\n%s" % (LABELS[mode], opts[mode]["msg"], note))
    else:
        finished(HERE, choice["label"], False, warnings_in(note), gui)
    return 0


def wait_if_console(gui, args):
    """The setup window closes by itself, so in console mode let the user read."""
    if args is None:
        return
    if not gui and not args.here and not args.yes and sys.stdin and sys.stdin.isatty():
        try:
            input("\nPress Enter to close...")
        except (EOFError, KeyboardInterrupt):
            pass


if __name__ == "__main__":
    code = main()
    wait_if_console(RUN["gui"], RUN["args"])
    sys.exit(code)
