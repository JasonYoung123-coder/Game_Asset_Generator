#Requires -Version 5.1
$ErrorActionPreference = "Stop"

$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$RuntimeRoot = Join-Path $ProjectRoot "AIAssetRuntime"
$VaultRoot = "E:\AIAssetVault"

$dirs = @(
    "$RuntimeRoot\Apps\ComfyUI\Core",
    "$RuntimeRoot\Apps\IconOrchestrator",
    "$RuntimeRoot\Environments\ComfyUI",
    "$RuntimeRoot\Environments\IconOrchestrator",
    "$RuntimeRoot\ModelsHot\ComfyUI\Checkpoints",
    "$RuntimeRoot\ModelsHot\ComfyUI\LoRA",
    "$RuntimeRoot\ModelsHot\ComfyUI\ControlNet",
    "$RuntimeRoot\ModelsHot\ComfyUI\IPAdapter",
    "$RuntimeRoot\ModelsHot\ComfyUI\VAE",
    "$RuntimeRoot\ModelsHot\ComfyUI\clip_vision",
    "$RuntimeRoot\ModelsHot\ComfyUI\upscale_models",
    "$RuntimeRoot\ModelsHot\ComfyUI\embeddings",
    "$RuntimeRoot\JobsActive\2D\Icons",
    "$RuntimeRoot\Cache",
    "$RuntimeRoot\Logs",
    "$RuntimeRoot\Data",
    "$RuntimeRoot\Scripts\2DIcons",
    "$VaultRoot\References\2D\Icons",
    "$VaultRoot\Datasets\Training\2D\Icons",
    "$VaultRoot\Datasets\Validation\2D\Icons",
    "$VaultRoot\Datasets\Benchmark\2D\Icons",
    "$VaultRoot\ModelRegistry\SDXL\LoRA",
    "$VaultRoot\ApprovedAssets\Icons",
    "$VaultRoot\CompletedJobs\2D\Icons",
    "$VaultRoot\Reports\Training",
    "$VaultRoot\Reports\Benchmark",
    "$VaultRoot\Reports\Production"
)

foreach ($dir in $dirs) {
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
}

$readme = "$RuntimeRoot\ModelsHot\ComfyUI\README.txt"
if (-not (Test-Path $readme)) {
    @"
Place legally approved SDXL Checkpoint / VAE / LoRA / ControlNet / IP-Adapter into the matching folders.
Filenames must match configs/models.manifest.yaml. Do not use latest.safetensors.
"@ | Set-Content -Path $readme -Encoding UTF8
}

Write-Host "Created $($dirs.Count) Runtime/Vault directories."
