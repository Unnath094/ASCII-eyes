@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" ascii_video.py %*
if errorlevel 1 pause
