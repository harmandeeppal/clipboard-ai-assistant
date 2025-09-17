@echo off
echo Starting AI Text Assistant as Administrator...
echo.
echo This will request administrator privileges to register global hotkeys.
echo.
pause
powershell -Command "Start-Process python -ArgumentList 'launch.py' -Verb RunAs"
