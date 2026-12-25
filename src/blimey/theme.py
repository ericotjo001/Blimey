"""Colour palette derived from the Pygments style, and ttk styling."""
import tkinter.font as tkfont
from tkinter import ttk

from .paths import IS_LINUX


def _rgb(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(c)))) for c in rgb)


def mix(a, b, t):
    ra, rb = _rgb(a), _rgb(b)
    return _hex([x + (y - x) * t for x, y in zip(ra, rb)])


def luminance(h):
    r, g, b = _rgb(h)
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255.0


def valid(color):
    try:
        _rgb(color)
        return color.startswith("#")
    except (ValueError, AttributeError):
        return False


def make_palette(bg, fg, select=None):
    dark = luminance(bg) < 0.5
    toward = "#ffffff" if dark else "#000000"
    # Selection: a clearly visible neutral grey (the style's own highlight colour is
    # often too close to the background); syntax colours stay on top of it.
    grey = "#b4b4b4" if dark else "#7a7a7a"
    select = mix(bg, grey, 0.5 if dark else 0.42)
    select_inactive = mix(bg, grey, 0.34 if dark else 0.28)
    return {
        "dark": dark,
        "bg": bg,
        "fg": fg,
        "cursor": fg,
        "select": select,
        "select_inactive": select_inactive,
        "curline": mix(bg, toward, 0.045),
        "found": mix(bg, "#e6b422", 0.35),
        "gutter_bg": bg,
        "gutter_fg": mix(bg, fg, 0.38),
        "gutter_fg_active": mix(bg, fg, 0.85),
        "ui_bg": mix(bg, "#000000", 0.22 if dark else 0.06),
        "ui_alt": mix(bg, toward, 0.07),
        "ui_fg": mix(fg, bg, 0.12),
        "ui_dim": mix(fg, bg, 0.45),
        "border": mix(bg, "#000000", 0.45 if dark else 0.18),
        "status_bg": mix(bg, "#000000", 0.32 if dark else 0.10),
        "error": "#f44747" if dark else "#d11a1a",
        "warning": "#e5c07b" if dark else "#b8860b",
    }


def apply(root, pal):
    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")
    bg, fg = pal["bg"], pal["fg"]
    ui_bg, ui_fg, alt = pal["ui_bg"], pal["ui_fg"], pal["ui_alt"]
    dim, border, sel = pal["ui_dim"], pal["border"], pal["select"]
    base = tkfont.nametofont("TkDefaultFont")
    head_font = tkfont.Font(root, family=base.actual("family"),
                            size=max(7, base.actual("size") - 1), weight="bold")
    root._head_font = head_font  # keep a reference
    root.configure(background=ui_bg)

    style.configure(".", background=ui_bg, foreground=ui_fg, fieldbackground=alt,
                    bordercolor=border, lightcolor=ui_bg, darkcolor=ui_bg,
                    troughcolor=ui_bg, selectbackground=sel, selectforeground=fg,
                    insertcolor=fg, focuscolor=sel)
    style.map(".", foreground=[("disabled", dim)])
    style.configure("TButton", background=alt, padding=(10, 3))
    style.map("TButton", background=[("pressed", sel), ("active", mix(alt, fg, 0.12))])
    style.configure("TCheckbutton", indicatorbackground=alt, indicatorforeground=fg)
    style.map("TCheckbutton", background=[("active", ui_bg)],
              indicatorbackground=[("selected", sel), ("active", alt)])
    style.configure("TEntry", fieldbackground=alt, foreground=fg, insertcolor=fg)
    style.configure("TSpinbox", fieldbackground=alt, foreground=fg, arrowcolor=ui_fg)
    style.configure("TCombobox", fieldbackground=alt, foreground=fg, arrowcolor=ui_fg,
                    background=alt, selectbackground=alt, selectforeground=fg)
    style.map("TCombobox", fieldbackground=[("readonly", alt)], foreground=[("readonly", fg)],
              selectbackground=[("readonly", alt)], selectforeground=[("readonly", fg)])
    root.option_add("*TCombobox*Listbox.background", alt)
    root.option_add("*TCombobox*Listbox.foreground", fg)
    root.option_add("*TCombobox*Listbox.selectBackground", sel)

    style.configure("TNotebook", background=ui_bg, borderwidth=0, tabmargins=(4, 2, 0, 0))
    style.configure("TNotebook.Tab", background=ui_bg, foreground=dim, padding=(12, 3),
                    borderwidth=1, lightcolor=ui_bg, bordercolor=border)
    style.map("TNotebook.Tab",
              background=[("selected", mix(bg, "#ffffff" if pal["dark"] else "#000000", 0.12)),
                          ("active", alt)],
              foreground=[("selected", fg), ("active", ui_fg)],
              bordercolor=[("selected", mix(fg, bg, 0.3))],
              expand=[("selected", (0, 0, 0, 0))])

    line = tkfont.Font(root, font=base).metrics("linespace")
    style.configure("Treeview", background=ui_bg, fieldbackground=ui_bg,
                    foreground=ui_fg, borderwidth=0, rowheight=int(line * 1.45))
    style.map("Treeview", background=[("selected", sel)], foreground=[("selected", fg)])
    style.configure("Treeview.Heading", background=ui_bg, foreground=dim,
                    relief="flat", borderwidth=0)
    style.map("Treeview.Heading", background=[("active", alt)])

    style.configure("TScrollbar", background=alt, troughcolor=bg, bordercolor=bg,
                    arrowcolor=dim, lightcolor=alt, darkcolor=alt, gripcount=0)
    style.map("TScrollbar", background=[("active", mix(alt, fg, 0.18))])
    style.configure("TPanedwindow", background=border)
    style.configure("Sash", sashthickness=4, gripcount=0, background=border,
                    lightcolor=border, bordercolor=border)

    style.configure("Editor.TFrame", background=bg)
    style.configure("Header.TLabel", background=ui_bg, foreground=dim,
                    padding=(10, 5), font=head_font)
    style.configure("Status.TFrame", background=pal["status_bg"])
    style.configure("Status.TLabel", background=pal["status_bg"], foreground=ui_fg,
                    padding=(8, 2))

    if IS_LINUX:  # native menus elsewhere
        for opt, val in (("background", ui_bg), ("foreground", ui_fg),
                         ("activeBackground", sel), ("activeForeground", fg),
                         ("relief", "flat"), ("borderWidth", 1)):
            root.option_add("*Menu." + opt, val)
