Embedded (portable) Python  -  optional
=======================================

Leave this folder empty to use the Python installed on your computer.
To make Blimey fully self-contained (e.g. on a PC where you can't install
Python), put a portable Python here. Blimey needs Tkinter.

TIP: pyembx/ is usually easier: setup can download a portable Python that
already includes Tkinter into it (see pyembx/README.txt).

WINDOWS - easiest: the python.org "embeddable package"
-------------------------------------------------------
1. Go to https://www.python.org/downloads/windows/ and download
   "Windows embeddable package (64-bit)", e.g. python-3.15.2-embed-amd64.zip
   (ARM PCs: the ARM64 one).
2. Unzip it into this folder. Either layout works:
     pythonemb\python.exe
     pythonemb\python-3.15.2-embed-amd64\python.exe   (what "Extract All" makes)
3. Run installer-windows\setup.bat. This package has no Tkinter, so setup offers to add it:
   it downloads the matching Tkinter part from python.org (tcltk.msi, ~5 MB),
   unpacks it with "msiexec /a" (just extracts - nothing is installed, no
   admin rights needed) and copies it into the embedded Python. Needs internet
   once. Then choose "Embedded Python".
   If the download is blocked (proxy/firewall), use the python-build-standalone
   option below instead. Details of the unpack step: states\tcltk-msiexec.log

ANY OS: python-build-standalone (includes Tkinter, no download during setup)
------------------------------------------------------------------------------
1. Go to  https://github.com/astral-sh/python-build-standalone/releases
2. Download the "install_only" build (.tar.gz) for your OS and CPU, e.g.
     Windows 64-bit:  cpython-3.12.x+DATE-x86_64-pc-windows-msvc-install_only.tar.gz
     macOS Apple M:   cpython-3.12.x+DATE-aarch64-apple-darwin-install_only.tar.gz
     macOS Intel:     cpython-3.12.x+DATE-x86_64-apple-darwin-install_only.tar.gz
     Linux 64-bit:    cpython-3.12.x+DATE-x86_64-unknown-linux-gnu-install_only.tar.gz
3. Extract it here. The archive contains a "python" folder, so you end up with
     pythonemb/python/python.exe        (Windows)
     pythonemb/python/bin/python3       (macOS / Linux)
   Windows 10+ can extract .tar.gz with:  tar -xzf FILE.tar.gz -C pythonemb
4. Run setup again (installer-windows\setup.bat, installer-macos/setup.command
   or installer-linux/setup.sh) and choose
   "Embedded Python".
