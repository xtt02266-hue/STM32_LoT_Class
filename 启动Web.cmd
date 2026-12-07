@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0web-dashboard\start.ps1" -Desktop -HotspotName "15pm" %*
if not errorlevel 1 exit /b 0
echo.
echo Startup failed. See the message above.
pause
exit /b 1
