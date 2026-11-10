# CD: triển khai bản mới lên laptop (bản Docker + Cloudflare Tunnel). Do job "deploy" của GitHub Actions gọi trên
# self-hosted runner sau khi CI đạt; chạy tay cũng được: powershell -ExecutionPolicy Bypass -File deploy\cd_deploy.ps1
#   1. sao lưu dữ liệu (nếu hệ thống đang chạy)
#   2. giữ image API hiện tại làm bản quay lui (09_system-api:previous)
#   3. build image mới
#   4. hệ thống đang chạy → thay container API, kiểm tra /api/health; lỗi → quay lui image cũ, báo thất bại
#      hệ thống đang tắt → chỉ build sẵn, lần chạy chay_online.bat sau dùng bản mới
$ErrorActionPreference = 'Continue'
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root
$image = '09_system-api'
function Step([string]$m) { Write-Host "==> $m" }
function Fail([string]$m) { Write-Host "::error::$m"; Write-Host "THẤT BẠI: $m" -ForegroundColor Red; exit 1 }

function Healthy([int]$seconds) {
    $deadline = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $deadline) {
        try {
            $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 http://localhost:8000/api/health
            if ($r.StatusCode -eq 200 -and $r.Content -match '"ok"') { return $true }
        } catch {}
        Start-Sleep -Seconds 3
    }
    return $false
}

docker info *> $null
if ($LASTEXITCODE -ne 0) { Fail 'Docker Desktop chưa chạy trên laptop' }
$commit = (git rev-parse --short HEAD)
Step "Triển khai commit $commit"
$services = @(docker compose ps --status running --services 2>$null)
$apiRunning = $services -contains 'api'

if ($services -contains 'db') {
    Step 'Sao lưu dữ liệu trước khi triển khai'
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'saoluu.ps1')
    if ($LASTEXITCODE -ne 0) { Fail 'Sao lưu lỗi - dừng triển khai' }
}

docker image inspect "${image}:latest" *> $null
$hasPrev = ($LASTEXITCODE -eq 0)
if ($hasPrev) {
    docker tag "${image}:latest" "${image}:previous"
    Step "Giữ image hiện tại làm bản quay lui (${image}:previous)"
}

Step 'Build image API mới'
docker compose build api 2>&1 | ForEach-Object { "$_" } | Select-String -Pattern 'ERROR|error:|Built' | ForEach-Object { Write-Host "    $_" }
if ($LASTEXITCODE -ne 0) { Fail 'Build image lỗi - hệ thống vẫn chạy bản cũ' }

if (-not $apiRunning) {
    Step 'Hệ thống đang tắt: đã cập nhật mã nguồn và build sẵn image, lần chạy chay_online.bat sau sẽ dùng bản mới'
    exit 0
}

Step 'Thay container API bằng bản mới'
docker compose up -d --no-deps api 2>&1 | Out-Null
if (Healthy 120) {
    Step "Thành công: API khỏe, đang chạy commit $commit"
    exit 0
}

Write-Host 'API không khỏe sau 120 s - quay lui bản cũ' -ForegroundColor Yellow
docker compose logs --tail 30 api
if ($hasPrev) {
    docker tag "${image}:previous" "${image}:latest"
    docker compose up -d --no-deps api 2>&1 | Out-Null
    if (Healthy 120) { Fail "Bản mới ($commit) lỗi khi khởi động - đã quay lui về image trước, hệ thống vẫn chạy" }
}
Fail "Bản mới ($commit) lỗi và quay lui không thành công - kiểm tra docker compose logs api"
