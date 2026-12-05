@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Kurulum.ps1" -Action Rollback -Interactive
exit /b %errorlevel%
