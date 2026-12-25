"""After each reply in a project: carry out the model's file blocks (agent.py),
ask the user to approve creating/deleting files, report the results back into
the chat and, when the model asked to read files (or an edit failed), let it
continue automatically."""
import os
import subprocess
import tkinter as tk
from tkinter import ttk

from ..log import log
from . import agent


def after_reply(panel, reply):
    """Returns True if another model turn was started."""
    folder = panel.project.folder if panel.project else None
    ops = agent.parse_ops(reply, folder)
    if not ops or not folder:
        return False
    app = panel.app
    cap = int(panel.settings.get("max_file_chars") or 24000)
    batch = agent.Batch(panel.project, panel.chat["id"], len(panel.chat["messages"]) - 1)
    lines, reads, shown = [], [], []
    pending = {}   # rel -> [kind, rel, path, content]: needs approval
    again = False
    for op, rel, body, explicit in ops:
        path = None
        try:
            rel = agent.fix_rel(folder, rel)
            path = agent.safe_path(folder, rel)
            exists = os.path.isfile(path)
            new_text = body.rstrip("\n") + "\n"
            if op == "read":
                if not os.path.exists(path):
                    raise ValueError("no such file")
                reads.append((rel, path))   # read after the edits are applied
                lines.append("read %s" % rel)
                again = True
            elif op == "delete":
                if not exists:
                    raise ValueError("no such file")
                pending[rel] = ["delete", rel, path, ""]
            elif rel in pending and pending[rel][0] == "create":   # created in this reply
                p = pending[rel]
                p[3] = agent.apply_pairs(p[3], body) if agent.PAIR.search(body) else new_text
            elif not exists:
                if os.path.isdir(path):
                    raise ValueError("a folder with that name exists")
                if op == "edit" and agent.PAIR.search(body):
                    raise ValueError("file does not exist - use a file: block to create it")
                pending[rel] = ["create", rel, path, new_text]
            else:   # change an existing file: applied right away
                old = agent.current_text(app, path)
                if op == "edit" and agent.PAIR.search(body):
                    new = agent.apply_pairs(old, body)
                elif agent.looks_partial(new_text, old):
                    raise ValueError("this looks like an excerpt (\"...\"), not the whole file; "
                                     "give the complete file or use an edit: block")
                elif not explicit and len(new_text) < 0.5 * len(old) and old.count("\n") > 10:
                    lines.append("code block for %s not applied (looks like a snippet; use "
                                 "file: or edit:)" % rel)
                    continue
                else:
                    new = new_text
                if new == old:
                    lines.append("%s: no change" % rel)
                    continue
                item = {"op": "edit", "path": rel, "backup": batch.backup(path, rel)}
                agent.write_existing(app, path, new)
                batch.items.append(item)
                shown.append(path)
                lines.append("edited %s" % rel)
        except (OSError, ValueError, UnicodeError) as e:
            lines.append("%s %s FAILED: %s" % (op, rel, e))
            again = True
            if op == "edit" and path and os.path.isfile(path) and (rel, path) not in reads:
                reads.append((rel, path))   # let the model see the file as it really is
    pending = list(pending.values())
    if pending:
        approved = ask_approval(app, pending)
        for kind, rel, path, content in pending:
            if (kind, rel) not in approved:
                lines.append("%s %s: REJECTED by the user" % (kind, rel))
                continue
            try:
                if kind == "create":
                    agent.create_file(app, path, content)
                    batch.items.append({"op": "create", "path": rel, "backup": None})
                    shown.append(path)
                else:
                    backup = batch.backup(path, rel)
                    agent.delete_file(app, path)
                    batch.items.append({"op": "delete", "path": rel, "backup": backup})
                lines.append("%sd %s (approved)" % (kind, rel))
            except (OSError, ValueError, subprocess.SubprocessError) as e:
                lines.append("%s %s FAILED: %s" % (kind, rel, e))
    batch.save()
    reads = ["Content of %s (now):\n```\n%s\n```" % (rel, agent.read_for_model(path, cap))
             for rel, path in reads if os.path.exists(path)]
    if batch.items:
        app.sidebar.refresh()
    for i, path in enumerate(shown):
        if os.path.isfile(path):
            app.open_file(path, focus=(i == len(shown) - 1))
    if shown and panel.visible:
        panel.input.focus_set()   # keep typing in the chat window
    report(panel, lines, reads)
    # chain: whenever something happened, the model gets the results and goes on;
    # it ends its turn by replying without action blocks
    acted = again or bool(batch.items) or any(
        s.endswith("REJECTED by the user") for s in lines)
    if not acted:
        return False
    limit = int(panel.settings.get("max_steps") or agent.MAX_AUTO_STEPS)
    if panel.auto_steps >= limit:
        panel.set_status("Paused after %d steps - press Send (empty box) to let it go on."
                         % limit)
        return False
    panel.auto_steps += 1
    panel.set_status("Step %d - continuing …" % (panel.auto_steps + 1))
    panel.continue_turn()
    return True


def report(panel, lines, reads):
    content = "Results of your file actions:\n" + "\n".join("- " + s for s in lines)
    if reads:
        content += "\n\n" + "\n\n".join(reads)
    content += ("\n\nContinue with the next step of the task. When everything is done, "
                "reply with a short summary and no action blocks.")
    msg = {"role": "user", "tool": True, "content": content,
           "display": " · ".join(lines) or "nothing done"}
    log.info("assistant actions: %s", msg["display"])
    panel.add_message(msg)
    if any("FAILED" in s for s in lines):
        panel.set_status("Some file actions failed (see the chat).", error=True)


def ask_approval(app, pending):
    """Dialog: tick which creates/deletes to allow. Accept / Reject are always
    visible at the bottom; the list scrolls when it is long. Returns {(kind, rel)}."""
    from .chatstyle import PAL
    top = tk.Toplevel(app.root)
    top.title("Approve file changes")
    top.transient(app.assistant.win)
    top.configure(background=PAL["win"])
    top.geometry("680x500")
    top.minsize(420, 320)
    w = ttk.Frame(top, style="Chat.TFrame", padding=10)
    w.pack(fill="both", expand=True)
    result = set()
    vars_ = []

    def done(ok):
        if ok:
            result.update((p[0], p[1]) for p, v in zip(pending, vars_) if v.get())
        top.destroy()
    # buttons first, packed at the bottom: they never scroll away
    row = ttk.Frame(w, style="Chat.TFrame")
    row.pack(side="bottom", fill="x", pady=(8, 0))
    ttk.Button(row, text="Reject", style="Chat.TButton", command=lambda: done(False)).pack(
        side="right")
    accept = ttk.Button(row, text="Accept", style="Chat.TButton", command=lambda: done(True))
    accept.pack(side="right", padx=6)
    count = ttk.Label(row, style="Chat.Dim.TLabel")
    count.pack(side="left")

    ttk.Label(w, style="Chat.TLabel", justify="left", text=(
        "The assistant wants to create or delete these files. Untick any you don't "
        "want,\nthen Accept. Accepted ones are carried out with Python.")).pack(
        side="top", fill="x")
    # scrollable list of items
    box = ttk.Frame(w, style="Chat.TFrame")
    box.pack(side="top", fill="x", pady=(8, 6))
    canvas = tk.Canvas(box, height=min(200, 30 * len(pending) + 4), background=PAL["win"],
                       highlightthickness=1, highlightbackground=PAL["border"])
    sb = ttk.Scrollbar(box, orient="vertical", command=canvas.yview,
                       style="Chat.Vertical.TScrollbar")
    canvas.configure(yscrollcommand=sb.set)
    canvas.pack(side="left", fill="x", expand=True)
    if len(pending) > 6:
        sb.pack(side="right", fill="y")
    lst = ttk.Frame(canvas, style="Chat.TFrame")
    win_id = canvas.create_window(0, 0, window=lst, anchor="nw")
    lst.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win_id, width=e.width))

    def wheel(e):
        canvas.yview_scroll(-1 if (e.num == 4 or e.delta > 0) else 1, "units")
    for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        canvas.bind_all(seq, wheel)
    top.bind("<Destroy>", lambda e: [canvas.unbind_all(q) for q in
                                     ("<MouseWheel>", "<Button-4>", "<Button-5>")]
             if e.widget is top else None)

    preview = tk.Text(w, height=10, wrap="none", font=app.fonts["normal"], bg=PAL["input"],
                      fg=PAL["fg"], borderwidth=0, highlightthickness=1,
                      highlightbackground=PAL["border"])

    def update_count(*_a):
        n = sum(v.get() for v in vars_)
        count.configure(text="%d of %d ticked" % (n, len(pending)))
    for kind, rel, _path, content in pending:
        v = tk.BooleanVar(value=True)
        v.trace_add("write", update_count)
        vars_.append(v)
        r = ttk.Frame(lst, style="Chat.TFrame")
        r.pack(fill="x", padx=4, pady=1)
        ttk.Checkbutton(r, variable=v, style="Chat.TCheckbutton", text="%s  %s" % (
            "CREATE" if kind == "create" else "DELETE", rel)).pack(side="left")
        ttk.Button(r, text="Preview", style="Chat.TButton", command=lambda c=content, k=kind,
                   p=rel: _show(preview, c if k == "create" else "(%s will be deleted)" % p)
                   ).pack(side="right")
    update_count()
    preview.pack(side="top", fill="both", expand=True)
    _show(preview, pending[0][3] if pending[0][0] == "create" else
          "(%s will be deleted)" % pending[0][1])
    top.protocol("WM_DELETE_WINDOW", lambda: done(False))
    top.bind("<Escape>", lambda e: done(False))
    accept.focus_set()
    top.grab_set()
    top.wait_window()
    return result


def _show(t, text):
    t.configure(state="normal")
    t.delete("1.0", "end")
    t.insert("1.0", text)
    t.configure(state="disabled")
