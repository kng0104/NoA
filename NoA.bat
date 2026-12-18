@echo off
rem Run NOA demo (demo.py) from this folder
cd /d "%~dp0"
set "PY="
if exist "%LOCALAPPDATA%\Python\pythoncore-3.12-64\python.exe" set "PY=%LOCALAPPDATA%\Python\pythoncore-3.12-64\python.exe"
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined PY (where py >nul 2>nul && set "PY=py")
if not defined PY set "PY=python"
start "NOA" /min cmd /c ""%PY%" demo.py || pause"
