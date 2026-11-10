# In địa chỉ công khai hiện tại của Cloudflare Quick Tunnel (lấy từ log container "tunnel").
# Dùng: powershell -ExecutionPolicy Bypass -File deploy\tunnel_url.ps1   (chạy trong thư mục 09_system)
param([int]$WaitSeconds = 60)
$ErrorActionPreference = 'SilentlyContinue'
Set-Location (Split-Path $PSScriptRoot -Parent)
$url = $null
$deadline = (Get-Date).AddSeconds($WaitSeconds)
while (-not $url -and (Get-Date) -lt $deadline) {
    $log = (docker compose --profile tunnel logs tunnel 2>&1 | Out-String)
    $m = [regex]::Matches($log, 'https://[a-z0-9-]+\.trycloudflare\.com')
    if ($m.Count -gt 0) { $url = $m[$m.Count - 1].Value } else { Start-Sleep -Seconds 2 }
}
if (-not $url) {
    Write-Host 'Chưa lấy được địa chỉ tunnel. Kiểm tra: docker compose --profile tunnel logs tunnel' -ForegroundColor Yellow
    exit 1
}
Write-Host ''
Write-Host '  FallGuard đang online:' -ForegroundColor Green
Write-Host "  Web     : $url"
Write-Host "  API docs: $url/docs"
Write-Host '  App điện thoại: ở màn hình đăng nhập, nhập địa chỉ máy chủ ở trên'
Write-Host '  (Địa chỉ đổi mỗi lần tunnel khởi động lại)'
Write-Host ''
try { Set-Clipboard -Value $url; Write-Host '  Đã chép địa chỉ vào clipboard.' } catch {}
