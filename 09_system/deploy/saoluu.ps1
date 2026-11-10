# Sao lưu FallGuard (bản Docker): CSDL fallguard + mlflow (pg_dump), file media (clip keypoint, video kiểm thử), artifact MLflow.
# Kết quả: 09_system\backups\fallguard_backup_<ngày giờ>.zip (giữ 10 bản mới nhất).
# Dùng: saoluu.bat   (hoặc powershell -ExecutionPolicy Bypass -File deploy\saoluu.ps1)
# lệnh docker ghi tiến độ ra stderr → không coi là lỗi, tự kiểm tra mã thoát
$ErrorActionPreference = 'Continue'
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root
$ts = Get-Date -Format 'yyyyMMdd_HHmmss'
$backups = Join-Path $root 'backups'
$work = Join-Path $backups $ts
New-Item -ItemType Directory -Force $work | Out-Null

function Running([string]$svc) { (docker compose ps --status running --services 2>$null) -contains $svc }
function Step([string]$msg) { Write-Host "  - $msg" }

if (-not (Running 'db')) { Write-Host 'PostgreSQL (db) chưa chạy. Chạy chay_online.bat trước.' -ForegroundColor Yellow; exit 1 }
Write-Host "Sao lưu FallGuard ($ts)"

Step 'CSDL fallguard + mlflow (pg_dump)'
docker compose exec -T db sh -c 'pg_dump -U fallguard -Fc fallguard > /tmp/fallguard.dump && pg_dump -U fallguard -Fc mlflow > /tmp/mlflow.dump'
if ($LASTEXITCODE -ne 0) { throw 'pg_dump lỗi' }
docker compose cp db:/tmp/fallguard.dump (Join-Path $work 'fallguard.dump') 2>&1 | Out-Null; if ($LASTEXITCODE -ne 0) { throw "docker compose cp lỗi" }
docker compose cp db:/tmp/mlflow.dump (Join-Path $work 'mlflow.dump') 2>&1 | Out-Null; if ($LASTEXITCODE -ne 0) { throw "docker compose cp lỗi" }
docker compose exec -T db rm -f /tmp/fallguard.dump /tmp/mlflow.dump | Out-Null

Step 'File media (clip keypoint, video kiểm thử)'
docker compose cp api:/data/media (Join-Path $work 'media') 2>&1 | Out-Null; if ($LASTEXITCODE -ne 0) { throw "docker compose cp lỗi" }
Step 'Artifact MLflow'
docker compose cp mlflow:/mlartifacts (Join-Path $work 'mlartifacts') 2>&1 | Out-Null; if ($LASTEXITCODE -ne 0) { throw "docker compose cp lỗi" }

$commit = (git rev-parse --short HEAD 2>$null)
$counts = docker compose exec -T db psql -U fallguard -d fallguard -tAc "select 'users=' || (select count(*) from users) || ' cameras=' || (select count(*) from cameras) || ' alerts=' || (select count(*) from alerts) || ' retrain_jobs=' || (select count(*) from retrain_jobs)"
@(
    "FallGuard backup $ts",
    "commit: $commit",
    "data: $counts",
    'Khôi phục: khoiphuc.bat <file zip>  (hoặc không tham số = bản mới nhất)'
) | Set-Content -Encoding UTF8 (Join-Path $work 'info.txt')

Step 'Nén zip'
$zip = Join-Path $backups "fallguard_backup_$ts.zip"
Compress-Archive -Path (Join-Path $work '*') -DestinationPath $zip -CompressionLevel Optimal
Remove-Item -Recurse -Force $work

Get-ChildItem $backups -Filter 'fallguard_backup_*.zip' | Sort-Object Name -Descending | Select-Object -Skip 10 | Remove-Item -Force
$mb = [math]::Round((Get-Item $zip).Length / 1MB, 2)
Write-Host ''
Write-Host "Đã sao lưu: $zip ($mb MB)" -ForegroundColor Green
Write-Host "  $counts"
