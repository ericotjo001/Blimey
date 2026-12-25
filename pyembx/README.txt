Portable Python WITH Tkinter  -  optional, recommended over pythonemb/
=====================================================================

Leave this folder empty to use the Python installed on your computer.
To make Blimey fully self-contained (no Python installed, no admin rights),
put a portable Python here. Unlike the python.org "embeddable package" (see
pythonemb/), this one already includes Tkinter, so nothing else is needed.

Source: python-build-standalone (the same builds uv and other tools use)
        https://github.com/astral-sh/python-build-standalone

EASIEST: let setup do it
------------------------
Run setup and choose "Portable Python with Tkinter (pyembx/)":
  * setup window: click "Download it" under that option
  * console setup: choose 2, then answer Y
  * Windows with no Python at all: setup.bat offers the download itself
    (curl.exe + tar.exe, built into Windows 10 / Server 2019 and newer;
    works without admin rights and where PowerShell scripts are blocked)
Setup picks the build for your OS and CPU (Python 3.12), downloads it from
GitHub (about 30-45 MB, once), checks its SHA-256 checksum and unpacks it to
  pyembx/python/python.exe       (Windows)
  pyembx/python/bin/python3      (macOS / Linux)

BY HAND
-------
1. Open https://github.com/astral-sh/python-build-standalone/releases/latest
2. Download the "install_only" build (.tar.gz, not "freethreaded" or
   "stripped") for your OS and CPU, e.g.
     Windows 64-bit:  cpython-3.12.x+DATE-x86_64-pc-windows-msvc-install_only.tar.gz
     Windows ARM:     cpython-3.12.x+DATE-aarch64-pc-windows-msvc-install_only.tar.gz
     macOS Apple M:   cpython-3.12.x+DATE-aarch64-apple-darwin-install_only.tar.gz
     macOS Intel:     cpython-3.12.x+DATE-x86_64-apple-darwin-install_only.tar.gz
     Linux 64-bit:    cpython-3.12.x+DATE-x86_64-unknown-linux-gnu-install_only.tar.gz
3. Extract it into this folder (it contains a "python" folder).
   Windows 10+:  tar -xzf FILE.tar.gz -C pyembx
4. Run setup again and choose "Portable Python with Tkinter (pyembx/)".
