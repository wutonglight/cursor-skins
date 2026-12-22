@echo off
chcp 65001 >nul
title 安装高清鼠标皮肤 - Chibi Azure Gold HD (128px)
echo 正在安装并应用高清 128x128 蓝金礼帽动态鼠标皮肤...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0apply_cursors.ps1"
echo.
pause
