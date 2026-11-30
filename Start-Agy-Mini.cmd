@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>&1
if errorlevel 1 goto use_py
python -B "%~dp0local_tools.py"
goto finished
:use_py
where py >nul 2>&1
if errorlevel 1 (
    echo Agy Mini needs Python 3.10 or newer on PATH.
    pause
    exit /b 1
)
py -3 -B "%~dp0local_tools.py"
:finished
if errorlevel 1 pause
