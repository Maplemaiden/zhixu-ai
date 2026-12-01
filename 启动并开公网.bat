@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ================================================
echo    知序 AI - 启动并开放公网访问
echo ================================================
echo.

set CF=C:\Users\23038\Desktop\guoamo\tools_ngrok\cloudflared.exe
if not exist "%CF%" (
    echo 找不到 cloudflared: %CF%
    echo.
    echo 下载地址:
    echo   https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe
    echo 下载后放到该路径，或修改本文件顶部的 CF 变量。
    echo.
    pause
    exit /b 1
)

call "%~dp0启动服务.bat"

for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":5173" ^| findstr "LISTENING"') do set FE_UP=1
if not defined FE_UP (
    echo.
    echo 前端未启动，请先运行 [启动服务.bat]
    pause
    exit /b 1
)

echo.
echo 正在建立公网隧道，地址会显示在新窗口里，形如:
echo    https://xxxx-xxxx-xxxx.trycloudflare.com
echo.
echo 提示: 如果开了 VPN 或代理，隧道可能连不上，先关掉再试。
echo.

start "知知-公网隧道" cmd /k ""%CF%" tunnel --url http://127.0.0.1:5173 --no-autoupdate"

echo 注意事项:
echo   1. 地址是临时的，每次重启隧道都会变
echo   2. 关掉 [知知-公网隧道] 窗口即断开公网访问
echo   3. 拿到地址的人都能打开登录页，演示账号 demo / demo123
echo.
ping -n 7 127.0.0.1 >nul
exit /b 0
