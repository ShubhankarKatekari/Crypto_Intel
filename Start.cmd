@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe py -3.12 -m venv .venv
if errorlevel 1 goto error
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto error
echo Open http://127.0.0.1:8765 after the server starts.
.venv\Scripts\python.exe app.py
if errorlevel 1 goto error
exit /b 0
:error
echo Check that Python 3.12 and pip are installed. See README.md.
pause
