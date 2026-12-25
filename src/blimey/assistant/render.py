"""Render chat messages into a read-only Text widget: light markdown (headings,
**bold**, `inline code`, fenced code blocks) and an action bar under every
code block (Copy / Insert at Cursor / Replace Selection / Replace File / New Tab)."""
import re
import tkinter as tk

FENCE = re.compile(r"^```[ \t]*([^\n`]*?)[ \t]*\n(.*?)(?:^```[ \t]*$|\Z)", re.M | re.S)
FENCE_LINE = re.compile(r"^```[ \t]*([^`\n]*?)[ \t]*$")
PREVIEW_LINES, LONG_CODE = 10, 25


def op_summary(op, path, body):
    """One line instead of a file's content, e.g. '✎ write main.py (42 lines)'."""
    n = body.count("\n") + (1 if body and not body.endswith("\n") else 0)
    if op == "file":
        return "✎ write %s (%d lines)" % (path, n)
    if op == "edit":
        from .agent import PAIR
        k = len(PAIR.findall(body))
        return "✎ edit %s (%d change%s)" % (path, k, "" if k == 1 else "s") if k else \
            "✎ edit %s (%d lines)" % (path, n)
    return ("🗑 delete %s" if op == "delete" else "👁 read %s") % path


def stream_view(text):
    """[(text, tags)] for a reply that is still streaming: prose as it comes,
    finished code blocks as one summary line, the block being written as a
    single ticker line (current line number + that line) - never the whole file."""
    from .agent import op_label
    segs, info, buf = [], None, []
    lines = text.split("\n")
    for i, line in enumerate(lines):
        complete = i < len(lines) - 1
        fence = FENCE_LINE.match(line)
        if info is None:
            if fence and complete:
                info, buf = fence.group(1), []
            else:
                segs.append((line + ("\n" if complete else ""), ("stream",)))
            continue
        if fence and not fence.group(1) and complete:
            lab = op_label(info)
            body = "\n".join(buf)
            segs.append(((op_summary(lab[0], lab[1], body + "\n") if lab else
                          "▸ %s code (%d lines)" % (info.split()[0] if info else "", len(buf)))
                         + "\n", ("b",)))
            info = None
            continue
        buf.append(line)
    if info is not None:
        lab = op_label(info)
        what = "writing " + lab[1] if lab else "writing %s code" % (info.split()[0] if info else "")
        last = next((b.strip() for b in reversed(buf) if b.strip()), "")
        segs.append(("✎ %s … line %d  │  %s\n" % (what, len(buf), last[:60]),
                     ("meta", "ticker")))
    return segs
INLINE = re.compile(r"(`[^`\n]+`|\*\*[^*\n]+\*\*)")
ACTIONS = (("Copy", "copy"), ("Insert", "insert"), ("Replace Sel.", "replace_sel"),
           ("Replace File", "replace_file"), ("New Tab", "new_tab"))


def split_blocks(text):
    """[("text", s) | ("code", lang, s), ...]"""
    out, pos = [], 0
    for m in FENCE.finditer(text):
        if m.start() > pos:
            chunk = text[pos:m.start()]
            if out and out[-1][0] == "code":
                chunk = chunk.lstrip("\n")
            if chunk.strip():
                out.append(("text", chunk))
        out.append(("code", m.group(1), m.group(2).rstrip("\n")))
        pos = m.end()
    if pos < len(text):
        chunk = text[pos:].lstrip("\n") if out and out[-1][0] == "code" else text[pos:]
        if chunk.strip():
            out.append(("text", chunk))
    return out


def code_blocks(text):
    return [(b[1], b[2]) for b in split_blocks(text) if b[0] == "code"]


def setup_tags(t, pal, fonts):
    """`pal` = chatstyle.PAL. Message-block tags are created first so that
    code / meta / inline tags (created later) win over their background."""
    for tag, bg in (("u_msg", pal["user_bg"]), ("a_msg", pal["ai_bg"])):
        t.tag_configure(tag, background=bg, lmargin1=10, lmargin2=10, rmargin=10)
        try:
            t.tag_configure(tag, lmargincolor=bg, rmargincolor=bg)
        except Exception:   # Tk < 8.6.6
            pass
    t.tag_configure("gap", font=("TkDefaultFont", 4))
    t.tag_configure("who_user", foreground=pal["name"], font=fonts["bold"], spacing1=6)
    t.tag_configure("who_ai", foreground=pal["name"], font=fonts["bold"], spacing1=6)
    t.tag_configure("meta", foreground=pal["dim"])
    t.tag_configure("user")
    t.tag_configure("h", font=fonts["bold"], spacing1=4)
    t.tag_configure("b", font=fonts["bold"])
    t.tag_configure("ic", font=fonts["mono"], background=pal["ic_bg"])
    t.tag_configure("code", font=fonts["mono"], background=pal["code_bg"],
                    lmargin1=18, lmargin2=18, spacing1=1, spacing3=1)
    t.tag_configure("error", foreground=pal["error"])
    t.tag_configure("stream", foreground=pal["fg"])
    # the live "writing file" line never wraps, so its height never changes
    t.tag_configure("ticker", foreground=pal["dim"], wrap="none")
    t.tag_configure("rw", foreground=pal["name"], underline=True)
    t.tag_bind("rw", "<Enter>", lambda e: t.configure(cursor="hand2"))
    t.tag_bind("rw", "<Leave>", lambda e: t.configure(cursor="arrow"))


def _inline(t, text, base_tags):
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("`") and part.endswith("`") and len(part) > 1:
            t.insert("end", part[1:-1], base_tags + ("ic",))
        elif part.startswith("**") and part.endswith("**") and len(part) > 4:
            t.insert("end", part[2:-2], base_tags + ("b",))
        else:
            t.insert("end", part, base_tags)


def _text(t, s):
    for line in s.splitlines(True):
        m = re.match(r"^(#{1,6})\s+(.*)", line)
        if m:
            t.insert("end", m.group(2).rstrip("\n") + "\n", ("h",))
        else:
            _inline(t, line, ())


def _action_bar(t, pal, lang, code, on_action):
    bar = tk.Frame(t, bg=pal["ai_bg"])
    for label, key in ACTIONS:
        b = tk.Label(bar, text=label, bg=pal["btn"], fg=pal["fg"], padx=6, pady=1,
                     cursor="hand2", font=("TkDefaultFont", 8))
        b.pack(side="left", padx=(0, 4))
        b.bind("<Button-1>", lambda e, k=key: on_action(k, code, lang))
    t.window_create("end", window=bar, padx=8, pady=2)
    t.insert("end", "\n")


def gap(t):
    t.insert("end", "\n", ("gap",))


def render_message(t, pal, msg, on_action, model="", index=None, on_rewind=None):
    """Append one finished message (user or assistant) to the Text `t`: a user
    block (with a "rewind to here" link) or an assistant block."""
    if msg.get("tool"):
        t.insert("end", "⚙ %s\n" % msg.get("display", ""), ("meta",))
        return
    t.mark_set("msgstart", "end-1c")
    t.mark_gravity("msgstart", "left")
    if msg["role"] == "user":
        t.insert("end", "You", ("who_user",))
        if on_rewind is not None and index is not None:
            tag = "rw%d" % index
            t.insert("end", "      ")
            t.insert("end", "↶ rewind to here", ("meta", "rw", tag))
            t.tag_bind(tag, "<Button-1>", lambda e, i=index: on_rewind(i))
        t.insert("end", "\n")
        _inline(t, msg.get("display", msg.get("content", "")).rstrip() + "\n", ("user",))
        if msg.get("ctx"):
            t.insert("end", "context: %s\n" % msg["ctx"], ("meta",))
        t.tag_add("u_msg", "msgstart", "end-1c")
        gap(t)
        return
    t.insert("end", "Assistant%s\n" % ("  ·  " + model if model else ""), ("who_ai",))
    render_body(t, pal, msg.get("content", ""), on_action)
    if msg.get("stats"):
        t.insert("end", msg["stats"] + "\n", ("meta",))
    t.tag_add("a_msg", "msgstart", "end-1c")
    gap(t)


def render_body(t, pal, text, on_action):
    for block in split_blocks(text):
        if block[0] == "text":
            _text(t, block[1])
        else:
            if t.get("end-2c") != "\n":
                t.insert("end", "\n")
            from .agent import op_label
            op = op_label(block[1])
            if op:   # file actions: one line, never the file's content
                t.insert("end", op_summary(op[0], op[1], block[2] + "\n") + "\n", ("b",))
                continue
            code_lines = block[2].split("\n")
            if len(code_lines) > LONG_CODE:
                t.insert("end", "\n".join(code_lines[:PREVIEW_LINES]) + "\n", ("code",))
                t.insert("end", "… %d more lines (Copy / New Tab take all)\n" % (
                    len(code_lines) - PREVIEW_LINES), ("meta",))
            else:
                t.insert("end", block[2] + "\n", ("code",))
            _action_bar(t, pal, block[1].split()[0] if block[1] else "", block[2], on_action)
    if t.get("end-2c") != "\n":
        t.insert("end", "\n")
