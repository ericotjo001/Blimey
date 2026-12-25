@echo off
rem Download a portable Python WITH Tkinter (python-build-standalone) into %1.
rem Plain batch + curl.exe, tar.exe and certutil (built into Windows 10 1803+ and
rem Windows Server 2019+): no PowerShell script, so execution policies don't matter,
rem and nothing needs admin rights. Exit codes: 0 ok, 1 failed, 2 curl/tar missing.
rem Behind a proxy: set HTTPS_PROXY=http://proxy:port before running setup.
setlocal EnableDelayedExpansion
set "DEST=%~1"
if "%DEST%"=="" set "DEST=%~dp0..\pyembx"
set "ARCH=x86_64"
if /i "%PROCESSOR_ARCHITECTURE%"=="ARM64" set "ARCH=aarch64"
if /i "%PROCESSOR_ARCHITEW6432%"=="ARM64" set "ARCH=aarch64"
if /i "%PROCESSOR_ARCHITECTURE%"=="x86" if not defined PROCESSOR_ARCHITEW6432 set "ARCH=i686"
set "TRIPLE=%ARCH%-pc-windows-msvc"
where curl.exe >nul 2>nul || (echo curl.exe is not available on this Windows. & exit /b 2)
where tar.exe >nul 2>nul || (echo tar.exe is not available on this Windows. & exit /b 2)

set "WORK=%TEMP%\pyembx-%RANDOM%%RANDOM%"
mkdir "%WORK%" || exit /b 1

echo Looking up the newest portable Python (python-build-standalone) ...
curl.exe -fsSL --retry 3 -o "%WORK%\latest.json" "https://raw.githubusercontent.com/astral-sh/python-build-standalone/latest-release/latest-release.json" || goto fail
set "PREFIX="
for /f "usebackq tokens=1,* delims=:" %%A in (`findstr /c:"asset_url_prefix" "%WORK%\latest.json"`) do set "PREFIX=%%B"
rem PREFIX is now   "https://github.com/.../download/TAG",   (strip spaces, quotes, comma)
set "PREFIX=!PREFIX: =!"
set "PREFIX=!PREFIX:"=!"
set "PREFIX=!PREFIX:,=!"
if not "!PREFIX:~0,8!"=="https://" (echo Could not read latest-release.json. & goto fail)

curl.exe -fsSL --retry 3 -o "%WORK%\SHA256SUMS" "!PREFIX!/SHA256SUMS" || goto fail
set "NAME="
set "SHA="
rem Python 3.12, else 3.13 (findstr: "+" is a plain character, "." needs "\.")
for %%V in (12 13) do if not defined NAME (
    for /f "tokens=1,2" %%a in ('findstr /r /c:"cpython-3\.%%V\.[0-9]*+[0-9]*-%TRIPLE%-install_only\.tar\.gz" "%WORK%\SHA256SUMS"') do (
        set "SHA=%%a"
        set "NAME=%%b"
    )
)
if not defined NAME (echo No portable Python build for %TRIPLE% in the newest release. & goto fail)

echo Downloading !NAME! (about 30-60 MB) ...
set "URLNAME=!NAME:+=%%2B!"
curl.exe -fL --retry 3 -o "%WORK%\python.tar.gz" "!PREFIX!/!URLNAME!" || goto fail

set "GOT="
for /f "skip=1 delims=" %%h in ('certutil -hashfile "%WORK%\python.tar.gz" SHA256') do if not defined GOT set "GOT=%%h"
set "GOT=!GOT: =!"
if /i not "!GOT!"=="!SHA!" (echo The download is damaged: checksum does not match. & goto fail)

echo Unpacking ...
if not exist "%DEST%" mkdir "%DEST%"
if exist "%DEST%\python" rmdir /s /q "%DEST%\python"
tar.exe -xzf "%WORK%\python.tar.gz" -C "%DEST%" || goto fail
if not exist "%DEST%\python\python.exe" (echo Unexpected archive layout. & goto fail)
rmdir /s /q "%WORK%" 2>nul
echo Portable Python ready: %DEST%\python\python.exe
exit /b 0

:fail
echo Download failed.
rmdir /s /q "%WORK%" 2>nul
exit /b 1
