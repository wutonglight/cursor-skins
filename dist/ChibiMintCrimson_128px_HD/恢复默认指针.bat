@echo off
chcp 65001 >nul
title 恢复 Windows 默认鼠标指针
echo 正在恢复系统默认鼠标指针...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0restore_default.ps1"
echo.
pause
