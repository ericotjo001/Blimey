"""The Ollama assistant chat, in its own window (beside the main window).

Stateful per project: the conversation, the chosen chat and the project notes
are saved under states/ollama/ (see store.py) after every turn and restored on
restart. Everything is reachable from the "Ollama" menu (menu.py)."""
import queue
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

from ..log import log
from ..paths import app_title, wm_class
from ..windows import clamp_geometry
from . import chatstyle, client, context, render, scope, store

HINT_PROJECT = ("Project folder: {folder}\n\nAsk for what you want built or changed. "
                "The assistant edits the files in this folder directly (Ollama → Undo "
                "Last AI Changes reverts a reply's edits). Creating or deleting files "
                "asks you first. Enter sends, Shift+Enter starts a new line.")
HINT_NONE = ("Start with a project: click New Project… (or Open Project…) above.\n\n"
             "The assistant then works inside that folder: it edits files directly and "
             "asks before creating or deleting any. Without a project this is a plain chat.")


class AssistantPanel:
    def __init__(self, master, app):
        self.app = app
        self.settings = store.load_settings()
        self.project = None
        self.chat = None
        self.stream = None
        self.models = []
        self.visible = False
        self.auto_steps = 0
        self.placed = False
        self.geometry = (app.session.get("assistant") or {}).get("geometry")
        pal = chatstyle.PAL
        chatstyle.apply(app.root)
        self.fonts = {"bold": tkfont.Font(app.root, weight="bold"),
                      "mono": app.fonts["normal"]}
        self.win = tk.Toplevel(app.root, class_=wm_class())
        self.win.withdraw()
        self.win.title("Ollama — " + app_title())
        self.win.configure(background=pal["win"])
        self.win.protocol("WM_DELETE_WINDOW", self.hide)
        self.win.after_idle(lambda: app.taskbar_identity(self.win))
        self.frame = ttk.Frame(self.win, style="Chat.TFrame")
        self.frame.pack(fill="both", expand=True)
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(1, weight=1)

        head = ttk.Frame(self.frame, style="Chat.TFrame")
        head.grid(row=0, column=0, sticky="ew", padx=6, pady=(6, 2))
        head.columnconfigure(1, weight=1)
        self.title = ttk.Label(head, style="Chat.TLabel", text="Ollama", font=self.fonts["bold"])
        self.title.grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Button(head, style="Chat.TButton", text="New Chat", command=self.new_chat).grid(
            row=0, column=2, sticky="e")
        ttk.Label(head, style="Chat.TLabel", text="Model:").grid(row=1, column=0, sticky="w",
                                                                 pady=(4, 0))
        self.model_var = tk.StringVar(value=self.settings.get("model", ""))
        self.model_box = ttk.Combobox(head, style="Chat.TCombobox", textvariable=self.model_var,
                                      state="readonly")
        self.model_box.grid(row=1, column=1, sticky="ew", padx=4, pady=(4, 0))
        ttk.Button(head, style="Chat.TButton", text="Refresh", command=self.refresh_models).grid(
            row=1, column=2, sticky="e", pady=(4, 0))
        self.model_box.bind("<<ComboboxSelected>>", lambda e: self.set_model(self.model_var.get()))
        prow = ttk.Frame(head, style="Chat.TFrame")
        prow.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(4, 0))
        from . import projects
        for text, func in (("New Project…", projects.new_project),
                           ("Open Project…", projects.open_project)):
            ttk.Button(prow, style="Chat.TButton", text=text,
                       command=lambda f=func: f(self)).pack(side="left", padx=(0, 4))

        body = ttk.Frame(self.frame, style="Chat.TFrame")
        body.grid(row=1, column=0, sticky="nsew", padx=6)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        self.text = tk.Text(body, wrap="word", state="disabled", bg=pal["win"], fg=pal["fg"],
                            borderwidth=0, highlightthickness=0, padx=8, pady=6, cursor="arrow",
                            selectbackground=pal["select"], inactiveselectbackground=pal["select"],
                            selectforeground=pal["fg"])
        sb = ttk.Scrollbar(body, orient="vertical", style="Chat.Vertical.TScrollbar",
                           command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        self.text.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        render.setup_tags(self.text, pal, self.fonts)
        self.text.bind("<Control-c>", lambda e: None)   # copy works on read-only text

        ctx = ttk.Frame(self.frame, style="Chat.TFrame")
        ctx.grid(row=2, column=0, sticky="ew", padx=6, pady=(4, 0))
        ttk.Label(ctx, style="Chat.TLabel", text="Context:").pack(side="left")
        self.ctx_var = tk.StringVar()
        self.ctx_box = ttk.Combobox(ctx, style="Chat.TCombobox", textvariable=self.ctx_var,
                                    state="readonly")
        self.ctx_box.pack(side="left", fill="x", expand=True, padx=(4, 0))
        self.ctx_box.bind("<<ComboboxSelected>>", lambda e: scope.chosen(self))
        chatstyle.combobox(self.ctx_box)
        chatstyle.combobox(self.model_box)

        self.input = tk.Text(self.frame, height=4, wrap="word", bg=pal["input"], fg=pal["fg"],
                             insertbackground=pal["fg"], borderwidth=1, relief="solid",
                             highlightthickness=1, highlightbackground=pal["border"],
                             highlightcolor=pal["name"], selectbackground=pal["select"],
                             padx=6, pady=4, undo=True,
                             font=app.fonts["normal"])
        self.input.grid(row=3, column=0, sticky="ew", padx=6, pady=4)
        self.input.bind("<Return>", lambda e: (self.send(), "break")[1])
        self.input.bind("<KP_Enter>", lambda e: (self.send(), "break")[1])
        self.input.bind("<Shift-Return>", lambda e: None)   # Shift+Enter: new line

        foot = ttk.Frame(self.frame, style="Chat.TFrame")
        foot.grid(row=4, column=0, sticky="ew", padx=6, pady=(0, 6))
        self.send_btn = ttk.Button(foot, style="Chat.TButton", text="Send", command=self.send)
        self.send_btn.pack(side="right")
        self.stop_btn = ttk.Button(foot, style="Chat.TButton", text="Stop", command=self.stop,
                                   state="disabled")
        self.stop_btn.pack(side="right", padx=4)
        self.status = ttk.Label(foot, style="Chat.Dim.TLabel", text="")
        self.status.pack(side="left", fill="x", expand=True)

    # ----- show / hide --------------------------------------------------------
    def _place(self):
        self.win.configure(menu=self.app.menubar)
        if self.geometry:
            self.win.geometry(clamp_geometry(self.app.root, self.geometry))
            return
        r = self.app.root
        r.update_idletasks()
        h = max(500, r.winfo_height())
        x = r.winfo_rootx() + r.winfo_width() + 8
        if x + 460 > r.winfo_screenwidth():
            x = max(0, r.winfo_screenwidth() - 470)
        self.win.geometry("460x%d+%d+%d" % (h, x, max(0, r.winfo_rooty() - 30)))

    def show(self, focus=True):
        if not self.visible:
            if not self.placed:
                self._place()
                self.placed = True
            self.win.deiconify()
            self.visible = True
            self.sync_project()
            if not self.models:
                self.refresh_models()
        if focus:
            self.win.lift()
            self.input.focus_force()

    def hide(self):
        if self.visible:
            self.geometry = self.win.geometry()
            self.win.withdraw()
            self.visible = False

    def toggle(self):
        self.hide() if self.visible else self.show()

    def state(self):
        geo = self.win.geometry() if self.visible else self.geometry
        return {"visible": self.visible, "geometry": geo}

    # ----- settings / models ---------------------------------------------------------
    def save_settings(self):
        store.save_settings(self.settings)

    def set_model(self, name):
        self.settings["model"] = name
        self.model_var.set(name)
        store.save_settings(self.settings)
        if self.chat is not None:
            self.chat["model"] = name
        self.set_status("Model: %s" % name)

    def background(self, func, done):
        """Run func() in a thread, then done(result, error) on the Tk thread."""
        client.background(self.app.root, func, done)

    def refresh_models(self, then=None):
        self.set_status("Contacting Ollama at %s …" % self.settings["url"])

        def done(models, err):
            if err:
                self.set_status(str(err), error=True)
                return
            self.models = models
            self.model_box.configure(values=models)
            hint = ""
            if models and self.settings.get("model") not in models:
                if store.DEFAULT_MODEL in models:
                    self.set_model(store.DEFAULT_MODEL)
                else:
                    self.set_model(models[0])
                    hint = " (for the default model run 'ollama pull gemma4')"
            self.set_status("%d model(s) available%s" % (len(models), hint) if models else
                            "Ollama is running but has no models. Run "
                            "'ollama pull gemma4' in a terminal.", error=not models)
            if then:
                then()
        self.background(lambda: client.list_models(self.settings["url"]), done)

    def set_status(self, text, error=False):
        self.status.configure(text=text, foreground=chatstyle.PAL["error" if error else "dim"])

    # ----- project / chats --------------------------------------------------------
    def project_folder(self):
        return self.app.sidebar.root_path

    def sync_project(self, force=False):
        folder = self.project_folder()
        if not force and self.project is not None and self.project.folder == (
                str(folder) if folder else None):
            return
        if self.stream is not None:
            self.stop()
        self.project = store.Project(folder)
        self.chat = self.project.current_chat() or self.project.new_chat(self.settings["model"])
        self.redraw()
        scope.refresh(self)

    def new_chat(self):
        self.sync_project()
        if self.stream is not None:
            self.stop()
        if self.chat is not None and not self.chat["messages"]:
            self.input.focus_set()
            return
        self.chat = self.project.new_chat(self.settings["model"])
        self.redraw()
        self.input.focus_set()

    def _set_title(self, chat_title):
        full = "%s  ·  %s" % (self.project.name, chat_title)
        self.title.configure(text=full if len(full) <= 48 else full[:47] + "…")

    def redraw(self):
        t = self.text
        t.configure(state="normal")
        t.delete("1.0", "end")
        title = (self.chat.get("title") or "New chat") if self.chat else ""
        self._set_title(title)
        if not self.chat or not self.chat["messages"]:
            hint = (HINT_PROJECT.format(folder=self.project.folder) if self.project.folder
                    else HINT_NONE)
            t.insert("end", hint + "\n", ("meta",))
        for i, m in enumerate((self.chat or {}).get("messages", [])):
            render.render_message(t, chatstyle.PAL, m, self.code_action,
                                  m.get("model", "") if m["role"] == "assistant" else "",
                                  i, self.rewind)
        t.configure(state="disabled")
        t.see("end")

    # ----- sending -------------------------------------------------------------
    def send(self, text=None):
        if self.stream is not None:
            return
        self.show()
        self.sync_project()
        typed = text if text is not None else self.input.get("1.0", "end-1c").strip()
        chat = self.chat
        retry = (not typed and chat["messages"] and chat["messages"][-1]["role"] == "user")
        if not typed and not retry:
            return
        model = self.settings.get("model")
        if not model:
            self.refresh_models(then=lambda: self.settings.get("model") and self.send(typed))
            return
        if retry:   # no answer yet (error, or paused after many steps): go on
            self.auto_steps = 0
            self._start(chat, model)
            return
        ctx_block, ctx_summary = context.editor_context(self.app, self.settings,
                                                        *scope.current(self))
        msg = context.user_message(typed, ctx_block, ctx_summary)
        if text is None:
            self.input.delete("1.0", "end")
        if not chat["messages"]:
            chat["title"] = typed.splitlines()[0][:60]
            self.text.configure(state="normal")
            self.text.delete("1.0", "end")
            self.text.configure(state="disabled")
        chat["model"] = model
        self.add_message(msg)
        self._set_title(chat["title"])
        self.auto_steps = 0
        self._start(chat, model)

    def add_message(self, msg):
        """Append a user (or tool-result) message to the chat and show it."""
        self.chat["messages"].append(msg)
        self.project.save_chat(self.chat)
        t = self.text
        t.configure(state="normal")
        render.render_message(t, chatstyle.PAL, msg, self.code_action, "",
                              len(self.chat["messages"]) - 1, self.rewind)
        t.configure(state="disabled")
        t.see("end")

    def rewind(self, index):
        from .rewind import rewind
        rewind(self, index)

    def continue_turn(self):
        """Let the model go on after its file actions (e.g. it read files)."""
        if self.stream is None and self.settings.get("model"):
            self._start(self.chat, self.settings["model"])

    def _start(self, chat, model):
        t = self.text
        t.configure(state="normal")
        t.mark_set("amsg", "end-1c")
        t.mark_gravity("amsg", "left")
        t.insert("end", "Assistant  ·  %s\n" % model, ("who_ai",))
        t.mark_set("reply", "end-1c")
        t.mark_gravity("reply", "left")
        t.configure(state="disabled")
        t.see("end")
        system = context.system_prompt(self.project, self.settings)
        msgs = context.api_messages(system, chat["messages"], int(self.settings["num_ctx"]))
        options = {"temperature": float(self.settings["temperature"]),
                   "num_ctx": int(self.settings["num_ctx"])}
        self.stream = client.ChatStream(self.settings["url"], model, msgs, options,
                                        self.settings.get("keep_alive"))
        self._reply, self._started, self._chat_id = "", time.time(), chat["id"]
        self.send_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.set_status("Thinking … (%s)%s" % (
            model, "  ·  step %d" % (self.auto_steps + 1) if self.auto_steps else ""))
        self.app.root.after(50, self._poll)

    def stop(self):
        if self.stream is not None:
            self.stream.stop()

    def _poll(self):
        s = self.stream
        if s is None:
            return
        t = self.text
        finished, grew = None, False
        try:
            while True:
                kind, data = s.events.get_nowait()
                if kind == "chunk":
                    self._reply += data
                    grew = True
                else:
                    finished = (kind, data)
                    break
        except queue.Empty:
            pass
        if grew and finished is None:   # live view: file contents only as a ticker
            t.configure(state="normal")
            t.delete("reply", "end-1c")
            for seg, tags in render.stream_view(self._reply):
                t.insert("end", seg, tags)
            t.tag_add("a_msg", "amsg", "end-1c")
            t.configure(state="disabled")
            t.see("end")
        if finished is None:
            self.app.root.after(50, self._poll)
            return
        self.stream = None
        self.send_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        kind, data = finished
        t.configure(state="normal")
        t.delete("reply", "end-1c")   # "end" would also eat the header's newline
        if kind == "error" and not self._reply:
            t.insert("end", data + "\n", ("error",))
            t.tag_add("a_msg", "amsg", "end-1c")
            render.gap(t)
            t.configure(state="disabled")
            self.set_status("Failed - your question is kept; press Send (empty box) to retry.",
                            error=True)
            return
        took = time.time() - self._started
        stats = "%.1fs" % took
        if data.get("eval_count"):
            stats += ", %d tokens" % data["eval_count"]
        if data.get("stopped") or kind == "error":
            stats += ", stopped" if data.get("stopped") else ", error: %s" % data
        render.render_body(t, chatstyle.PAL, self._reply, self.code_action)
        t.insert("end", stats + "\n", ("meta",))
        t.tag_add("a_msg", "amsg", "end-1c")
        render.gap(t)
        t.configure(state="disabled")
        t.see("end")
        if self.chat is not None and self.chat["id"] == self._chat_id and self._reply:
            self.chat["messages"].append({"role": "assistant", "content": self._reply,
                                          "model": self.chat.get("model", ""), "stats": stats})
            self.project.save_chat(self.chat)
        self.set_status("Done (%s)" % stats)
        log.info("assistant: reply %s", stats)
        if kind == "done" and not data.get("stopped") and self._reply and self.chat is not None \
                and self.chat["id"] == self._chat_id:
            from . import steps
            steps.after_reply(self, self._reply)

    # ----- code blocks → editor ---------------------------------------------------
    def code_action(self, kind, code, lang):
        from .actions import apply_code
        apply_code(self, kind, code, lang)
