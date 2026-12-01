@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

net session >nul 2>&1
if not "%errorlevel%"=="0" (
    echo 需要管理员权限才能停止服务，正在提权...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b 0
)

echo ================================================
echo    知序 AI - 停止本地服务
echo ================================================
echo.

set BACKEND_PORT=8001
set FRONTEND_PORT=5173

for %%P in (%BACKEND_PORT% %FRONTEND_PORT%) do (
    set FOUND=0
    for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":%%P" ^| findstr "LISTENING"') do (
        if not "%%a"=="0" (
            set FOUND=1
            echo [端口 %%P] 终止 PID=%%a
            taskkill /F /PID %%a >nul 2>&1
            if !errorlevel! neq 0 (
                taskkill /F /T /PID %%a >nul 2>&1
            )
        )
    )
    if "!FOUND!"=="0" echo [端口 %%P] 未占用
)

taskkill /F /FI "WINDOWTITLE eq 知知-后端*" >nul 2>&1
taskkill /F /FI "WINDOWTITLE eq 知知-前端*" >nul 2>&1

echo.
echo 等待端口释放...
ping -n 4 127.0.0.1 >nul

set OK=1
for %%P in (%BACKEND_PORT% %FRONTEND_PORT%) do (
    for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":%%P" ^| findstr "LISTENING"') do (
        if not "%%a"=="0" (
            echo [警告] 端口 %%P 仍被 PID=%%a 占用
            set OK=0
        )
    )
)

echo.
echo ================================================
if "!OK!"=="1" (
    echo    已全部停止
) else (
    echo    部分端口未释放
    echo.
    echo    若提示 [拒绝访问]，说明该进程属于其他用户或更高权限。
    echo    请打开任务管理器 ^(Ctrl+Shift+Esc^) - 详细信息
    echo    找到 python.exe 或 node.exe，右键 结束任务。
)
echo ================================================
ping -n 5 127.0.0.1 >nul
exit /b 0
