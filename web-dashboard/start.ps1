# 云岚环境监控中枢 - 启动脚本
# 用法：powershell -ExecutionPolicy Bypass -File .\start.ps1
# 可选：-Port 8000  -BindHost 127.0.0.1  -Reload
[CmdletBinding()]
param(
    [int]$Port = 0,
    [string]$BindHost = "",
    [switch]$Reload,
    [switch]$Desktop
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "未找到 .env，已从 .env.example 创建（模拟模式）。" -ForegroundColor Yellow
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

$shownHost = switch ($BindHost) {
    "0.0.0.0" { "127.0.0.1" }
    "::"      { "[::1]" }
    default   { if ($BindHost.Contains(":")) { "[$BindHost]" } else { $BindHost } }
}
$url = "http://${shownHost}:$Port/"
$healthUrl = $url + "api/health"
if ($Desktop) {
    $health = try { Invoke-RestMethod $healthUrl -TimeoutSec 1 } catch { $null }
    if ($health.ok -and $health.service -eq "env-dashboard") {
        Start-Process $url
        return
    }
}

$pythonPaths = @(".venv\Scripts\python.exe", ".venv\bin\python.exe")
$venvPython = $pythonPaths | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($Desktop -and (-not $venvPython -or -not (Test-Path "frontend\dist\index.html"))) {
    & "$root\setup.ps1"
    $venvPython = $pythonPaths | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $venvPython) { throw "未找到 .venv。请先运行 .\setup.ps1。" }
if (-not (Test-Path "frontend\dist\index.html")) {
    Write-Warning "前端尚未构建，请运行 .\setup.ps1。"
}

Write-Host "启动：$url" -ForegroundColor Cyan
Write-Host "按 Ctrl+C 停止。"
$browserJob = if ($Desktop) {
    Start-Job -ArgumentList $url, $healthUrl -ScriptBlock {
        param($page, $healthEndpoint)
        for ($attempt = 0; $attempt -lt 40; $attempt++) {
            $health = try { Invoke-RestMethod $healthEndpoint -TimeoutSec 1 } catch { $null }
            if ($health.ok -and $health.service -eq "env-dashboard") {
                Start-Process $page
                return
            }
            Start-Sleep -Milliseconds 250
        }
    }
}
try {
    & $venvPython @arguments
    exit $LASTEXITCODE
} finally {
    if ($browserJob) { Remove-Job $browserJob -Force }
}
