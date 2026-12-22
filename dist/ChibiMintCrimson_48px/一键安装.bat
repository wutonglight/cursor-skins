@echo off
chcp 65001 >nul
title 安装鼠标皮肤 - Chibi Mint Crimson (48px)
echo 正在安装并应用动态鼠标皮肤...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0apply_cursors.ps1"
echo.
pause
