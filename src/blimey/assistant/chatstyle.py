"""Light colour scheme of the Ollama chat window (independent of the editor
theme): ttk styles prefixed "Chat." and the palette used by render.py."""
from tkinter import ttk

PAL = {
    "win": "#eef1ec",       # window, frames, chat background
    "fg": "#1e2a20",
    "dim": "#68736a",
    "name": "#2d6a3e",      # "You" / "Assistant": darkish green
    "user_bg": "#e2e7df",   # user message: a shade darker than the window
    "ai_bg": "#d7ded3",     # assistant message: one more shade darker
    "code_bg": "#eaeee7",   # code blocks inside an assistant message
    "ic_bg": "#c8d1c3",     # `inline code`
    "input": "#ffffff",
    "btn": "#dde4d9",
    "btn_hi": "#cbd5c6",
    "border": "#b6c1b1",
    "select": "#b9d4bf",
    "error": "#b3261e",
    "warn": "#8a5a00",
}

_done = set()


def apply(root):
    """Create the Chat.* ttk styles (once per Tk interpreter)."""
    if str(root) in _done:
        return
    _done.add(str(root))
    p = PAL
    s = ttk.Style(root)
    s.configure("Chat.TFrame", background=p["win"])
    s.configure("Chat.TLabel", background=p["win"], foreground=p["fg"])
    s.configure("Chat.Dim.TLabel", background=p["win"], foreground=p["dim"])
    s.configure("Chat.TButton", background=p["btn"], foreground=p["fg"],
                bordercolor=p["border"], lightcolor=p["btn"], darkcolor=p["btn"],
                focuscolor=p["border"])
    s.map("Chat.TButton", background=[("disabled", p["win"]), ("pressed", p["btn_hi"]),
                                      ("active", p["btn_hi"])],
          foreground=[("disabled", p["dim"])])
    s.configure("Chat.TCheckbutton", background=p["win"], foreground=p["fg"],
                indicatorbackground=p["input"], indicatorforeground=p["fg"])
    s.map("Chat.TCheckbutton", background=[("active", p["win"])])
    s.configure("Chat.TCombobox", fieldbackground=p["input"], background=p["btn"],
                foreground=p["fg"], arrowcolor=p["fg"], bordercolor=p["border"],
                lightcolor=p["input"], darkcolor=p["input"], selectbackground=p["select"],
                selectforeground=p["fg"])
    s.map("Chat.TCombobox", fieldbackground=[("readonly", p["input"])],
          foreground=[("readonly", p["fg"])], background=[("active", p["btn_hi"])])
    s.configure("Chat.Vertical.TScrollbar", background=p["btn"], troughcolor=p["win"],
                bordercolor=p["win"], arrowcolor=p["fg"], lightcolor=p["btn"],
                darkcolor=p["btn"])


def combobox(cb):
    """Light drop-down list for a Chat.TCombobox."""
    try:
        pop = cb.tk.call("ttk::combobox::PopdownWindow", cb)
        cb.tk.call("%s.f.l" % pop, "configure", "-background", PAL["input"],
                   "-foreground", PAL["fg"], "-selectbackground", PAL["select"],
                   "-selectforeground", PAL["fg"])
    except Exception:
        pass
