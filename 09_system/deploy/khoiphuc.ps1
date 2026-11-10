# Khôi phục FallGuard (bản Docker) từ file zip do saoluu.ps1 tạo. GHI ĐÈ dữ liệu hiện tại.
# Dùng: khoiphuc.bat [đường dẫn zip]   (không tham số = bản sao lưu mới nhất)
param([string]$Zip = '', [switch]$Yes)
# lệnh docker ghi tiến độ ra stderr → không coi là lỗi, tự kiểm tra mã thoát
$ErrorActionPreference = 'Continue'
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root
$backups = Join-Path $root 'backups'
if (-not $Zip) {
    $latest = Get-ChildItem $backups -Filter 'fallguard_backup_*.zip' -ErrorAction SilentlyContinue | Sort-Object Name -Descending | Select-Object -First 1
    if (-not $latest) { Write-Host "Không có bản sao lưu nào trong $backups" -ForegroundColor Yellow; exit 1 }
    $Zip = $latest.FullName
}
if (-not (Test-Path $Zip)) { Write-Host "Không thấy file $Zip" -ForegroundColor Yellow; exit 1 }
if ((docker compose ps --status running --services 2>$null) -notcontains 'db') {
    Write-Host 'PostgreSQL (db) chưa chạy. Chạy chay_online.bat trước.' -ForegroundColor Yellow; exit 1
}
Write-Host "Khôi phục từ: $Zip"
Write-Host 'Dữ liệu hiện tại (tài khoản, camera, cảnh báo, MLflow...) sẽ bị THAY bằng bản sao lưu.' -ForegroundColor Yellow
if (-not $Yes) {
    $ans = Read-Host 'Gõ CO để tiếp tục'
    if ($ans -ne 'CO') { Write-Host 'Đã hủy.'; exit 0 }
}

$tmp = Join-Path ([IO.Path]::GetTempPath()) ("fg_restore_" + [guid]::NewGuid().ToString('N'))
Expand-Archive -Path $Zip -DestinationPath $tmp
try {
    Write-Host '  - Dừng API và MLflow'
    docker compose stop api mlflow | Out-Null
    foreach ($db in 'fallguard', 'mlflow') {
        $f = Join-Path $tmp "$db.dump"
        if (-not (Test-Path $f)) { continue }
        Write-Host "  - Khôi phục CSDL $db"
        docker compose cp $f "db:/tmp/$db.dump" 2>&1 | Out-Null; if ($LASTEXITCODE -ne 0) { throw "docker compose cp lỗi" }
        docker compose exec -T db sh -c "pg_restore -U fallguard -d $db --clean --if-exists --no-owner /tmp/$db.dump; rm -f /tmp/$db.dump"
    }
    if (Test-Path (Join-Path $tmp 'media')) {
        Write-Host '  - Khôi phục file media'
        docker compose cp (Join-Path $tmp 'media\.') api:/data/media 2>&1 | Out-Null; if ($LASTEXITCODE -ne 0) { throw "docker compose cp lỗi" }
    }
    if (Test-Path (Join-Path $tmp 'mlartifacts')) {
        Write-Host '  - Khôi phục artifact MLflow'
        docker compose cp (Join-Path $tmp 'mlartifacts\.') mlflow:/mlartifacts 2>&1 | Out-Null; if ($LASTEXITCODE -ne 0) { throw "docker compose cp lỗi" }
    }
} finally {
    Write-Host '  - Khởi động lại API và MLflow'
    docker compose start mlflow api | Out-Null
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}
Write-Host 'Đã khôi phục xong.' -ForegroundColor Green
