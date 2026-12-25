"""Minimal Ollama HTTP client (standard library only).

Talks to a local Ollama server (default http://localhost:11434):
  GET  /api/tags  -> installed models
  POST /api/chat  -> streamed reply, one JSON object per line
Network work happens in a worker thread; results are handed to the UI
through a queue that the panel polls (Tk is not thread-safe)."""
import json
import queue
import threading
import urllib.error
import urllib.request

DEFAULT_URL = "http://localhost:11434"
# Never route localhost through a corporate HTTP proxy from the environment.
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class OllamaError(Exception):
    pass


def _url(base, path):
    return (base or DEFAULT_URL).rstrip("/") + path


def _explain(e, base):
    if isinstance(e, urllib.error.HTTPError):
        try:
            detail = json.loads(e.read().decode("utf-8", "replace")).get("error", "")
        except Exception:
            detail = ""
        return "Ollama returned HTTP %s%s" % (e.code, (": " + detail) if detail else "")
    if isinstance(e, urllib.error.URLError):
        return ("Cannot reach Ollama at %s (%s). Is it running? Start it with "
                "'ollama serve' or the Ollama app." % (base or DEFAULT_URL, e.reason))
    return "%s: %s" % (type(e).__name__, e)


def list_models(base, timeout=4):
    """Names of the installed models, sorted. Raises OllamaError."""
    try:
        with _opener.open(_url(base, "/api/tags"), timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        raise OllamaError(_explain(e, base))
    return sorted(m.get("name", "") for m in data.get("models", []) if m.get("name"))


def version(base, timeout=4):
    try:
        with _opener.open(_url(base, "/api/version"), timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8")).get("version", "?")
    except Exception as e:
        raise OllamaError(_explain(e, base))


class ChatStream:
    """One streamed /api/chat request running in a thread.

    Events put on `self.events`: ("chunk", text), ("done", stats_dict),
    ("error", message). Call stop() to cancel."""

    def __init__(self, base, model, messages, options=None, keep_alive=None, timeout=600):
        self.events = queue.Queue()
        self._stop = threading.Event()
        self._resp = None
        body = {"model": model, "messages": messages, "stream": True}
        if options:
            body["options"] = options
        if keep_alive:
            body["keep_alive"] = keep_alive
        self._req = urllib.request.Request(
            _url(base, "/api/chat"), data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
        self._base, self._timeout = base, timeout
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def stop(self):
        self._stop.set()
        try:
            if self._resp is not None:
                self._resp.close()
        except Exception:
            pass

    @property
    def stopped(self):
        return self._stop.is_set()

    def _run(self):
        try:
            self._resp = _opener.open(self._req, timeout=self._timeout)
            with self._resp:
                for raw in self._resp:
                    if self._stop.is_set():
                        break
                    line = raw.strip()
                    if not line:
                        continue
                    msg = json.loads(line.decode("utf-8"))
                    if msg.get("error"):
                        raise OllamaError(msg["error"])
                    text = (msg.get("message") or {}).get("content", "")
                    if text:
                        self.events.put(("chunk", text))
                    if msg.get("done"):
                        self.events.put(("done", {k: msg.get(k) for k in (
                            "eval_count", "prompt_eval_count", "total_duration")}))
                        return
            self.events.put(("done", {"stopped": True}))
        except Exception as e:
            if self._stop.is_set():
                self.events.put(("done", {"stopped": True}))
            elif isinstance(e, OllamaError):
                self.events.put(("error", str(e)))
            else:
                self.events.put(("error", _explain(e, self._base)))


def background(root, func, done):
    """Run func() in a thread, then done(result, error) on the Tk thread."""
    import queue
    import threading
    q = queue.Queue()

    def work():
        try:
            q.put((func(), None))
        except Exception as e:
            q.put((None, e))
    threading.Thread(target=work, daemon=True).start()

    def poll():
        try:
            res, err = q.get_nowait()
        except queue.Empty:
            root.after(80, poll)
            return
        done(res, err)
    root.after(80, poll)
