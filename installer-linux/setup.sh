#!/bin/sh
# Linux: run "installer-linux/setup.sh" (or "sh setup.sh" if it is not executable).
cd "$(dirname "$0")/.." || exit 1
HERE="$(pwd)"
# 1) portable Python with Tkinter (pyembx), 2) embedded Python (pythonemb), 3) system
for p in "$HERE/pyembx/python/bin/python3" "$HERE/pythonemb/python/bin/python3" "$HERE/pythonemb/bin/python3"; do
    if [ -x "$p" ]; then exec "$p" "$HERE/src/setup.py" "$@"; fi
done
for c in python3 python; do
    if command -v "$c" >/dev/null 2>&1 && \
       "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 6) else 1)' >/dev/null 2>&1; then
        exec "$c" "$HERE/src/setup.py" "$@"
    fi
done
echo "No usable Python found."
echo "Install Python 3.9+ with Tkinter (e.g. 'sudo apt install python3 python3-tk'),"
echo "OR unzip a portable Python with Tkinter into the pyembx folder (see pyembx/README.txt),"
echo "then run this setup again."
exit 1
