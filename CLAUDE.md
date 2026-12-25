# CLAUDE.md — Blimey (portable Python text editor)

## Goal
**Current version: Blimey-v-3-3** (`src/blimey/__init__.py` `VERSION`). Bump only the last number (v-3-1, v-3-2, …) per release unless the user asks for a new main version.

Blimey: a Sublime-like text editor written in pure Python + Tkinter, distributed as ONE plain folder.
No compilation, no installer. Works on Windows, macOS, Linux.

## Hard rules
- Standard library + Tkinter only. Third-party libs must be vendored into `src/vendor/`, never pip-installed: Pygments (pure Python) and tkinterdnd2 (tkdnd native binaries for drag and drop; optional — if it fails to load, drag and drop is disabled and nothing else breaks).
- Every path is resolved relative to the main folder (see `src/blimey/paths.py`), never the CWD.
- Code lives in `src/` (never written at runtime); everything the app writes lives in `states/`.
- The app must run on whichever interpreter `config.json` points to; never hardcode a Python path.
- Do not write outside the main folder except: user-opened files, files written by code the user runs, OS launcher files the user explicitly agreed to in setup, and the copy of the main folder setup makes at the location the user chose.

## Folder layout
```
Blimey/                  # the "main folder"
├── CLAUDE.md, README.md
├── installer-windows/setup.bat       # Windows: double-click to run setup
├── installer-macos/setup.command    # macOS:   double-click to run setup (chmod +x)
├── installer-linux/setup.sh         # Linux:   run setup (chmod +x)
├── Blimey-<label>.*     # launchers created by setup (.lnk/.bat/.pyw, .app, .desktop/.sh);
│                          #   old Blimey*.<ext> launchers are removed when setup re-runs
├── src/                   # all code; never written at runtime
│   ├── setup.py           # real setup logic, called by the 3 files above
│   ├── main.py            # entry point
│   ├── blimey/          # the app package (tabs, panes, layout, console, ...)
│   │   └── assistant/     # Ollama menu: panel, client, store, context, scope, agent, steps
│   ├── checkers/          # syntax checker plugins, one file per language
│   ├── install.py         # setup helper: label, copy the folder to <location>/Blimey-<label>
│   ├── iconmaker.py       # pure-Python icon maker (PNG/ICO/ICNS/SVG) for a label
│   ├── launchers.py       # OS launchers, made by setup.py
│   ├── embfix.py          # setup helper: add Tkinter to the python.org embeddable package
│   ├── embx.py            # setup helper: download python-build-standalone into pyembx/
│   ├── vendor/            # vendored deps (pygments, tkinterdnd2)
│   └── assets/            # default ("00") icon renders + glyphs.py (Inter ExtraBold atlas)
├── states/                # written by the app/setup: config.json, session.json,
│                          #   settings.json, blimey.log, tmp/, icons/ (labelled icon)
├── pyembx/                # empty by default; portable Python WITH Tkinter (embx.py downloads it)
│   └── README.txt
└── pythonemb/             # empty by default; user unzips a portable Python here
    └── README.txt
```
`states/config.json` (written by setup): `{"python": "<path>", "mode": "system"|"embx"|"embedded", "label": "00"}` (embx/embedded paths are stored relative to the main folder).

Distribution: `Blimey-v-<main>-<n>.zip`, which extracts to a `Blimey-v-<main>-<n>/` folder (the main folder, without states/launchers, without CLAUDE.md and .gitignore). Setup copies it to `<location>/Blimey-<label>` **without** `installer-*/`, CLAUDE.md, .gitignore (`install.SKIP_TOP`): installed copies carry no setup files (old `setup.*` / CLAUDE.md left by earlier versions are deleted on update).

## Labels and the icon
- Each installed copy has a **label** (default `00`; letters, digits, `-`, `_`; 1–24 chars). It names the folder `Blimey-<label>`, the window title / taskbar / dock name (`Blimey <label>`), the Tk window class `Blimey-<label>` (Linux `StartupWMClass`; Windows AppUserModelID), the macOS bundle id, the Windows Desktop shortcut and the Linux menu entry `blimey-<label>.desktop`. Copies with different labels are fully independent.
- Icon: light pink rounded square, maroon "BM" on top, the label's first two characters in green below. `src/iconmaker.py` draws it in pure Python from the glyph atlas `src/assets/glyphs.py` and writes PNGs, ICO, ICNS and SVG to `states/icons/`; the app and launchers fall back to `src/assets/` (label `00`).

## Setup flow (`setup.*` → `setup.py`)
The three shell launchers (in `installer-<os>/`, working on the parent folder) are tiny. Each one:
1. If `pyembx/python/` (python-build-standalone, has Tkinter) contains an interpreter, use it; else `pythonemb/` (`pythonemb/python.exe`, `pythonemb/python/python.exe`, `pythonemb/python/bin/python3`, or `pythonemb/bin/python3`) to run `src/setup.py`.
2. Else try system `python3` / `python` / `py -3` (Windows).
3. If no Python is found: Windows `setup.bat` offers to download python-build-standalone into `pyembx/` with `installer-windows/getpython.bat` (plain batch: `curl.exe`, `findstr`, `certutil -hashfile` for the SHA-256 check, `tar.exe`; all built into Windows 10 1803+/Server 2019+; same source as `embx.py`). No PowerShell **script file**: locked-down servers block .ps1 files by Group Policy ("UnauthorizedAccess", which `-ExecutionPolicy Bypass` cannot override). Only if curl/tar are missing (exit code 2) does it fall back to `getpython.ps1`, run as text via `[scriptblock]::Create(...)` (execution policy applies to script files only). Then it continues; otherwise print a clear message (install Python 3.9+, OR put a portable build into `pyembx/`), then re-run setup.

`setup.py` then:
1. Detects the OS (`sys.platform`).
2. Asks the user (Tkinter dialog if available, else console prompt):
   - **System Python** (default) — the interpreter running setup, if it is not from `pyembx/` or `pythonemb/`.
   - **Portable Python with Tkinter** (`embx`) — from `pyembx/`. If empty: the GUI has a "Download it" button (worker thread + polled progress label), the console asks Y/n; when no option works at all, console setup offers it too. `--mode embx --yes` downloads without asking.
   - **Embedded Python** — from `pythonemb/`.
   - **Label** (default `00`, or the copy's current label).
   - **Location** (default: the Desktop; "Keep Here" = this folder, no copy). The target is `<location>/Blimey-<label>`; if it differs from the current folder, setup copies the main folder there (without `states/` contents or launchers; an existing Blimey there is updated, its `states/` kept) and re-runs `setup.py --here --label <label>` in the copy.
3. Validates the chosen interpreter: version ≥ 3.9 AND `import tkinter` works. If the check fails, explain why and offer the other option.
4. Writes `states/config.json` and the labelled icons (`states/icons/`).
5. Creates the OS launcher in the main folder (all named `Blimey`, all using the Blimey icon):
   - **Windows**: `Blimey-<label>.pyw` + `.bat` + `.lnk` (PowerShell `WScript.Shell`, icon `states/icons/blimey.ico`). The `.bat` calls `pythonw.exe src\main.py` (relative path for the embedded Python). Optional Start-menu + Desktop shortcuts only if the user agrees.
   - **macOS**: `Blimey-<label>.app/` bundle: `Contents/Info.plist`, `Contents/Resources/blimey.icns`, `Contents/MacOS/Blimey` (a shell script that `exec`s the configured Python on `../../../src/main.py`, `chmod +x`). Remove quarantine with `xattr -dr com.apple.quarantine` and tell the user about right-click → Open on first launch.
   - **Linux**: `Blimey-<label>.desktop` (+ `.sh`) with `Exec=` set to an absolute path, `Icon=` the PNG, and `chmod +x`. Optionally copy it to `~/.local/share/applications/blimey-<label>.desktop` (only if the user agrees).
6. Finish: the console window closes by itself on success (Windows `.bat` pauses only on errors; macOS `.command` closes its Terminal window via `osascript`); console-mode setup waits for Enter instead. `finish.py` shows one short message ("installed in …" / "updated, settings kept") with **Open Folder** / Close, plus any warning lines (FAILED / not set) from the launcher step.
7. Re-running setup is safe. Pointing a (newer) installer at an existing `Blimey-<label>` **updates** it: `install.copy_to` renames the old `src/` aside (fails cleanly if that copy is running on Windows), copies the new program, deletes the old `src/` (restores it if the copy fails). `states/` (config, session, settings, log, icons) and `pythonemb/` are kept; `config.json` is merged — its Python path is kept when the mode is unchanged and the file still exists. The GUI preselects the Python mode the existing copy uses.

## Embedded Python — IMPORTANT
- **`pyembx/` (preferred)**: `src/embx.py` fetches `latest-release.json` from the `latest-release` branch of github.com/astral-sh/python-build-standalone (no GitHub API: it is rate-limited), then that release's `SHA256SUMS`, picks `cpython-3.12.*-<arch>-<os>-install_only.tar.gz` for this machine (`embx.triple()`; else 3.13, else newest), downloads it (urllib, `%2B` for `+`), verifies SHA-256, extracts with a member safety check (no absolute paths, `..` or outside links) to `states/tmp/pyembx` and moves `python/` to `pyembx/python/`. Python 3.6+ compatible (may run on the Tk-less embeddable Python). Recent builds ship Tk 9.0.
- Sources: the python.org Windows embeddable package (see below), or **python-build-standalone** (github.com/astral-sh/python-build-standalone), the `install_only` builds. They include Tkinter and exist for Windows, macOS and Linux.
- The official python.org Windows "embeddable zip" has no Tkinter. `src/embfix.py` fixes that during setup (with the user's OK): it asks the embedded Python for its exact version/CPU, downloads `https://www.python.org/ftp/python/<ver>/<amd64|arm64|win32>[a|b|rcN]/tcltk.msi`, unpacks it with `msiexec /a` (administrative extract: no install, no admin, LaunchConditions not run), copies `DLLs/`, `tcl/`, `Lib/tkinter/` into the embedded Python (same layout as a full install) and adds `DLLs` and `Lib` to its `python3XX._pth`. Recent Windows builds use Tcl/Tk 9 (tkdnd has tcl9 binaries).
- Embedded interpreters are also found one folder deeper (`pythonemb/*/python.exe`, `pythonemb/*/bin/python3`), since Windows "Extract All" creates a subfolder.
- `pythonemb/README.txt` explains: download the build for your OS/CPU, unzip so the interpreter ends up at one of the paths in setup step 1, then re-run setup.
- Keep `pythonemb/` in the repo with only the README (`.gitignore` everything else in it).

## Editor features
- New / Open / Save / Save As / Close; recent files list.
- **Open Folder** → sidebar file tree (`ttk.Treeview`), lazy-loaded.
- Multiple tabs per pane (custom tab bar: bordered active tab, + / ▾ buttons, ‹ › overflow arrows); dirty marker; prompt on close if unsaved. Tabs can be detached into their own windows.
- **Layout**: arbitrary rows × columns of panes (nested `ttk.PanedWindow`). Menu presets: 1, 2 columns, 2 rows, 2×2, plus a custom "R × C" dialog. Tabs can be moved between panes.
- **Split View** (View menu, tab context menu; Sublime's "New View into File"): `app.split_view` opens a second view of the current file in the next pane (switching to 2 columns if there is one pane). Views are Tk text peers (`ProxyText(peer_of=…)`) sharing text, undo stack, modified flag and tags; selection, cursor and scroll are per view. Views of one document share `uid`; `EditorTab.siblings()` finds them. An edit in one view re-highlights/redraws the others (`_on_change`), `sync_meta()` copies path/encoding/disk stamp/lexer, check results go to the view that asked and are copied to siblings, Problems/status/quit count a document once, closing one of several views never asks to save. Current-line tag is per view (`_curtag`), but tags are shared, so with split views only the focused view marks its line. Session saves `doc` ids; later views of a doc are restored as clones.
- **Move Line Up/Down** (Edit menu; Ctrl+Shift+Up/Down, macOS Cmd+Ctrl+Up/Down): `editing.move_lines` moves the current line or all selected lines, keeps cursor/selection, one undo step.
- Line numbers, find/replace, go to line, undo/redo.
- Selection is a clearly visible neutral grey (theme.py `select` / `select_inactive`), syntax colours stay visible on it.
- Right-click in the text (`textmenu.py`): Undo, Redo, Cut, Copy, Paste, Delete, Select All, Find / Replace, Go to Line, Indent, Unindent. Right-clicking outside the selection moves the cursor there first.
- Syntax highlighting via vendored Pygments, applied incrementally to visible lines only (performance).
- Session (layout, sash positions, every tab's file/cursor/scroll/selection/unsaved text, detached windows, engine, run directory) persisted to `states/session.json`.
- Files changed on disk are reloaded when the user returns to the app.
- Run (Ctrl+B) the current Python file with the chosen **engine** (Tools > Engine; default = setup's interpreter) in the chosen **directory** (Tools > Directory; default: the folder of the file being run; untitled files: the sidebar folder, else the user's home). Output goes to the Console tab of the bottom "problem panel" (Ctrl+J), which also holds Problems.
- Drop files from the OS file manager onto a pane to open them there (tkdnd).
- Tab context menu: Close, Close Others, Move to, Detach, Open in Folder (file manager, file selected), Open in Browser (the default browser, looked up explicitly so a .py is never executed), Copy Path.
- Shortcuts: Ctrl+F find/replace, Ctrl+H sidebar, Ctrl+J problem panel, Ctrl+B run, Ctrl+Shift+B stop, Ctrl+Shift+Up/Down move lines.

## Ollama assistant (`src/blimey/assistant/`, menu "Ollama")
Local AI project agent via a local Ollama server (default `http://localhost:11434`; stdlib `urllib`, proxies bypassed). The **Ollama** menu holds only the core: New Project…, Open Project…, Chat Window (Ctrl+L), New Chat, Undo Last AI Changes, Reset Project AI…, Model ▸, Settings….
- **Chat window**: a separate Toplevel placed beside the main window (same menu bar); closing it only hides it; geometry kept in the session. Enter sends, Shift+Enter = new line. Light colour scheme of its own (`chatstyle.py`: `PAL` + `Chat.*` ttk styles, independent of the editor theme): names in dark green, user messages on a background one shade darker than the window, assistant messages one shade darker again (`u_msg` / `a_msg` text tags, created first so code/meta tags win).
- **Rewind** (`rewind.py`): every user message has "↶ rewind to here": the chat is cut back to before that message (which returns to the input box) and every AI change batch made after it in this chat (`changes[].chat` / `.msg` = index of the reply that made it) is undone, newest first (`agent.undo_batch`).
- **Context picker** (`scope.py`, under the chat): Current file (+ its syntax problems), Selection, Whole project, Folder: <rel> (Choose folder…, or sidebar right-click → *Use as Ollama Context*), Nothing. Kept per project (`project.json`: `ctx_scope`, `ctx_folder`). Project/folder context packs file contents (open tabs: their current text) up to ~half of `num_ctx`; the rest is listed by name for `read:` (`context.py`). The project's file list is always in the system prompt.
- **Stateful per project** (project = the sidebar folder; none → `_scratch`): `states/ollama/projects/<name>-<hash>/project.json` (current chat, context choice, undo history) and `chats/<id>.json` (every turn, restored on restart). **Reset Project AI** deletes that folder (chats, history, backups); project files untouched. `states/ollama/settings.json`: URL, model (default `gemma4:latest`; falls back to the first installed model), temperature, num_ctx (16384), keep_alive, max_file_chars.
- Each request = system prompt (role, project, protocol, file list) + conversation trimmed to ~num_ctx; the newest 2 user turns carry the context, older turns only what the user typed.
- Streaming `/api/chat` in a worker thread → queue → Tk polling (`client.py`); Stop cancels. Errors keep the question; Send with an empty box retries.
- **No file dumps in the chat** (`render.py`): while streaming, a code block being written shows as one ticker line (tag `ticker`, `wrap="none"`: never wraps, so the chat does not jump) (`✎ writing main.py … line 37 │ <that line>`), and file actions end up as one summary line (`✎ write main.py (42 lines)`, `✎ edit x.py (2 changes)`). Other code blocks over 25 lines show 10 lines + "… N more lines"; their Copy / Insert / Replace Sel. / Replace File / New Tab buttons use the full code. File contents read for the model are never shown.

### Project agent workflow
1. **New Project…** (name + location, default `~/Documents/BlimeyProjects`, remembered as `projects_dir`) creates the folder; **Open Project…** picks one. The project folder = the sidebar folder = the agent's workspace (`projects.py`).
2. With a project, the system prompt includes `agent.PROTOCOL`: the model acts through fenced blocks ```` ```file:path ```` (whole file), ```` ```edit:path ```` (SEARCH/REPLACE pairs), ```` ```delete:path ````, ```` ```read:path ````. Paths are relative and must stay inside the folder (`agent.safe_path`, realpath check).
3. After each finished reply (`steps.after_reply`): edits to **existing** files are applied immediately (backup in `states/ollama/projects/<key>/backups/<stamp>/`; an open tab is changed as one undo step and saved; changed files are opened). **Creating or deleting** files is listed in an approval dialog; approved ones are carried out by running Python (the configured engine, `-c` script, logged in the Console).
   Leniency for small models (`agent.parse_ops`, `fix_rel`, `_fuzzy_replace`): `edit` without a colon or with a language word first; plain code blocks whose first comment line or the text just above names a file (language must fit the extension; a much shorter rewrite of a big file is skipped as a snippet); paths with `./`, the project folder's name or an absolute path inside the project; SEARCH matched ignoring indentation/trailing spaces and the replacement re-indented; a file created and then edited in the same reply is edited before approval. A "whole file" containing placeholders ("... rest unchanged") is refused. A failed edit sends the file's real content back.
4. Results (plus contents of files read, after the edits) go back to the chat as a `tool` message. **Chaining**: whenever something happened (edit, create, delete, read, failure, rejection) the model automatically gets another turn to take the next step; it ends its turn by replying without action blocks (the protocol says so). Limit `settings["max_steps"]` (default 12, Settings dialog); when reached the status says to press Send with an empty box to let it continue. Stop interrupts the chain.
   The approval dialog keeps **Accept / Reject** fixed at the bottom; the items are in a scrollable list with a preview.
5. Each reply's changes are one batch in `project.json` `changes` (last 30); **Undo Last AI Changes** reverts the newest batch and tells the model.

## Windows taskbar identity (`src/blimey/winshell.py`)
Pinning a Tk window would otherwise pin `pythonw.exe` (Python icon). The process gets the explicit AppUserModelID `Blimey.Blimey-<label>` (main.py); every top-level window gets the same ID plus relaunch command/name/icon (`SHGetPropertyStoreForWindow`); setup stamps the same ID on `Blimey-<label>.lnk` and, with the user's OK (checkbox, on by default on Windows), on Start-menu and Desktop shortcuts — Windows resolves a pinned running window through the Start-menu shortcut with the matching ID. Plain ctypes COM; failures are reported in setup's message and logged as `taskbar:` lines.

## Syntax checker plugins (`src/checkers/`)
Each file is auto-discovered at startup. Contract:
```python
EXTENSIONS = [".py", ".pyw"]           # files this checker handles
def check(text: str, path: str | None) -> list[dict]:
    # return [{"line": int (1-based), "col": int, "msg": str, "severity": "error"|"warning"}]
```
- Run on save and after typing pauses (debounce ~500 ms), in a worker thread; never block the UI.
- A checker may shell out to an external tool (e.g. `node --check`). If the tool is missing, return a single warning, never crash.
- A broken plugin file is logged and skipped; it must not stop the app.
- Shipped by default: `python.py` (via `ast`/`compile`), `json.py` (via `json`).
- Errors are shown as gutter markers + an underline + a bottom problems panel.

## Code conventions
- Python 3.9+ syntax only (no `match`, no 3.10+ union `|` at runtime).
- Keep modules small; no single file over ~400 lines.
- Test manually on all 3 OSes where possible; at minimum, `python -m py_compile` over all files.

## Releasing (GitHub: ericotjo001/Blimey)
1. Bump `VERSION` in `src/blimey/__init__.py`, the version in `README.md`'s title
   (`Blimey <sub>v-X-Y</sub>`) and in its "Get the installer folder" text, and add a `## v-X-Y`
   section at the top of `CHANGELOG.md` (it becomes the release notes).
2. Commit and push `main`. `.github/workflows/release.yml` builds `Blimey-v-X-Y.zip` (no
   CLAUDE.md, .gitignore, .gitattributes, .github) and publishes release `Blimey-v-X-Y`; it
   skips versions that already have one and fails if README and VERSION disagree.
   Check: `gh api repos/ericotjo001/Blimey/actions/runs -q '.workflow_runs[0].conclusion'`.
- Keep `.bat` files CRLF (`.gitattributes` enforces it).
