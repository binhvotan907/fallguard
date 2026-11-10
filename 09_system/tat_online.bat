@echo off
chcp 65001 >nul
REM Tắt FallGuard (giữ nguyên dữ liệu trong volume Docker).
cd /d "%~dp0"
docker compose --profile monitoring --profile tunnel stop
echo Đã tắt FallGuard. Dữ liệu vẫn được giữ, lần sau chạy chay_online.bat.
pause
