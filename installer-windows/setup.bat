@echo off
rem Windows: double-click to run Blimey setup.
setlocal
cd /d "%~dp0.."
set "ROOT=%CD%\"
set "PY="
rem 1) portable Python with Tkinter (pyembx), 2) embedded Python (pythonemb), 3) system
if exist "%ROOT%pyembx\python\python.exe" set PY="%ROOT%pyembx\python\python.exe"
if not defined PY for /d %%D in ("%ROOT%pyembx\*") do if not defined PY if exist "%%~fD\python.exe" set PY="%%~fD\python.exe"
if not defined PY if exist "%ROOT%pythonemb\python.exe" set PY="%ROOT%pythonemb\python.exe"
if not defined PY if exist "%ROOT%pythonemb\python\python.exe" set PY="%ROOT%pythonemb\python\python.exe"
rem a zip extracted into its own subfolder, e.g. pythonemb\python-3.15.2-embed-amd64\python.exe
if not defined PY for /d %%D in ("%ROOT%pythonemb\*") do if not defined PY if exist "%%~fD\python.exe" set PY="%%~fD\python.exe"
if defined PY goto run
set "CHK=import sys; sys.exit(0 if sys.version_info >= (3, 6) else 1)"
python3 -c "%CHK%" >nul 2>nul
if not errorlevel 1 (set "PY=python3" & goto run)
python -c "%CHK%" >nul 2>nul
if not errorlevel 1 (set "PY=python" & goto run)
py -3 -c "%CHK%" >nul 2>nul
if not errorlevel 1 (set "PY=py -3" & goto run)
echo No usable Python found.
echo.
echo Setup can download a portable Python WITH Tkinter ^(python-build-standalone,
echo about 30-60 MB, once^) into the pyembx folder. Nothing is installed on Windows
echo and no admin rights are needed.
choice /c YN /m "Download it now"
if errorlevel 2 goto nopython
rem curl.exe + tar.exe (no PowerShell script: not blocked by execution policies)
call "%ROOT%installer-windows\getpython.bat" "%ROOT%pyembx"
if not errorlevel 2 goto gotpython
rem older Windows without curl/tar: PowerShell, run as text (execution policies only
rem block script FILES), still no admin rights needed
powershell -NoProfile -Command "& ([scriptblock]::Create([IO.File]::ReadAllText('%ROOT%installer-windows\getpython.ps1'))) -Dest '%ROOT%pyembx'"
:gotpython
if exist "%ROOT%pyembx\python\python.exe" (set PY="%ROOT%pyembx\python\python.exe" & goto run)
echo The download did not work.
:nopython
echo.
echo Install Python 3.9+ from python.org ^(it includes Tkinter^),
echo OR unzip a portable Python with Tkinter into the pyembx folder ^(see pyembx\README.txt^),
echo then run this setup again.
pause
exit /b 1
:run
%PY% "%ROOT%src\setup.py" %*
rem success: the window closes by itself (setup shows its own message)
if errorlevel 1 (echo. & pause)
