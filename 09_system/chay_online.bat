@echo off
chcp 65001 >nul
REM Chạy FallGuard online từ laptop: Docker (API + web + DB + MLflow + Prometheus + Grafana) + Cloudflare Quick Tunnel.
REM Yêu cầu: Docker Desktop đang chạy, file .env đã có (xem .env.example).
cd /d "%~dp0"
echo Đang khởi động FallGuard (Docker)...
docker compose --profile monitoring --profile tunnel up -d
if errorlevel 1 (
  echo Không khởi động được. Hãy mở Docker Desktop rồi chạy lại.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0deploy\tunnel_url.ps1"
echo Worker (đọc camera, chạy mô hình): mở chay_worker.bat
echo Tắt hệ thống:  tat_online.bat
pause
