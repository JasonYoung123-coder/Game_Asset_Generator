#Requires -Version 5.1
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$RuntimeRoot = Join-Path $ProjectRoot "AIAssetRuntime"
$ComfyDir = Join-Path $RuntimeRoot "Apps\ComfyUI\Core"
$ComfyEnv = Join-Path $RuntimeRoot "Environments\ComfyUI"
$OrchEnv = Join-Path $RuntimeRoot "Environments\IconOrchestrator"
$ComfyTag = "v0.16.4"

function Assert-Command($Name) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "Missing command: $Name"
    }
}

Write-Host "==> Check git and uv"
Assert-Command git
Assert-Command uv

Write-Host "==> Create Runtime / Vault directories"
& (Join-Path $PSScriptRoot "New-RuntimeLayout.ps1")

Write-Host "==> Install Python 3.12 via uv"
uv python install 3.12 | Out-Host

Write-Host "==> Create isolated venvs"
if (-not (Test-Path (Join-Path $ComfyEnv "Scripts\python.exe"))) {
    uv venv $ComfyEnv --python 3.12
}
if (-not (Test-Path (Join-Path $OrchEnv "Scripts\python.exe"))) {
    uv venv $OrchEnv --python 3.12
}

$ComfyPy = Join-Path $ComfyEnv "Scripts\python.exe"
$OrchPy = Join-Path $OrchEnv "Scripts\python.exe"

Write-Host "==> Clone ComfyUI $ComfyTag"
if (-not (Test-Path (Join-Path $ComfyDir "main.py"))) {
    New-Item -ItemType Directory -Force -Path (Split-Path $ComfyDir) | Out-Null
    git clone --branch $ComfyTag --depth 1 https://github.com/comfyanonymous/ComfyUI.git $ComfyDir
} else {
    Write-Host "ComfyUI already exists: $ComfyDir"
}

Write-Host "==> Install ComfyUI GPU deps (PyTorch cu130)"
uv pip install --python $ComfyPy torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu130
uv pip install --python $ComfyPy -r (Join-Path $ComfyDir "requirements.txt") --extra-index-url https://download.pytorch.org/whl/cu130

Write-Host "==> Link AIFDE ComfyUI custom nodes"
$nodeSrc = Join-Path $ProjectRoot "comfyui_custom_nodes\aifde_icon"
$nodeDst = Join-Path $ComfyDir "custom_nodes\aifde_icon"
New-Item -ItemType Directory -Force -Path (Join-Path $ComfyDir "custom_nodes") | Out-Null
if (-not (Test-Path $nodeDst)) {
    New-Item -ItemType Junction -Path $nodeDst -Target $nodeSrc | Out-Null
}

Write-Host "==> Install Icon Orchestrator"
uv pip install --python $OrchPy -e $ProjectRoot
uv pip install --python $OrchPy pytest pytest-asyncio

Write-Host "==> Write install pin"
$stamp = Get-Date -Format o
$pin = "comfyui_tag=$ComfyTag`ntorch_index=https://download.pytorch.org/whl/cu130`ninstalled_at=$stamp`n"
Set-Content -Path (Join-Path $RuntimeRoot "Environments\install-pin.txt") -Value $pin -Encoding UTF8

Write-Host "==> Run pytest"
Push-Location $ProjectRoot
& $OrchPy -m pytest tests
$testExit = $LASTEXITCODE
Pop-Location
if ($testExit -ne 0) {
    throw "pytest failed, exit code $testExit"
}

Write-Host "==> Health check"
$env:PYTHONPATH = Join-Path $ProjectRoot "src"
& $OrchPy -m aifde.healthcheck
Write-Host "Install finished."
Write-Host "1. Put approved SDXL weights into E:\AI_FDE\AIAssetRuntime\ModelsHot\ComfyUI\Checkpoints"
Write-Host "2. Run scripts\windows\Start-ComfyUI.bat"
Write-Host "3. Run scripts\windows\Start-Orchestrator.bat"
Write-Host "4. Open http://127.0.0.1:8088/docs"
