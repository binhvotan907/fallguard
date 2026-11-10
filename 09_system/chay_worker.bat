@echo off
chcp 65001 >nul
REM Chạy worker (đọc camera, chạy YOLO pose + mô hình) trên laptop, gửi kết quả vào FallGuard đang chạy bằng Docker.
REM Token lấy từ file .env (FG_WORKER_TOKEN). Thêm camera trên web trước: Camera -> Thêm camera.
REM Thêm tham số nếu cần, ví dụ:  chay_worker.bat --cameras 1
cd /d "%~dp0"
for /f "usebackq tokens=1,* delims==" %%a in (".env") do (
  if "%%a"=="FG_WORKER_TOKEN" set "FG_WORKER_TOKEN=%%b"
)
if not defined FG_WORKER_TOKEN (
  echo Không tìm thấy FG_WORKER_TOKEN trong file .env
  pause
  exit /b 1
)
set "FG_API_URL=http://localhost:8000"
cd worker
python -m fallguard_worker %*
pause
