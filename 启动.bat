@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

where py >nul 2>nul
if errorlevel 1 (
    echo 未找到 Python，请先安装 Python 3.10 或更高版本。
    echo 下载地址：https://www.python.org/downloads/
    pause
    exit /b 1
)

py app.py
if errorlevel 1 (
    echo.
    echo 程序异常退出。可以尝试在命令行运行：py app.py
    pause
)
