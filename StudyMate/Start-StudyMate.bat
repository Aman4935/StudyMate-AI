@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 goto python
py -3 start.py
goto finish
:python
python start.py
:finish
if errorlevel 1 (
    echo.
    echo StudyMate could not start. Check the message above.
    echo For installation help, see README.md. Python 3.12 is recommended.
    pause
)
endlocal
