#Requires -Version 5.1
$ErrorActionPreference = "Stop"
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$ComfyPy = Join-Path $ProjectRoot "AIAssetRuntime\Environments\ComfyUI\Scripts\python.exe"
if (-not (Test-Path $ComfyPy)) {
    throw "ComfyUI python not found: $ComfyPy"
}
$env:HF_ENDPOINT = "https://hf-mirror.com"
$env:HF_HUB_ENABLE_HF_TRANSFER = "0"
$env:PYTHONPATH = Join-Path $ProjectRoot "src"
Write-Host "==> Install captioning extras"
uv pip install --python $ComfyPy timm einops
Write-Host "==> Run Florence-2 auto caption"
& $ComfyPy -m aifde.annotate
if ($LASTEXITCODE -ne 0) { throw "annotate failed: $LASTEXITCODE" }
