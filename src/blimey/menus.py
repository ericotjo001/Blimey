"""Menu bar and keyboard shortcuts."""
import tkinter as tk

from .paths import IS_LINUX, IS_MAC

MOD = "Command" if IS_MAC else "Control"


def _accel(key, shift=False):
    label = {"plus": "+", "minus": "-", "0": "0", "bracketleft": "[",
             "bracketright": "]"}.get(key, key.upper())
    if IS_MAC:
        return "Command-" + ("Shift-" if shift else "") + label
    return "Ctrl+" + ("Shift+" if shift else "") + label


def _seqs(key, shift=False):
    if len(key) == 1 and key.isalpha():
        if shift:
            return ["<%s-Shift-%s>" % (MOD, key.upper())]
        return ["<%s-%s>" % (MOD, key.lower()), "<%s-%s>" % (MOD, key.upper())]
    return ["<%s-%s%s>" % (MOD, "Shift-" if shift else "", key)]


def register(app, seqs, func, global_=True):
    """Bind seqs for editor text widgets (before Tk's own Text bindings) and,
    if global_, everywhere else too."""
    def handler(event=None):
        func()
        return "break"
    for s in seqs:
        app.root.bind_class("EditorShortcuts", s, handler)
        if global_:
            app.root.bind_all(s, handler)


def build(app):
    root = app.root
    mb = tk.Menu(root)

    def item(menu, label, func, key=None, shift=False, accel=None, seqs=None, global_=True):
        menu.add_command(label=label, command=func,
                         accelerator=accel or (_accel(key, shift) if key else ""))
        seqs = seqs if seqs is not None else (_seqs(key, shift) if key else [])
        register(app, seqs, func, global_)

    if IS_MAC:
        apple = tk.Menu(mb, name="apple", tearoff=0)
        mb.add_cascade(menu=apple)
        apple.add_command(label="About Blimey", command=app.about)
        root.createcommand("tk::mac::ShowPreferences", app.open_settings)

    # File
    m = tk.Menu(mb, tearoff=0)
    item(m, "New File", app.new_file, "n")
    item(m, "Open File…", app.open_dialog, "o")
    item(m, "Open Folder…", app.open_folder_dialog, "o", shift=True)
    recent = tk.Menu(m, tearoff=0, postcommand=lambda: app.fill_recent_menu(recent))
    m.add_cascade(label="Open Recent", menu=recent)
    m.add_command(label="Close Folder", command=app.close_folder)
    m.add_separator()
    item(m, "Save", app.save, "s")
    item(m, "Save As…", app.save_as, "s", shift=True)
    m.add_command(label="Save All", command=app.save_all)
    m.add_separator()
    item(m, "Close Tab", app.close_tab, "w")
    m.add_command(label="Close All Tabs", command=app.close_all)
    if not IS_MAC:
        m.add_separator()
        item(m, "Exit", app.quit, "q")
    mb.add_cascade(label="File", menu=m)

    # Edit
    m = tk.Menu(mb, tearoff=0)
    item(m, "Undo", app.undo, "z", global_=False)
    item(m, "Redo", app.redo, accel=_accel("z", True) if IS_MAC else "Ctrl+Y",
         seqs=_seqs("y") + _seqs("z", True), global_=False)
    m.add_separator()
    m.add_command(label="Cut", command=lambda: app.virtual("<<Cut>>"), accelerator=_accel("x"))
    m.add_command(label="Copy", command=lambda: app.virtual("<<Copy>>"), accelerator=_accel("c"))
    m.add_command(label="Paste", command=lambda: app.virtual("<<Paste>>"), accelerator=_accel("v"))
    item(m, "Select All", app.select_all, "a", global_=False)
    m.add_separator()
    item(m, "Find / Replace…", lambda: app.show_find(False), "f")
    item(m, "Find Next", app.find_next, accel="F3", seqs=["<F3>"])
    item(m, "Find Previous", app.find_prev, accel="Shift+F3", seqs=["<Shift-F3>"])
    item(m, "Go to Line…", app.goto_line, "g")
    m.add_separator()
    item(m, "Indent", app.indent, "bracketright", global_=False)
    item(m, "Unindent", app.dedent, "bracketleft", global_=False)
    # Sublime: Ctrl+Shift+Up/Down (macOS: Cmd+Ctrl+Up/Down)
    up = ["<Command-Control-Up>"] if IS_MAC else ["<Control-Shift-Up>"]
    down = ["<Command-Control-Down>"] if IS_MAC else ["<Control-Shift-Down>"]
    item(m, "Move Line Up", lambda: app.move_lines(-1), global_=False, seqs=up,
         accel="Command-Control-Up" if IS_MAC else "Ctrl+Shift+Up")
    item(m, "Move Line Down", lambda: app.move_lines(1), global_=False, seqs=down,
         accel="Command-Control-Down" if IS_MAC else "Ctrl+Shift+Down")
    mb.add_cascade(label="Edit", menu=m)

    # View
    m = tk.Menu(mb, tearoff=0)
    item(m, "Toggle Sidebar", app.toggle_sidebar, "h")
    item(m, "Toggle Problem Panel", app.toggle_problems, "j")
    m.add_command(label="Show Problems", command=app.show_problems_tab)
    m.add_command(label="Show Console", command=app.show_console)
    m.add_checkbutton(label="Word Wrap", variable=app.word_wrap, command=app.apply_wrap)
    m.add_separator()
    m.add_command(label="Split View", command=app.split_view)
    m.add_separator()
    item(m, "Zoom In", lambda: app.zoom(1), "plus", seqs=_seqs("plus") + _seqs("equal"))
    item(m, "Zoom Out", lambda: app.zoom(-1), "minus")
    item(m, "Reset Zoom", lambda: app.zoom(0), "0")
    m.add_separator()
    nxt = ["<Control-Tab>", "<%s-Next>" % MOD]
    prv = ["<Control-Shift-Tab>", "<%s-Prior>" % MOD]
    if IS_LINUX:
        prv.append("<Control-ISO_Left_Tab>")
    item(m, "Next Tab", lambda: app.next_tab(1), accel="Ctrl+Tab", seqs=nxt)
    item(m, "Previous Tab", lambda: app.next_tab(-1), accel="Ctrl+Shift+Tab", seqs=prv)
    mb.add_cascade(label="View", menu=m)

    # Layout
    m = tk.Menu(mb, tearoff=0)
    m.add_command(label="Single", command=lambda: app.set_layout(1, 1))
    m.add_command(label="Two Columns", command=lambda: app.set_layout(1, 2))
    m.add_command(label="Two Rows", command=lambda: app.set_layout(2, 1))
    m.add_command(label="Grid 2 × 2", command=lambda: app.set_layout(2, 2))
    m.add_command(label="Custom R × C…", command=app.custom_layout)
    m.add_separator()
    item(m, "Focus Next Pane", lambda: app.layout.focus_pane(1), accel="F6", seqs=["<F6>"])
    item(m, "Focus Previous Pane", lambda: app.layout.focus_pane(-1), accel="Shift+F6",
         seqs=["<Shift-F6>"])
    item(m, "Detach Tab to New Window", app.detach_current, "n", shift=True)
    m.add_command(label="Move Tab to Next Pane", command=lambda: app.move_tab_by(1))
    m.add_command(label="Move Tab to Previous Pane", command=lambda: app.move_tab_by(-1))
    to = tk.Menu(m, tearoff=0, postcommand=lambda: app.fill_move_menu(to))
    m.add_cascade(label="Move Tab to", menu=to)
    mb.add_cascade(label="Layout", menu=m)

    # Tools
    m = tk.Menu(mb, tearoff=0)
    item(m, "Run", app.run_current, "b")
    item(m, "Stop", app.stop_run, "b", shift=True)
    eng = tk.Menu(m, tearoff=0, postcommand=lambda: app.fill_engine_menu(eng))
    m.add_cascade(label="Engine", menu=eng)
    dirm = tk.Menu(m, tearoff=0, postcommand=lambda: app.fill_dir_menu(dirm))
    m.add_cascade(label="Directory", menu=dirm)
    m.add_separator()
    m.add_command(label="Check Syntax Now", command=app.check_now)
    m.add_command(label="Reload Checker Plugins", command=app.reload_checkers)
    m.add_separator()
    m.add_command(label="Open Settings File", command=app.open_settings)
    m.add_command(label="Open Log File", command=app.open_log)
    mb.add_cascade(label="Tools", menu=m)

    from .assistant import menu as assistant_menu
    assistant_menu.build(app, mb, item)

    if not IS_MAC:
        m = tk.Menu(mb, tearoff=0)
        m.add_command(label="About", command=app.about)
        mb.add_cascade(label="Help", menu=m)

    wheel = ["<Control-MouseWheel>", "<Control-Button-4>", "<Control-Button-5>"]
    if IS_MAC:
        wheel.append("<Command-MouseWheel>")
    for seq in wheel:
        root.bind_class("EditorShortcuts", seq, app.wheel_zoom)
        root.bind_all(seq, app.wheel_zoom)

    root.configure(menu=mb)
    return mb
