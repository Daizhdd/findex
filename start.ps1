param(
    [switch]$PrepareOnly,
    [switch]$Rebuild
)

$ErrorActionPreference = "Stop"
$BackendDir = Join-Path $PSScriptRoot "backend"
$FrontendDir = Join-Path $PSScriptRoot "frontend"
$Venv = Join-Path $BackendDir ".venv"
$Requirements = Join-Path $BackendDir "requirements.txt"
if ($env:OS -eq "Windows_NT") {
    $PythonExe = Join-Path $Venv "Scripts/python.exe"
    $NpmExe = "npm.cmd"
} else {
    $PythonExe = Join-Path $Venv "bin/python"
    $NpmExe = "npm"
}

# Windows PowerShell 5.1 does not turn native failures into terminating errors.
function Invoke-Checked([string]$Program, [string[]]$Arguments) {
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "[Findex] $Program $Arguments 失败（退出码 $LASTEXITCODE）"
    }
}

function Test-Stamp([string]$Path, [string]$Expected) {
    return (-not $Rebuild) -and (Test-Path -LiteralPath $Path -PathType Leaf) -and
        ((Get-Content -LiteralPath $Path -Raw) -ceq $Expected)
}

function Get-Fingerprint([System.IO.FileInfo[]]$Files) {
    # Include names as well as bytes so moves and deletions invalidate the build.
    $Lines = foreach ($File in ($Files | Sort-Object FullName)) {
        $Relative = $File.FullName.Substring($FrontendDir.Length + 1)
        $Hash = (Get-FileHash -LiteralPath $File.FullName -Algorithm SHA256).Hash
        "$Relative $Hash"
    }
    return $Lines -join "`n"
}

if (-not (Test-Path -LiteralPath $PythonExe -PathType Leaf)) {
    Write-Host "[Findex] 正在创建 Python 虚拟环境..." -ForegroundColor Yellow
    Invoke-Checked "python" @("-m", "venv", $Venv)
}
$PipStamp = Join-Path $Venv ".findex-pip"
$RequirementsHash = (Get-FileHash -LiteralPath $Requirements -Algorithm SHA256).Hash
if (-not (Test-Stamp $PipStamp $RequirementsHash)) {
    Set-Content -LiteralPath $PipStamp -Value "incomplete"
    Invoke-Checked $PythonExe @("-m", "pip", "install", "-r", $Requirements)
    Invoke-Checked $PythonExe @("-m", "pip", "check")
    Set-Content -LiteralPath $PipStamp -Value $RequirementsHash -NoNewline
}

Push-Location -LiteralPath $FrontendDir
try {
    $NpmInputs = Get-Fingerprint (Get-Item -LiteralPath "package.json", "package-lock.json")
    $Sources = @(
        Get-Item -LiteralPath "index.html", "vite.config.ts", "tsconfig.json"
        Get-ChildItem -LiteralPath "." -File -Force -Filter ".env*"
        Get-ChildItem -LiteralPath "src" -File -Recurse -Force
        if (Test-Path -LiteralPath "public") {
            Get-ChildItem -LiteralPath "public" -File -Recurse -Force
        }
    )
    $Inputs = $NpmInputs + "`n" + (Get-Fingerprint $Sources)
    $BuildStamp = Join-Path $Venv ".findex-frontend"
    $Ready = (Test-Path -LiteralPath "dist/index.html" -PathType Leaf) -and
        (Test-Stamp $BuildStamp ($Inputs + "`n" + (Get-Fingerprint (Get-ChildItem -LiteralPath "dist" -File -Recurse))))
    if (-not $Ready) {
        Set-Content -LiteralPath $BuildStamp -Value "incomplete"
        $NpmStamp = "node_modules/.findex-dependencies"
        if (-not (Test-Stamp $NpmStamp $NpmInputs)) {
            Invoke-Checked $NpmExe @("ci", "--include=dev", "--no-audit", "--no-fund")
            Set-Content -LiteralPath $NpmStamp -Value $NpmInputs -NoNewline -Encoding UTF8
        }
        Write-Host "[Findex] 正在构建前端控制台..." -ForegroundColor Yellow
        Invoke-Checked $NpmExe @("run", "build")
        if (-not (Test-Path -LiteralPath "dist/index.html" -PathType Leaf)) {
            throw "[Findex] 未找到构建产物 dist/index.html"
        }
        $Outputs = Get-Fingerprint (Get-ChildItem -LiteralPath "dist" -File -Recurse)
        Set-Content -LiteralPath $BuildStamp -Value ($Inputs + "`n" + $Outputs) -NoNewline -Encoding UTF8
    }
} finally {
    Pop-Location
}

if ($PrepareOnly) { return }

Write-Host "  拾序 · Findex 正在启动: http://127.0.0.1:8765" -ForegroundColor Green
Write-Host "  (零侵入只读索引 · 按 Ctrl+C 停止服务)" -ForegroundColor DarkGray
Push-Location -LiteralPath $BackendDir
$prevRuntimeUrl = $env:FINDEX_RUNTIME_URL
$env:FINDEX_RUNTIME_URL = "http://127.0.0.1:8765"
try {
    Invoke-Checked $PythonExe @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8765", "--no-proxy-headers")
} finally {
    if ($null -eq $prevRuntimeUrl) {
        Remove-Item Env:FINDEX_RUNTIME_URL -ErrorAction SilentlyContinue
    } else {
        $env:FINDEX_RUNTIME_URL = $prevRuntimeUrl
    }
    Pop-Location
}
