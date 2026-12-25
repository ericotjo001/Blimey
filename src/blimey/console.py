"""Console tab of the bottom panel, and the process runner behind Ctrl+B."""
import codecs
import os
import queue
import re
import subprocess
import threading
import time
import tkinter as tk
from tkinter import ttk

from .engines import no_window
from .paths import IS_WIN

MAX_LINES = 5000
TRACE_RE = re.compile(r'File "([^"]+)", line (\d+)')


class Console:
    def __init__(self, master, app):
        self.app = app
        pal = app.palette
        self.frame = ttk.Frame(master)
        bar = ttk.Frame(self.frame)
        bar.pack(side="top", fill="x")
        self.title = ttk.Label(bar, text="Ctrl+B runs the current file", anchor="w")
        self.title.pack(side="left", fill="x", expand=True, padx=6)
        ttk.Button(bar, text="Clear", command=self.clear).pack(side="right", padx=2, pady=2)
        self.stop_btn = ttk.Button(bar, text="Stop", command=app.stop_run, state="disabled")
        self.stop_btn.pack(side="right", padx=2, pady=2)

        inp = ttk.Frame(self.frame)
        inp.pack(side="bottom", fill="x")
        ttk.Label(inp, text="stdin ›").pack(side="left", padx=(6, 4))
        self.entry = ttk.Entry(inp)
        self.entry.pack(side="left", fill="x", expand=True, padx=(0, 4), pady=2)
        self.entry.bind("<Return>", self._send)

        body = ttk.Frame(self.frame)
        body.pack(side="top", fill="both", expand=True)
        self.text = tk.Text(body, height=8, wrap="char", font=app.fonts["normal"],
                            bg=pal["bg"], fg=pal["fg"], insertbackground=pal["fg"],
                            selectbackground=pal["select"], borderwidth=0,
                            highlightthickness=0, padx=6, state="disabled")
        vsb = ttk.Scrollbar(body, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.tag_configure("err", foreground=pal["error"])
        self.text.tag_configure("info", foreground=pal["ui_dim"])
        self.text.tag_configure("stdin", foreground=pal["warning"])
        self.text.tag_configure("link", underline=True)
        self.text.tag_bind("link", "<Enter>", lambda e: self.text.configure(cursor="hand2"))
        self.text.tag_bind("link", "<Leave>", lambda e: self.text.configure(cursor=""))
        self.text.tag_bind("link", "<ButtonRelease-1>", self._open_link)
        self._links = {}

    def clear(self):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")
        self._links.clear()

    def write(self, data, tag=None):
        t = self.text
        at_end = t.yview()[1] >= 0.999
        t.configure(state="normal")
        start = t.index("end-1c")
        t.insert("end", data, (tag,) if tag else ())
        for m in TRACE_RE.finditer(data):
            a = "%s+%dc" % (start, m.start())
            b = "%s+%dc" % (start, m.end())
            name = "link%d" % len(self._links)
            self._links[name] = (m.group(1), int(m.group(2)))
            t.tag_add("link", a, b)
            t.tag_add(name, a, b)
        lines = int(t.index("end-1c").split(".")[0])
        if lines > MAX_LINES:
            t.delete("1.0", "%d.0" % (lines - MAX_LINES))
        t.configure(state="disabled")
        if at_end:
            t.see("end")

    def _open_link(self, event):
        for name in self.text.tag_names("@%d,%d" % (event.x, event.y)):
            if name in self._links:
                path, line = self._links[name]
                if os.path.isfile(path):
                    tab = self.app.open_file(path)
                    if tab is not None:
                        tab.goto(line, 0)
                return

    def _send(self, event=None):
        line = self.entry.get()
        self.entry.delete(0, "end")
        if self.app.runner.send(line):
            self.write(line + "\n", "stdin")
        else:
            self.app.set_status("Nothing is running.")

    def set_running(self, running, title=None):
        self.stop_btn.configure(state="normal" if running else "disabled")
        if title is not None:
            self.title.configure(text=title)


class Runner:
    """Runs one process at a time; output is streamed into the Console."""

    def __init__(self, app):
        self.app = app
        self.proc = None
        self.started = 0.0
        self._q = queue.Queue()
        self._poll_job = None
        self._exits = {}   # proc -> exit code (waiting for its streams to drain)
        self._eofs = {}    # proc -> number of streams that reached EOF

    @property
    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self, argv, cwd, title):
        console = self.app.console
        if self.running:
            self.stop(quiet=True)
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        console.write("\n$ %s\n  (in %s)\n" % (subprocess.list2cmdline(argv) if IS_WIN
                                                else " ".join(argv), cwd), "info")
        try:
            self.proc = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                         **no_window())
        except OSError as e:
            console.write("Could not start: %s\n" % e, "err")
            self.proc = None
            return False
        self.started = time.monotonic()
        console.set_running(True, title)
        proc, q = self.proc, self._q
        for stream, tag in ((proc.stdout, None), (proc.stderr, "err")):
            threading.Thread(target=self._reader, args=(proc, stream, tag, q), daemon=True).start()
        threading.Thread(target=self._waiter, args=(proc, q), daemon=True).start()
        if self._poll_job is None:
            self._poll_job = self.app.root.after(50, self._poll)
        return True

    @staticmethod
    def _reader(proc, stream, tag, q):
        dec = codecs.getincrementaldecoder("utf-8")(errors="replace")
        read = getattr(stream, "read1", stream.read)
        while True:
            try:
                chunk = read(4096)
            except (OSError, ValueError):
                break
            if not chunk:
                break
            q.put((proc, tag, dec.decode(chunk).replace("\r\n", "\n")))
        q.put((proc, tag, dec.decode(b"", final=True)))
        q.put((proc, "eof", None))

    @staticmethod
    def _waiter(proc, q):
        code = proc.wait()
        q.put((proc, "exit", code))

    def _poll(self):
        self._poll_job = None
        console = self.app.console
        try:
            for _ in range(500):
                proc, tag, data = self._q.get_nowait()
                if tag == "exit":
                    self._exits[proc] = data
                elif tag == "eof":
                    self._eofs[proc] = self._eofs.get(proc, 0) + 1
                elif data:
                    console.write(data, tag)
        except queue.Empty:
            pass
        for proc in list(self._exits):
            if self._eofs.get(proc, 0) >= 2:  # stdout and stderr fully drained
                code = self._exits.pop(proc)
                self._eofs.pop(proc, None)
                secs = time.monotonic() - self.started
                console.write("[Finished in %.1fs, exit code %s]\n" % (secs, code),
                              "info" if code == 0 else "err")
                if proc is self.proc:
                    self.proc = None
                    console.set_running(False)
        if self.running or not self._q.empty() or self._exits:
            self._poll_job = self.app.root.after(50, self._poll)

    def send(self, line):
        if not self.running:
            return False
        try:
            self.proc.stdin.write((line + "\n").encode("utf-8"))
            self.proc.stdin.flush()
            return True
        except (OSError, ValueError):
            return False

    def stop(self, quiet=False):
        if not self.running:
            return False
        proc = self.proc
        try:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
        except OSError:
            pass
        if not quiet:
            self.app.console.write("[Stopped]\n", "err")
        return True
