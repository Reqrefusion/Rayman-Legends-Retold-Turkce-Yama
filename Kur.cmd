@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Kurulum.ps1" -Action Install -Interactive
exit /b %errorlevel%
