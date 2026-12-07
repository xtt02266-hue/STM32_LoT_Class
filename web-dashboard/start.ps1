# 云岚环境监控中枢 - 启动脚本
# 用法：powershell -ExecutionPolicy Bypass -File .\start.ps1
# 可选：-Port 8000  -BindHost 127.0.0.1  -Reload
[CmdletBinding()]
param(
    [int]$Port = 0,
    [string]$BindHost = "",
    [string]$HotspotName = "",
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

function Get-HotspotIPv4([string]$Name) {
    $profiles = [Windows.Networking.Connectivity.NetworkInformation,Windows.Networking.Connectivity,ContentType=WindowsRuntime]::GetConnectionProfiles()
    foreach ($profile in $profiles) {
        if (-not $profile.IsWlanConnectionProfile -or $profile.WlanConnectionProfileDetails.GetConnectedSsid() -cne $Name) { continue }
        $adapter = [Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces() | Where-Object {
            $_.OperationalStatus -eq 'Up' -and [guid]$_.Id -eq $profile.NetworkAdapter.NetworkAdapterId
        } | Select-Object -First 1
        if ($adapter) {
            $address = $adapter.GetIPProperties().UnicastAddresses | Where-Object {
                $_.Address.AddressFamily -eq 'InterNetwork' -and $_.Address.IPAddressToString -notlike '169.254.*'
            } | Select-Object -First 1
            if ($address) { return $address.Address.IPAddressToString }
        }
    }
}

if ($HotspotName -and -not $BindHost) {
    try { $BindHost = Get-HotspotIPv4 $HotspotName }
    catch { Write-Warning "无法读取 Wi-Fi 网络信息：$_" }
    if ($BindHost) {
        Write-Host "已连接热点 $HotspotName，电脑和手机共用 http://${BindHost}:$Port/" -ForegroundColor Cyan
    } else {
        $BindHost = '127.0.0.1'
        Write-Host "未检测到热点 $HotspotName 的 IPv4 地址，使用本机模式。"
    }
} elseif (-not $BindHost) {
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
$miniConfig = Join-Path $root '..\miniprogram\src\config.js'
if ($HotspotName -and (Test-Path -LiteralPath $miniConfig)) {
    $content = [IO.File]::ReadAllText($miniConfig)
    $pattern = "(?m)^(\s*apiBase:\s*)'[^'\r\n]*'"
    if ($content -notmatch $pattern) { throw "无法识别小程序配置中的 apiBase：$miniConfig" }
    $apiBase = ([uri]$url).GetLeftPart([UriPartial]::Authority)
    $updated = [regex]::Replace($content, $pattern, ('${1}' + "'$apiBase'"))
    if ($updated -cne $content) {
        [IO.File]::WriteAllText($miniConfig, $updated, (New-Object Text.UTF8Encoding($false)))
        Write-Host "小程序地址已更新为 $apiBase，请重新编译；手机请重新预览。"
    }
}

$openDashboard = {
    param($page, $attempts)
    for ($attempt = 0; $attempt -lt $attempts; $attempt++) {
        $json = curl.exe --noproxy '*' --silent --fail --max-time 1 "${page}api/health"
        $health = try { $json | ConvertFrom-Json } catch { $null }
        if ($health.ok -and $health.service -eq "env-dashboard") {
            Start-Process $page
            return $true
        }
        if ($attempt + 1 -lt $attempts) { Start-Sleep -Milliseconds 250 }
    }
    return $false
}
if ($Desktop -and (& $openDashboard $url 1)) { return }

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
    Start-Job -ArgumentList $url, 40 -ScriptBlock $openDashboard
}
try {
    & $venvPython @arguments
    exit $LASTEXITCODE
} finally {
    if ($browserJob) { Remove-Job $browserJob -Force }
}
