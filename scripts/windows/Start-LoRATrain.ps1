#Requires -Version 5.1
$ErrorActionPreference = "Stop"
$env:UV_LINK_MODE = "copy"
$env:HF_ENDPOINT = "https://hf-mirror.com"
$env:HUGGINGFACE_HUB_CACHE = "E:\AI_FDE\AIAssetRuntime\Cache\HuggingFace"

$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Runtime = Join-Path $ProjectRoot "AIAssetRuntime"
$TrainEnv = Join-Path $Runtime "Environments\LoRATrain"
$ScriptsDir = Join-Path $Runtime "Apps\sd-scripts"
$TrainPy = Join-Path $TrainEnv "Scripts\python.exe"
$Config = Join-Path $ProjectRoot "configs\training\project_style_lora.toml"
$OutDir = "E:\AIAssetVault\ModelRegistry\SDXL\LoRA\project_a\icons_books_v0.1_exp"
$LogDir = "E:\AIAssetVault\Reports\Training\icons_books_v0.1_exp"
$LogFile = Join-Path $LogDir "train.log"

New-Item -ItemType Directory -Force -Path $OutDir, $LogDir, $env:HUGGINGFACE_HUB_CACHE | Out-Null

function Clone-SdScripts {
    param([string]$Dest)
    $urls = @(
        "https://ghfast.top/https://github.com/kohya-ss/sd-scripts.git",
        "https://hub.gitmirror.com/https://github.com/kohya-ss/sd-scripts.git",
        "https://kkgithub.com/kohya-ss/sd-scripts.git",
        "https://github.com/kohya-ss/sd-scripts.git"
    )
    foreach ($url in $urls) {
        Write-Host "==> Clone sd-scripts from $url"
        if (Test-Path $Dest) { Remove-Item $Dest -Recurse -Force }
        git clone --depth 1 --branch main $url $Dest
        if ($LASTEXITCODE -eq 0 -and (Test-Path (Join-Path $Dest "sdxl_train_network.py"))) {
            return
        }
    }
    throw "Failed to clone kohya-ss/sd-scripts from all mirrors."
}

if (-not (Test-Path $TrainPy)) {
    Write-Host "==> Create LoRATrain venv"
    uv python install 3.12 | Out-Host
    uv venv $TrainEnv --python 3.12
}

if (-not (Test-Path (Join-Path $ScriptsDir "sdxl_train_network.py"))) {
    Clone-SdScripts -Dest $ScriptsDir
}

Write-Host "==> Install training deps"
uv pip install --python $TrainPy torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu130
Push-Location $ScriptsDir
try {
    uv pip install --python $TrainPy -r requirements.txt --extra-index-url https://download.pytorch.org/whl/cu130
}
finally {
    Pop-Location
}

$clipL = Join-Path $Runtime "Cache\HuggingFace\tokenizers\openai_clip-vit-large-patch14\vocab.json"
if (-not (Test-Path $clipL)) {
    throw "CLIP tokenizers missing. Expected $clipL"
}

$comfy = Get-NetTCPConnection -LocalPort 8188 -State Listen -ErrorAction SilentlyContinue
if ($comfy) {
    Write-Host "==> Stop ComfyUI (pid $($comfy[0].OwningProcess)) to free VRAM"
    Stop-Process -Id $comfy[0].OwningProcess -Force
    Start-Sleep -Seconds 3
}

Write-Host "==> Start SDXL LoRA training"
Write-Host "Log: $LogFile"
Set-Location $ScriptsDir
& $TrainPy sdxl_train_network.py --config_file $Config 2>&1 | Tee-Object -FilePath $LogFile
if ($LASTEXITCODE -ne 0) { throw "LoRA training failed with exit code $LASTEXITCODE" }
