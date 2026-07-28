# Ovanllama Windows launcher
# Usage: powershell -ExecutionPolicy Bypass -File .\start.ps1

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Test-Command($Name) {
    return [bool](Get-Command $Name -ErrorAction SilentlyContinue)
}

Write-Host ""
Write-Host "  Starting Ovanllama..." -ForegroundColor Green
Write-Host ""

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Virtual environment missing. Running setup..." -ForegroundColor Yellow
    & "$PSScriptRoot\setup.ps1"
    exit $LASTEXITCODE
}

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
}

if (Test-Command "ollama") {
    try {
        $null = Invoke-WebRequest -Uri "http://127.0.0.1:11434/api/tags" -UseBasicParsing -TimeoutSec 2
    } catch {
        Write-Host "Ollama is not responding — starting ollama serve..."
        Start-Process "ollama" -ArgumentList "serve" -WindowStyle Hidden -ErrorAction SilentlyContinue | Out-Null
        Start-Sleep -Seconds 2
    }
} else {
    Write-Host "Warning: Ollama not found on PATH. Local models will be unavailable." -ForegroundColor Yellow
    Write-Host "Run setup.ps1 or install from https://ollama.com/download"
}

$port = 7860
if (Test-Path ".env") {
    $match = Select-String -Path ".env" -Pattern "^\s*PORT\s*=\s*(\d+)" | Select-Object -First 1
    if ($match) { $port = [int]$match.Matches[0].Groups[1].Value }
}

$url = "http://127.0.0.1:$port"
Write-Host "UI: $url"
Write-Host "Press Ctrl+C to stop."
Write-Host ""

Start-Job -ScriptBlock {
    param($u)
    Start-Sleep -Seconds 2
    Start-Process $u
} -ArgumentList $url | Out-Null

& ".\.venv\Scripts\python.exe" ".\server.py"
