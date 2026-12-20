@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

set "URL=%~1"
if "%URL%"=="" set /p "URL=请输入贴吧帖子链接（可直接粘贴分享文本）："
if "%URL%"=="" (
    echo 没有输入链接。
    pause
    exit /b 1
)

py run.py "%URL%" --open
echo.
pause
