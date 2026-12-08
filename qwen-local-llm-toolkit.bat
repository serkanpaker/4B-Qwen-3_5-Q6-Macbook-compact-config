@echo off
setlocal
where py >nul 2>nul
if errorlevel 1 goto missing_python
py -3 "%~dp0toolkit.py" %*
set "toolkit_exit=%ERRORLEVEL%"
echo.
pause
exit /b %toolkit_exit%

:missing_python
echo Python 3 was not found. Install Python 3.9 or newer and enable the Python Launcher.
echo.
pause
exit /b 127
