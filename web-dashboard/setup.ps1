# 云岚环境监控中枢 - 首次安装脚本
# 用法：powershell -ExecutionPolicy Bypass -File .\setup.ps1
# 可选：-PythonExe "C:\Path\python.exe"  -WithDev
[CmdletBinding()]
param(
    [string]$PythonExe = "",
    [switch]$WithDev
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

function Resolve-Python {
    if ($PythonExe) {
        if (-not (Test-Path $PythonExe)) { throw "找不到指定的 Python：$PythonExe" }
        return (Resolve-Path $PythonExe).Path
    }

    # 优先使用 Windows 原生 CPython。MSYS/Cygwin 的 python 没有匹配的 pydantic-core wheel。
    foreach ($dir in @("Python314", "Python313", "Python312", "Python311", "Python310", "Python39")) {
        $candidate = Join-Path $env:LOCALAPPDATA "Programs\Python\$dir\python.exe"
        if (Test-Path $candidate) { return $candidate }
    }

    $command = Get-Command python -ErrorAction SilentlyContinue
    if ($command -and $command.Source -notmatch "msys64|mingw64|cygwin") {
        return $command.Source
    }

    throw "未找到 Windows 原生 Python。请安装 Python 3.10+（或 3.9），或显式传入 -PythonExe。不要使用 C:\msys64 下的 python。"
}

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "已创建 .env（默认模拟模式）。真实设备请编辑 .env 后设置 MOCK_MODE=false。" -ForegroundColor Yellow
}

$python = Resolve-Python
Write-Host "使用 Python：$python"
& $python --version

if (-not (Test-Path ".venv\Scripts\python.exe") -and -not (Test-Path ".venv\bin\python.exe")) {
    Write-Host "创建虚拟环境 .venv ..."
    & $python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "创建 Python 虚拟环境失败" }
}

$venvPython = if (Test-Path ".venv\Scripts\python.exe") {
    (Resolve-Path ".venv\Scripts\python.exe").Path
} else {
    (Resolve-Path ".venv\bin\python.exe").Path
}

Write-Host "安装后端依赖 ..."
& $venvPython -m pip install --upgrade pip
& $venvPython -m pip install -r "backend\requirements.txt"
if ($LASTEXITCODE -ne 0) { throw "安装后端依赖失败" }
if ($WithDev) {
    Write-Host "安装测试依赖（pytest / playwright）..."
    & $venvPython -m pip install -r "backend\requirements-dev.txt"
}

if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    throw "未找到 npm。请先安装 Node.js 20+。"
}

Write-Host "安装并构建前端 ..."
Push-Location "frontend"
try {
    npm install
    if ($LASTEXITCODE -ne 0) { throw "npm install 失败" }
    npm run build
    if ($LASTEXITCODE -ne 0) { throw "npm run build 失败" }
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "安装完成。" -ForegroundColor Green
Write-Host "启动：powershell -ExecutionPolicy Bypass -File .\start.ps1"
Write-Host "访问：http://127.0.0.1:8000/"
