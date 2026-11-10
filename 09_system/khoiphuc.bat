@echo off
chcp 65001 >nul
REM Khôi phục FallGuard từ bản sao lưu. Không tham số = bản mới nhất; hoặc kéo thả file zip vào file này.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0deploy\khoiphuc.ps1" %1
pause
