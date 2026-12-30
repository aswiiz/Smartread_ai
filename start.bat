@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe call install.bat
:again
.venv\Scripts\python.exe reader.py
timeout /t 5 /nobreak >nul
goto again
