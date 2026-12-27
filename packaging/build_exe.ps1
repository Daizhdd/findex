param(
    [switch]$SkipFrontendBuild,
    [switch]$SkipDeps,
    [string]$OutputDirectory
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $RepoRoot "backend"
$FrontendDir = Join-Path $RepoRoot "frontend"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
$IconPath = Join-Path $PSScriptRoot "findex.ico"
$DistDir = Join-Path $RepoRoot "dist"
if ($OutputDirectory) {
    $DistDir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
}
$BuildDir = Join-Path $PSScriptRoot "build"

function Invoke-Checked([string]$Program, [string[]]$Arguments) {
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "[Build EXE] $Program failed with exit code $LASTEXITCODE"
    }
}

if (-not (Test-Path -LiteralPath $VenvPython)) {
    throw "未找到后端虚拟环境 $VenvPython，请先运行 .\start.ps1 -PrepareOnly"
}

if (-not $SkipFrontendBuild) {
    Write-Host "[1/4] 构建最新前端控制台..." -ForegroundColor Cyan
    Push-Location -LiteralPath $FrontendDir
    try {
        Invoke-Checked "npm.cmd" @("run", "build")
    } finally {
        Pop-Location
    }
}

if (-not $SkipDeps) {
    Write-Host "[2/4] 安装/核对桌面打包依赖 (PyInstaller + pywebview)..." -ForegroundColor Cyan
    Invoke-Checked $VenvPython @("-m", "pip", "install", "-q", "-r", (Join-Path $PSScriptRoot "requirements-desktop.txt"))
}

Write-Host "[3/4] 生成应用图标..." -ForegroundColor Cyan
Invoke-Checked $VenvPython @((Join-Path $PSScriptRoot "make_icon.py"), $IconPath)

Write-Host "[4/4] 打包单文件独立 Findex.exe..." -ForegroundColor Cyan
$FrontendDist = Join-Path $FrontendDir "dist"
if (-not (Test-Path -LiteralPath (Join-Path $FrontendDist "index.html"))) {
    throw "未找到前端构建产物 $FrontendDist\index.html"
}

$PyInstallerArgs = @(
    "-m", "PyInstaller",
    "--noconfirm",
    "--clean",
    "--onefile",
    "--noconsole",
    "--name", "Findex",
    "--icon", $IconPath,
    "--distpath", $DistDir,
    "--workpath", $BuildDir,
    "--specpath", $BuildDir,
    "--paths", $BackendDir,
    "--add-data", "$FrontendDist;frontend/dist",
    "--collect-all", "webview",
    "--collect-all", "pythonnet",
    "--collect-all", "clr_loader",
    "--collect-submodules", "uvicorn",
    "--collect-submodules", "starlette",
    "--collect-submodules", "fastapi",
    "--collect-submodules", "pydantic",
    "--collect-submodules", "watchdog",
    "--hidden-import", "app.mcp_server",
    "--hidden-import", "app.agent_service",
    "--hidden-import", "app.version_families",
    "--hidden-import", "app.auto_tag_rules",
    "--hidden-import", "app.runtime_state",
    "--exclude-module", "pytest",
    "--exclude-module", "httpx",
    "--exclude-module", "tkinter",
    "--exclude-module", "_pytest",
    (Join-Path $BackendDir "desktop.py")
)

Invoke-Checked $VenvPython $PyInstallerArgs

$ExePath = Join-Path $DistDir "Findex.exe"
if (-not (Test-Path -LiteralPath $ExePath)) {
    throw "打包完成但未找到 $ExePath"
}
$SizeMB = [math]::Round((Get-Item -LiteralPath $ExePath).Length / 1MB, 2)
Write-Host "打包成功: $ExePath ($SizeMB MB)" -ForegroundColor Green
