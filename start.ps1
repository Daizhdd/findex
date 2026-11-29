$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $Root "backend"
$FrontendDist = Join-Path $Root "frontend\dist\index.html"
$PythonExe = Join-Path $BackendDir ".venv\Scripts\python.exe"

if (-not (Test-Path $PythonExe)) {
    Write-Host "[Findex] 未检测到 Python 虚拟环境，正在初始化..." -ForegroundColor Yellow
    python -m venv (Join-Path $BackendDir ".venv")
    & $PythonExe -m pip install -r (Join-Path $BackendDir "requirements.txt")
}

if (-not (Test-Path $FrontendDist)) {
    Write-Host "[Findex] 正在构建前端控制台..." -ForegroundColor Yellow
    Push-Location (Join-Path $Root "frontend")
    if (-not (Test-Path "node_modules")) { npm install }
    npm run build
    Pop-Location
}

Write-Host ""
Write-Host "  拾序 · Findex 正在启动: http://127.0.0.1:8765" -ForegroundColor Green
Write-Host "  (零侵入只读索引 · 按 Ctrl+C 停止服务)" -ForegroundColor DarkGray
Write-Host ""

Set-Location $BackendDir
& $PythonExe -m uvicorn app.main:app --host 127.0.0.1 --port 8765
