"""Rewind the chat to one of your messages: everything after it is removed,
the AI file changes made after it are undone (newest first), and the message
goes back into the input box so it can be edited and sent again."""
from tkinter import messagebox

from . import agent


def later_batches(project, chat_id, index):
    return [b for b in project.data.get("changes") or []
            if b.get("chat") == chat_id and isinstance(b.get("msg"), int) and b["msg"] > index]


def rewind(panel, index):
    if panel.stream is not None:
        panel.set_status("Stop the assistant first, then rewind.", error=True)
        return
    chat, project = panel.chat, panel.project
    msgs = chat["messages"]
    if not 0 <= index < len(msgs):
        return
    batches = later_batches(project, chat["id"], index)
    files = []
    for b in batches:
        for it in b["items"]:
            line = "%s %s" % (it["op"], it["path"])
            if line not in files:
                files.append(line)
    text = ("Rewind the chat to this message?\n\n%d message(s) from here on are removed and "
            "your message goes back into the input box." % (len(msgs) - index))
    if files:
        text += "\n\nThese AI file changes made after it are undone:\n" + "\n".join(
            "  " + f for f in files[:15]) + ("\n  …" if len(files) > 15 else "")
    if not messagebox.askyesno("Rewind", text, parent=panel.win):
        return
    errors = []
    for b in reversed(batches):   # newest first
        errors += agent.undo_batch(panel.app, project, b)
    if batches:
        panel.app.sidebar.refresh()
    typed = msgs[index].get("display", msgs[index].get("content", ""))
    chat["messages"] = msgs[:index]
    if not chat["messages"]:
        chat["title"] = ""
    project.save_chat(chat)
    panel.redraw()
    panel.input.delete("1.0", "end")
    panel.input.insert("1.0", typed)
    panel.input.focus_set()
    if errors:
        messagebox.showerror("Rewind", "Some changes could not be undone:\n" + "\n".join(errors),
                             parent=panel.win)
    panel.set_status("Rewound: %d message(s) removed, %d change set(s) undone." % (
        len(msgs) - index, len(batches)))
