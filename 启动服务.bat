@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ================================================
echo    知序 AI - 启动本地服务
echo ================================================
echo.

set BACKEND_PORT=8001
set FRONTEND_PORT=5173
set HAS_BACKEND=0
set HAS_FRONTEND=0

for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":%BACKEND_PORT%" ^| findstr "LISTENING"') do set HAS_BACKEND=1
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":%FRONTEND_PORT%" ^| findstr "LISTENING"') do set HAS_FRONTEND=1

if "!HAS_BACKEND!"=="1" (
    echo [后端] 已在运行 ^(127.0.0.1:%BACKEND_PORT%^)
) else (
    if not exist "backend\.venv\Scripts\python.exe" (
        echo [后端] 错误: 找不到 backend\.venv\Scripts\python.exe
        echo        请先在 backend 目录执行:
        echo          py -3.12 -m venv .venv
        echo          .venv\Scripts\python.exe -m pip install -r requirements.txt
        echo.
        pause
        exit /b 1
    )
    echo [后端] 启动中...
    start "知知-后端" /min /D "%~dp0backend" cmd /k ".venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port %BACKEND_PORT%"
)

if "!HAS_FRONTEND!"=="1" (
    echo [前端] 已在运行 ^(127.0.0.1:%FRONTEND_PORT%^)
) else (
    if not exist "frontend\node_modules" (
        echo [前端] 错误: 找不到 frontend\node_modules
        echo        请先在 frontend 目录执行: npm install
        echo.
        pause
        exit /b 1
    )
    echo [前端] 启动中...
    start "知知-前端" /min /D "%~dp0frontend" cmd /k "npm run dev"
)

echo.
echo 等待服务就绪...
set /a WAIT=0
:WAITLOOP
ping -n 3 127.0.0.1 >nul
set /a WAIT+=2
curl -s -o nul -m 2 http://127.0.0.1:%BACKEND_PORT%/health
set BK=!errorlevel!
curl -s -o nul -m 2 http://127.0.0.1:%FRONTEND_PORT%/
set FE=!errorlevel!
if "!BK!"=="0" if "!FE!"=="0" goto READY
if !WAIT! GEQ 40 goto TIMEOUT
echo    已等 !WAIT! 秒...
goto WAITLOOP

:READY
echo.
echo ================================================
echo    启动完成
echo ================================================
for /f "tokens=2 delims=:" %%i in ('ipconfig ^| findstr /c:"IPv4"') do (
    set IP=%%i
    set IP=!IP: =!
    if not "!IP!"=="" echo    局域网:  http://!IP!:%FRONTEND_PORT%/
)
echo    本机:    http://127.0.0.1:%FRONTEND_PORT%/
echo    后端:    http://127.0.0.1:%BACKEND_PORT%/health
echo    账号:    demo / demo123
echo ================================================
echo.
echo 关闭终端窗口只影响日志显示，服务继续运行。
echo 要停止服务请双击 [停止服务.bat]。
echo.
start "" http://127.0.0.1:%FRONTEND_PORT%/
ping -n 6 127.0.0.1 >nul
exit /b 0

:TIMEOUT
echo.
echo ================================================
echo    启动超时 ^(等 40 秒仍未就绪^)
echo ================================================
echo    后端 curl 返回: !BK!   ^(0=正常^)
echo    前端 curl 返回: !FE!   ^(0=正常^)
echo.
echo    排查建议:
echo      1. 看任务栏里 [知知-后端] [知知-前端] 两个最小化窗口的报错
echo      2. 后端依赖: cd backend  ^&^&  .venv\Scripts\python.exe -m pip install -r requirements.txt
echo      3. 前端依赖: cd frontend  ^&^&  npm install
echo      4. 端口占用: netstat -ano ^| findstr ":8001"
echo.
pause
exit /b 1
