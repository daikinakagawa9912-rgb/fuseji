@echo off
rem Set up on first run, then start the app.
rem - The environment lives in the user folder, so OneDrive does not sync it.
rem - "pip install -e" is avoided: its .pth file breaks in folders with Japanese names.
rem - v0.3.0 is CSV-only: no database drivers, only PySide6 (signed DLLs).
setlocal
cd /d "%~dp0"
if not exist src\fuseji goto notextracted
set "VENV=%USERPROFILE%\.fuseji\venv"
set "PY=%VENV%\Scripts\python.exe"
if exist "%VENV%\ready-0.3.0" goto start
echo Setting up. This takes a few minutes on the first run...
py -3 -m venv --clear "%VENV%" || python -m venv --clear "%VENV%" || goto nopython
"%PY%" -m pip install -r requirements.txt || goto error
type nul > "%VENV%\ready-0.3.0"
:start
set "PYTHONPATH=%~dp0src"
"%PY%" -m fuseji || goto error
exit /b 0

:notextracted
echo Please extract the whole ZIP file first, then run run.bat in the extracted folder.
pause
exit /b 1

:nopython
echo.
echo Python was not found. Install Python 3.11 - 3.15: https://www.python.org/downloads/
pause
exit /b 1

:error
echo.
echo Failed to start. Please check the message above.
pause
exit /b 1
