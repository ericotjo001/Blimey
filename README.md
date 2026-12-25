<p align="center">
  <img src="src/assets/icon-128.png" width="96" alt="Blimey icon">
</p>

<h1 align="center">Blimey <sub>v-3-3</sub></h1>

<p align="center">
  A small, Sublime-style text editor written in plain Python + Tkinter.<br>
  <b>No system install.</b> It lives in a folder you choose and stays there.
</p>

<p align="center">
  <img alt="status" src="https://img.shields.io/badge/status-work%20in%20progress-orange">
  <img alt="python" src="https://img.shields.io/badge/python-3.9%2B-blue">
  <img alt="gui" src="https://img.shields.io/badge/GUI-Tkinter-informational">
  <img alt="platforms" src="https://img.shields.io/badge/platforms-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey">
</p>

---

## Quick overview

Blimey is for you if you:

- **Want to avoid installing into the system.** Many installers need admin rights and spread
  files across the system. Blimey is one folder you put wherever you like.
- **Have no admin access but still need an editor**, e.g. on a work laptop or a locked-down
  server. Setup needs no admin rights and can even download its own portable Python.
- **Want several Sublime-like editors side by side**, for whatever reason (work vs. personal,
  one per project, different Python engines). Each labelled copy (`Blimey-00`, `Blimey-work`, …)
  is fully independent.
- **Want a local AI code assistant.** The built-in Ollama assistant chats about your project and
  can edit its files, all running on your own machine.

> [!WARNING]
> **Blimey is a work in progress.** It is a personal project, not a finished product.
> It is usable day to day on Windows, but macOS and Linux have had much less real-world
> testing, there are rough edges, and things may change between versions.
> Keep backups of anything important and please report problems.

## Why Blimey?

Most editors install themselves into the system: Program Files, `/Applications`,
package managers, registry entries, background updaters. Blimey does the opposite.

- **It's just a folder.** Everything (the program, its settings, your session) sits in
  one directory such as `Desktop/Blimey-00`. Copy it, move it, put it on a USB stick,
  or delete it. Nothing is left behind elsewhere.
- **Nothing is installed system-wide.** No admin rights, no registry, no services.
  Setup only writes outside that folder if you tick a box for optional shortcuts
  (Start menu / Desktop / Linux app menu).
- **Run several independent copies.** Each copy has a *label* (`00`, `01`, `work`, …)
  with its own session, settings, Python engine and icon.
- **Pure Python.** Standard library + Tkinter, plus two vendored helpers (Pygments for
  highlighting, tkdnd for drag and drop). Easy to read and hack on.
- **Bring your own Python, or carry one along.** Use the Python already on the machine,
  or let setup download a portable Python with Tkinter into `pyembx/` for a fully
  self-contained copy (handy on locked-down PCs).

## Features

- **Panes and tabs.** Any rows × columns layout. Every pane has its own tabs. Drag tabs
  between panes, or out of the window to detach them. *View → Split View* opens a second
  view of the same file next to it; edits show in both at once.
- **Picks up where you left off.** Layout, pane sizes, every tab's cursor, scroll,
  selection and *unsaved* edits, and detached windows all come back on restart.
- **Run Python code** with <kbd>Ctrl</kbd>+<kbd>B</kbd>. Output goes to a built-in console
  that accepts input, and you can click traceback lines to jump to them. Pick the
  interpreter (*Tools → Engine*) and the working directory (*Tools → Directory*; by default
  the file's own folder).
- **Syntax highlighting** for many languages (Pygments). **Live syntax checking** for
  Python and JSON, with gutter markers and a Problems panel. Checkers are plug-ins:
  drop a file into `src/checkers/` to add one.
- Find / replace (regex), go to line, indent / unindent, and a right-click menu in the text.
- Drop files from your file manager onto a pane. Right-click a tab for *Open in Folder*,
  *Open in Browser* and *Copy Path*.
- Files changed by other programs reload when you come back to the window.
- **Local AI project agent (Ollama)**: the **Ollama** menu starts a project
  folder and a chat window that talks to a local [Ollama](https://ollama.com) server: no
  cloud, your code stays on your machine. The assistant edits the project's files
  directly, asks before creating or deleting any, and every reply's changes can be
  undone. It remembers each project's conversations and *project notes* across restarts.
  Quick actions: explain, fix problems, review, write tests, add docstrings.
- Ctrl + mouse wheel zoom, dark theme, labelled icon that also works with Windows
  taskbar pinning.

## Getting started

### 1. Get the installer folder
Download `Blimey-v-3-3.zip` from the releases page and unzip it. You get a
`Blimey-v-3-3/` folder. (Or clone this repository; the repo *is* that folder.)

### 2. Run setup
Open the installer folder for your system and run setup:

| OS | Run |
|---|---|
| Windows | `installer-windows` → double-click `setup.bat` |
| macOS | `installer-macos` → right-click `setup.command` → **Open** (the first time) |
| Linux | `installer-linux/setup.sh` |

Setup asks four things:

1. **Which Python runs Blimey.** *System Python* (the default), *Portable Python with
   Tkinter* from `pyembx/` (setup can download it for you), or *Embedded Python* from
   `pythonemb/`.
2. **A label** for this copy (default `00`).
3. **Where to put it** (default: your Desktop). Setup creates `Blimey-<label>` there.
   *Keep Here* uses the installer folder itself.
4. Optional OS shortcuts (Start menu / Desktop / app menu).

When it's done, setup's window closes by itself and a short message offers to
**open the installed folder**. The installed copy has no setup files; the downloaded
installer folder can be deleted.

### 3. Start it
Use the launcher setup made inside the new folder:
`Blimey-00.lnk` (Windows), `Blimey-00.app` (macOS), or `Blimey-00.desktop` / `.sh` (Linux).

No setup at all? `python3 src/main.py [files or folders]` works too.

### Updating
Run the **new** installer's setup with the **same label and location**. The program
files are replaced, while your session, settings and chosen Python are kept. Close
Blimey first.

### Removing
Delete the `Blimey-<label>` folder (and any shortcuts you asked setup to create).
That's all.

## Python requirements

Blimey needs **Python 3.9+ with Tkinter**.

- **Windows / macOS:** the python.org installers include Tkinter.
- **Linux:** you may need your distribution's Tk package, e.g. `sudo apt install python3-tk`.
- **No Python on the machine, or no admin rights?** Use a portable Python:
  - **Recommended, any OS: `pyembx/`.** Choose *Portable Python with Tkinter* in setup and
    click *Download it* (console setup: answer Y). Setup fetches the
    [python-build-standalone](https://github.com/astral-sh/python-build-standalone)
    build for your OS and CPU (Python 3.12, Tkinter included, about 30–60 MB, once),
    checks its SHA-256 checksum and unpacks it into `pyembx/python/`. Nothing is installed
    and no admin rights are needed. On Windows with no Python at all, `setup.bat` offers
    the same download itself. See [`pyembx/README.txt`](pyembx/README.txt).
  - **Windows alternative: `pythonemb/`.** Unzip the python.org *Windows embeddable
    package* there. It has no Tkinter, so setup offers to download the matching piece
    from python.org and add it. See [`pythonemb/README.txt`](pythonemb/README.txt).

## Using the Ollama assistant

1. Install [Ollama](https://ollama.com) and pull a model: `ollama pull gemma4` (the
   default; any other model works too, e.g. `qwen2.5-coder:7b`).
2. In Blimey: **Ollama → New Project…** (name + location) or **Open Project…**. The
   chat opens in its own window next to the editor (Ctrl+L shows/hides it).
   **Enter** sends, Shift+Enter adds a line.
3. Pick what the assistant sees with **Context** under the chat: the current file, the
   selection, the whole project, or one folder (also: right-click a folder in the
   sidebar → *Use as Ollama Context*).
4. Ask for what you want built or changed. The assistant works inside the project folder:
   - **edits** existing files directly (open files update in the editor; Ctrl+Z works),
   - **asks you first** before it **creates** or **deletes** a file; approved ones are
     done by running Python, shown in the Console,
   - can **read** files it needs and then carries on by itself.

   It works in **several steps on its own** (e.g. create a file, read another, edit it)
   until the task is done, then ends with a short summary. The chat stays short: a file
   being written shows as one moving progress line, then a summary like
   `✎ write main.py (42 lines)`, never the whole file.
5. **↶ rewind to here** (on each of your messages) takes the chat back to that point and
   undoes every AI file change made after it; your message returns to the input box.
   **Ollama → Undo Last AI Changes** reverts just the most recent step.
   **Reset Project AI…** forgets the project's chats and history (your files stay).

Server URL, temperature and context size are under *Ollama → Settings*. Everything is
stored in `states/ollama/` inside the Blimey folder.

## Folder layout

```
Blimey-00/
├── Blimey-00.lnk / .app / .desktop   launchers made by setup
├── src/        all program code (never written at runtime)
│   ├── blimey/   the editor package
│   ├── checkers/   syntax-checker plug-ins
│   └── vendor/     Pygments, tkinterdnd2
├── states/     everything Blimey writes: config, session, settings, log, icons
├── pyembx/     optional portable Python with Tkinter (python-build-standalone)
└── pythonemb/  optional embedded Python (python.org embeddable package)
```

Want a fresh start? Close Blimey and empty `states/` (keep `README.txt`).

## Keyboard shortcuts
On macOS use <kbd>Cmd</kbd> instead of <kbd>Ctrl</kbd>.

| Keys | Action | Keys | Action |
|---|---|---|---|
| Ctrl+N / O / S / W | new / open / save / close tab | Ctrl+Shift+O | open folder |
| Ctrl+F | find & replace | Ctrl+G | go to line |
| Ctrl+H | toggle sidebar | Ctrl+J | toggle Problems / Console panel |
| Ctrl+B | run current file | Ctrl+Shift+B | stop |
| Ctrl+Tab | next tab | F6 | next pane |
| Ctrl+Shift+N | detach tab to a window | Ctrl + wheel, Ctrl +/−/0 | zoom |
| Ctrl+Shift+↑ / ↓ | move line(s) up / down (macOS: Cmd+Ctrl+↑ / ↓) | | |
| Ctrl+L | Ollama chat window | | |

On macOS, Cmd+H is reserved by the system (Hide). Use *View → Toggle Sidebar* there.

## Known limitations

- **Not feature-complete.** There is no plugin system beyond syntax checkers, no LSP or
  autocomplete (the Ollama assistant is chat-based, not inline completion), no multi-cursor editing, no settings UI (settings live in
  `states/settings.json`), and only a basic theme.
- **Tested mostly on Windows.** See [Testing status](#testing-status).
- **Tkinter limits.** Very large files and very long lines are slower than in native
  editors. Font rendering and some symbols depend on your Tk version.
- **Desktop only.** Python/Tkinter desktop apps don't run on iOS or Android.

## Testing status

> [!NOTE]
> Blimey has mostly been tested **by a human on Windows**. Everything else below is
> automated testing, which is narrower than real use.

| Platform | Human testing | Automated testing |
|---|---|---|
| **Windows** | Daily use, including setup on a locked-down server without admin rights (portable Python download via `getpython.bat`) | — |
| **Linux** | Little | Yes, see below |
| **macOS** | None yet | None (the `.app` launcher and `setup.command` are untested) |

Automated tests were run by Claude Code (an AI coding agent) for recent versions, in a headless
Linux container (Python 3.12, Tk under Xvfb):
- `py_compile` over every file.
- Scripted GUI checks: Move Line Up/Down (incl. multi-line selections, one undo step),
  Split View (edits sync between views, dirty markers, problems, saving, closing one view,
  session restore of both views).
- The Ollama project agent against a **fake** Ollama server (real models only by hand).
- Setup: console and GUI flows, downloading the portable Python into `pyembx/`
  (SHA-256 verified), installing from the release zip, updating a copy while keeping
  `states/`, and starting Blimey with the Linux launcher.

Please report problems, especially on macOS and Linux.

## Contributing

Issues and pull requests are welcome. Ground rules are in [`CLAUDE.md`](CLAUDE.md):
standard library + Tkinter only (third-party code vendored into `src/vendor/`), paths
relative to the main folder, Python 3.9-compatible syntax, and small modules.

## License

MIT, see [LICENSE](LICENSE). Vendored libraries keep their own licenses (`src/vendor/*-LICENSE.txt`).

## Credits

- [Pygments](https://pygments.org/) for syntax highlighting (BSD-2-Clause).
- [tkinterdnd2](https://github.com/Eliav2/tkinterdnd2) / [tkdnd](https://github.com/petasis/tkdnd)
  for drag and drop (MIT / BSD).
- The icon lettering is rendered from [Inter](https://rsms.me/inter/) (SIL Open Font License).
