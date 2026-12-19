# Ovanllama Windows setup
# Usage: powershell -ExecutionPolicy Bypass -File .\setup.ps1

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host ""
Write-Host "  Ovanllama setup" -ForegroundColor Green
Write-Host "  Local LLM workstation (Ollama + Qwen)" -ForegroundColor DarkGray
Write-Host ""

function Test-Command($Name) {
    return [bool](Get-Command $Name -ErrorAction SilentlyContinue)
}

# --- Python ---
$python = $null
if (Test-Command "py") { $python = "py" }
elseif (Test-Command "python") { $python = "python" }

if (-not $python) {
    Write-Host "Python was not found." -ForegroundColor Yellow
    Write-Host "Install Python 3.11+ from https://www.python.org/downloads/"
    Write-Host "Enable 'Add python.exe to PATH' during installation."
    Write-Host ""
    $open = Read-Host "Open the Python download page? (Y/n)"
    if ($open -notmatch '^[nN]') {
        Start-Process "https://www.python.org/downloads/"
    }
    exit 1
}

$ver = & $python --version 2>&1
Write-Host "Using $ver"

# --- Ollama ---
$ollamaOk = $false
if (Test-Command "ollama") {
    $ollamaOk = $true
    Write-Host "Ollama is installed."
} else {
    Write-Host "Ollama not found - installing via winget..." -ForegroundColor Yellow
    if (Test-Command "winget") {
        try {
            winget install --id Ollama.Ollama -e --accept-package-agreements --accept-source-agreements
            $machinePath = [System.Environment]::GetEnvironmentVariable("Path", "Machine")
            $userPath = [System.Environment]::GetEnvironmentVariable("Path", "User")
            $env:Path = "$machinePath;$userPath"
            if (Test-Command "ollama") { $ollamaOk = $true }
        } catch {
            Write-Host "winget install failed: $_" -ForegroundColor Red
        }
    }

    if (-not $ollamaOk) {
        Write-Host ""
        Write-Host "Install Ollama manually, then re-run this script:" -ForegroundColor Yellow
        Write-Host "  https://ollama.com/download"
        Start-Process "https://ollama.com/download"
        exit 1
    }
}

Write-Host "Starting Ollama if needed..."
try {
    Start-Process "ollama" -ArgumentList "serve" -WindowStyle Hidden -ErrorAction SilentlyContinue | Out-Null
} catch {}
Start-Sleep -Seconds 2

# --- venv + deps ---
if (-not (Test-Path ".venv")) {
    Write-Host "Creating Python virtual environment..."
    & $python -m venv .venv
}

$pythonExe = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $pythonExe)) {
    Write-Host "Virtual environment looks broken. Recreating..." -ForegroundColor Yellow
    Remove-Item -Recurse -Force ".venv"
    & $python -m venv .venv
    $pythonExe = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
}

Write-Host "Installing Python packages..."
& $pythonExe -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed" }
& $pythonExe -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example."
}

# --- Hardware + model ---
Write-Host ""
Write-Host "Select hardware profile:" -ForegroundColor Cyan
Write-Host "  1) cpu       - CPU / limited GPU"
Write-Host "  2) light     - 8-16 GB RAM laptop"
Write-Host "  3) balanced  - standard PC / GPU  [default]"
Write-Host "  4) heavy     - high-end GPU"
$hwChoice = Read-Host "Choice (1/2/3/4)"
$profile = "balanced"
switch ($hwChoice) {
    "1" { $profile = "cpu" }
    "2" { $profile = "light" }
    "4" { $profile = "heavy" }
    default { $profile = "balanced" }
}

Write-Host ""
Write-Host "Primary use case:" -ForegroundColor Cyan
Write-Host "  1) Coding + agents (Qwen Coder)  [default]"
Write-Host "  2) General chat"
Write-Host "  3) Skip model download"
$useChoice = Read-Host "Choice (1/2/3)"

$model = $null
if ($useChoice -ne "3") {
    $coding = $useChoice -ne "2"
    switch ($profile) {
        "cpu" {
            $model = if ($coding) { "qwen2.5-coder:1.5b" } else { "qwen2.5:1.5b" }
        }
        "light" {
            $model = if ($coding) { "qwen2.5-coder:3b" } else { "qwen2.5:3b" }
        }
        "heavy" {
            $model = if ($coding) { "qwen2.5-coder:7b" } else { "qwen2.5:14b" }
        }
        default {
            $model = if ($coding) { "qwen2.5-coder:7b" } else { "qwen2.5:7b" }
        }
    }
}

$envText = Get-Content ".env" -Raw
if ($null -eq $envText) { $envText = "" }
if ($envText -match "HARDWARE_PROFILE=") {
    $envText = $envText -replace "HARDWARE_PROFILE=.*", "HARDWARE_PROFILE=$profile"
} else {
    $envText = $envText.TrimEnd() + "`r`nHARDWARE_PROFILE=$profile`r`n"
}
if ($model) {
    if ($envText -match "DEFAULT_MODEL=") {
        $envText = $envText -replace "DEFAULT_MODEL=.*", "DEFAULT_MODEL=$model"
    } else {
        $envText = $envText.TrimEnd() + "`r`nDEFAULT_MODEL=$model`r`n"
    }
}
Set-Content -Path ".env" -Value $envText -NoNewline -Encoding utf8
Write-Host "Hardware profile: $profile"
Write-Host "The in-app wizard can probe the GPU and create named profiles after launch."

if ($model) {
    Write-Host "Pulling $model..." -ForegroundColor Cyan
    if ($profile -eq "cpu" -or $profile -eq "light") {
        Write-Host "Small models are intended for CPU inference." -ForegroundColor DarkGray
    }
    ollama pull $model
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Model pull failed. You can retry later from the UI or with:" -ForegroundColor Yellow
        Write-Host "  ollama pull $model"
    }
}

Write-Host ""
Write-Host "Setup complete." -ForegroundColor Green
Write-Host "Start with:  powershell -ExecutionPolicy Bypass -File .\start.ps1"
Write-Host "Or double-click start.bat"
Write-Host "UI: http://127.0.0.1:7860"
Write-Host ""
$launch = Read-Host "Start Ovanllama now? (Y/n)"
if ($launch -notmatch '^[nN]') {
    & "$PSScriptRoot\start.ps1"
}
