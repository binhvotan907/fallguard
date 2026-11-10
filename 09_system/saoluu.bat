@echo off
chcp 65001 >nul
REM Sao lưu toàn bộ dữ liệu FallGuard (bản Docker) ra backups\fallguard_backup_<ngày giờ>.zip
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0deploy\saoluu.ps1"
pause
