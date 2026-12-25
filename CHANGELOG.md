# Changelog

Release notes are taken from the section for each version.

## v-3-3
- Windows setup: the portable Python download no longer needs a PowerShell script file.
  `installer-windows/getpython.bat` uses only built-in tools (curl, findstr, certutil, tar),
  so it works on locked-down servers where `.ps1` files are blocked by Group Policy.

## v-3-2
- New `pyembx/` option: a portable Python **with Tkinter** (python-build-standalone),
  downloaded and SHA-256 verified by setup ("Download it" button, console Y/n, `--mode embx`).

## v-3-1
- Edit > Move Line Up/Down (Ctrl+Shift+Up/Down; macOS Cmd+Ctrl+Up/Down).
- View > Split View: a second, live-synced view of the same file in the next pane.

## Earlier versions
- v-3-0 and before: editor, panes and layouts, sessions, syntax checkers, run console,
  Ollama project assistant, folder-copy installer with labelled copies.
