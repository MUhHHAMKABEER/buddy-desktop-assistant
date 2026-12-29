@echo off
cd /d "%~dp0"
title Voice Assistant
".venv\Scripts\python.exe" assistant.py
echo.
echo Voice assistant stopped.
pause
