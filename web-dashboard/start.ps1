# 云岚环境监控中枢 - 启动脚本
# 用法：powershell -ExecutionPolicy Bypass -File .\start.ps1
# 可选：-Port 8000  -BindHost 127.0.0.1  -Reload
[CmdletBinding()]
param(
    [int]$Port = 0,
    [string]$BindHost = "",
    [switch]$Reload
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "未找到 .env，已从 .env.example 创建（模拟模式）。" -ForegroundColor Yellow
}

$venvPython = if (Test-Path ".venv\Scripts\python.exe") {
    (Resolve-Path ".venv\Scripts\python.exe").Path
} elseif (Test-Path ".venv\bin\python.exe") {
    (Resolve-Path ".venv\bin\python.exe").Path
} else {
    throw "未找到 .venv。请先运行 .\setup.ps1。"
}

if (-not (Test-Path "frontend\dist\index.html")) {
    Write-Warning "frontend\dist 不存在，页面会提示先构建前端。请运行：cd frontend; npm install; npm run build"
}

if ($Port -le 0) {
    $line = Get-Content ".env" | Where-Object { $_ -match "^\s*APP_PORT\s*=" } | Select-Object -Last 1
    if ($line) {
        try { $Port = [int](($line -split "=", 2)[1].Trim()) } catch { $Port = 8000 }
    } else {
        $Port = 8000
    }
}

if (-not $BindHost) {
    $line = Get-Content ".env" | Where-Object { $_ -match "^\s*APP_HOST\s*=" } | Select-Object -Last 1
    if ($line) {
        $BindHost = (($line -split "=", 2)[1].Trim())
    } else {
        $BindHost = "127.0.0.1"
    }
}

$arguments = @("-m", "uvicorn", "backend.app.main:app", "--host", $BindHost, "--port", "$Port")
if ($Reload) { $arguments += "--reload" }

$shownHost = if ($BindHost -in @("0.0.0.0", "::")) { "127.0.0.1" } else { $BindHost }
Write-Host "启动：http://${shownHost}:$Port/" -ForegroundColor Cyan
Write-Host "按 Ctrl+C 停止。"
& $venvPython @arguments
