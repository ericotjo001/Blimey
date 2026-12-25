"""Pygments-based syntax highlighting, applied only to the visible lines."""
import tkinter as tk
from pathlib import Path

from .log import log

try:
    from pygments.lexers import get_lexer_for_filename
    from pygments.styles import get_style_by_name
    from pygments.token import Token
    from pygments.util import ClassNotFound
    HAVE_PYGMENTS = True
except Exception as _e:  # vendored copy missing or broken: run without colours
    HAVE_PYGMENTS = False
    log.warning("Pygments unavailable, highlighting disabled: %s", _e)

CONTEXT = 200       # extra lines lexed above the viewport for correct state
MARGIN = 30         # lines highlighted above/below the viewport
MAX_CHUNK = 400000  # skip pathological single-line monsters


class Styler:
    """Maps Pygments token types to Tk tag options; caches lexers."""

    def __init__(self, style_name, fonts):
        self.fonts = fonts
        self.style = None
        self._tags = {}
        self._lexers = {}
        if HAVE_PYGMENTS:
            try:
                self.style = get_style_by_name(style_name)
            except ClassNotFound:
                log.warning("Unknown pygments_style %r, using monokai", style_name)
                self.style = get_style_by_name("monokai")

    def colors(self):
        """Return (background, foreground, selection) for the editor."""
        if self.style is None:
            return "#272822", "#f8f8f2", "#49483e"
        bg = self.style.background_color or "#ffffff"
        if not bg.startswith("#"):
            bg = "#ffffff"
        fg = self.style.style_for_token(Token).get("color")
        fg = "#" + fg if fg else None
        if not fg:
            from .theme import luminance
            fg = "#f8f8f2" if luminance(bg) < 0.5 else "#202020"
        return bg, fg, self.style.highlight_color

    def tag_for(self, ttype):
        try:
            return self._tags[ttype]
        except KeyError:
            pass
        st = self.style.style_for_token(ttype)
        opts = {}
        if st.get("color"):
            opts["foreground"] = "#" + st["color"]
        if st.get("bgcolor") and ("#" + st["bgcolor"]) != self.style.background_color:
            opts["background"] = "#" + st["bgcolor"]
        bold, italic = st.get("bold"), st.get("italic")
        if bold and italic:
            opts["font"] = self.fonts["bolditalic"]
        elif bold:
            opts["font"] = self.fonts["bold"]
        elif italic:
            opts["font"] = self.fonts["italic"]
        if st.get("underline"):
            opts["underline"] = True
        result = ("pyg:" + str(ttype), opts) if opts else None
        self._tags[ttype] = result
        return result

    def lexer_for(self, path):
        if not HAVE_PYGMENTS or self.style is None or not path:
            return None
        name = Path(path).name
        key = Path(path).suffix.lower() or name.lower()
        if key in self._lexers:
            return self._lexers[key]
        try:
            lexer = get_lexer_for_filename(name, stripnl=False, stripall=False,
                                           ensurenl=False)
            if lexer.name == "Text only":
                lexer = None
        except ClassNotFound:
            lexer = None
        except Exception:
            log.exception("Lexer lookup failed for %s", name)
            lexer = None
        self._lexers[key] = lexer
        return lexer


class Highlighter:
    """Incremental highlighter for one Text widget."""

    def __init__(self, text, styler, on_new_tags):
        self.text = text
        self.styler = styler
        self.on_new_tags = on_new_tags
        self.lexer = None
        self._done = set()
        self._configured = set()
        self._job = None

    def language(self):
        return self.lexer.name if self.lexer is not None else "Plain Text"

    def set_lexer(self, lexer):
        if lexer is self.lexer:
            return
        self.clear()
        self.lexer = lexer
        self.schedule(1)

    def clear(self):
        for tag in self._configured:
            self.text.tag_remove(tag, "1.0", "end")
        self._done.clear()

    def invalidate(self):
        self._done.clear()
        self.schedule(10)

    def on_edit(self):
        self._done.clear()
        self.schedule(40)

    def schedule_view(self):
        self.schedule(10)

    def schedule(self, delay):
        if self.lexer is None or self._job is not None:
            return
        self._job = self.text.after(delay, self._run)

    def _run(self):
        self._job = None
        try:
            self.refresh()
        except tk.TclError:
            pass  # widget went away
        except Exception:
            log.exception("Highlighting failed; disabling it for this tab")
            self.lexer = None

    def refresh(self):
        t = self.text
        if self.lexer is None or not t.winfo_ismapped():
            return
        first = int(t.index("@0,0").split(".")[0])
        last = int(t.index("@0,%d" % max(1, t.winfo_height())).split(".")[0])
        if all(n in self._done for n in range(first, last + 1)):
            return
        end_line = int(t.index("end-1c").split(".")[0])
        a = max(1, first - MARGIN)
        b = min(end_line, last + MARGIN)
        ctx = max(1, a - CONTEXT)
        chunk = t.get("%d.0" % ctx, "%d.end" % b)
        if len(chunk) > MAX_CHUNK:
            self._done.update(range(a, b + 1))
            return
        for tag in self._configured:
            t.tag_remove(tag, "%d.0" % a, "%d.end" % b)
        ranges = {}
        new_tags = False
        line, col = ctx, 0
        for ttype, value in self.lexer.get_tokens(chunk):
            if not value:
                continue
            nl = value.count("\n")
            if nl:
                eline, ecol = line + nl, len(value) - value.rfind("\n") - 1
            else:
                eline, ecol = line, col + len(value)
            if eline >= a:
                spec = self.styler.tag_for(ttype)
                if spec is not None:
                    name, opts = spec
                    if name not in self._configured:
                        t.tag_configure(name, **opts)
                        self._configured.add(name)
                        new_tags = True
                    start = "%d.%d" % (line, col) if line >= a else "%d.0" % a
                    ranges.setdefault(name, []).extend((start, "%d.%d" % (eline, ecol)))
            line, col = eline, ecol
            if line > b:
                break
        for name, idx in ranges.items():
            t.tag_add(name, *idx)
        if new_tags:
            self.on_new_tags()
        self._done.update(range(a, b + 1))
