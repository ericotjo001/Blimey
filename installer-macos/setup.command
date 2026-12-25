#!/bin/bash
# macOS: double-click in Finder (first time: right-click > Open).
cd "$(dirname "$0")/.." || exit 1
HERE="$(pwd)"
finish() {
    if [ "$1" = 0 ]; then   # success: close this Terminal window (setup showed its message)
        osascript -e 'tell application "Terminal" to close (every window whose name contains "setup.command")' >/dev/null 2>&1 &
        exit 0
    fi
    echo; read -r -p "Press Enter to close this window..." _; exit "$1"
}
# 1) portable Python with Tkinter (pyembx), 2) embedded Python (pythonemb), 3) system
for p in "$HERE/pyembx/python/bin/python3" "$HERE/pythonemb/python/bin/python3" "$HERE/pythonemb/bin/python3"; do
    if [ -x "$p" ]; then
        xattr -dr com.apple.quarantine "$HERE/pyembx" "$HERE/pythonemb" 2>/dev/null
        "$p" "$HERE/src/setup.py" "$@"; finish $?
    fi
done
for c in python3 python; do
    if command -v "$c" >/dev/null 2>&1 && \
       "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 6) else 1)' >/dev/null 2>&1; then
        "$c" "$HERE/src/setup.py" "$@"; finish $?
    fi
done
echo "No usable Python found."
echo "Install Python 3.9+ from python.org (includes Tkinter),"
echo "OR unzip a portable Python with Tkinter into the pyembx folder (see pyembx/README.txt),"
echo "then run this setup again."
finish 1
