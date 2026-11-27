@echo off
setlocal
if exist "%~dp0.venv\Scripts\python.exe" (
    "%~dp0.venv\Scripts\python.exe" "%~dp0scripts\dev.py"
    goto :done
)
where py.exe >nul 2>nul
if not errorlevel 1 (
    py.exe -3 "%~dp0scripts\dev.py"
    goto :done
)
python.exe "%~dp0scripts\dev.py"
:done
exit /b %errorlevel%
