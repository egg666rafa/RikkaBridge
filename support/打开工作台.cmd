@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
pwsh -NoProfile -File ".\run.ps1" Start %*
if errorlevel 1 pause
