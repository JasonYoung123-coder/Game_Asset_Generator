#Requires -Version 5.1
param(
    [ValidateSet("init", "annotate", "train", "all", "switch", "list")]
    [string]$Action = "list",
    [string]$Style = "",
    [switch]$OverwriteCaptions
)

$ErrorActionPreference = "Stop"
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Runtime = Join-Path $ProjectRoot "AIAssetRuntime"
$ComfyPy = Join-Path $Runtime "Environments\ComfyUI\Scripts\python.exe"
$TrainPy = Join-Path $Runtime "Environments\LoRATrain\Scripts\python.exe"
$ScriptsDir = Join-Path $Runtime "Apps\sd-scripts"
$env:PYTHONPATH = Join-Path $ProjectRoot "src"
$env:HF_ENDPOINT = "https://hf-mirror.com"
$env:UV_LINK_MODE = "copy"

function Invoke-StylePack([string]$Py, [string[]]$PackArgs) {
    & $Py -m aifde.stylepack @PackArgs
    if ($LASTEXITCODE -ne 0) { throw "stylepack failed: $PackArgs" }
}

if ($Action -eq "list") {
    Invoke-StylePack $ComfyPy @("list")
    exit 0
}
if (-not $Style) {
    throw "除 list 外都需要 -Style，例如 -Style 天赋书 或 -Style 武器"
}

switch ($Action) {
    "init" {
        Invoke-StylePack $ComfyPy @("init", "--style", $Style)
        Write-Host "把参考 PNG 放进: $ProjectRoot\训练用素材\$Style"
    }
    "annotate" {
        $ann = @("annotate", "--style", $Style)
        if ($OverwriteCaptions) { $ann += "--overwrite-captions" }
        Invoke-StylePack $ComfyPy $ann
        Write-Host "可直接改 $ProjectRoot\训练用素材\$Style\*.txt 后再 train"
    }
    "train" {
        if (-not (Test-Path $TrainPy)) { throw "LoRA 训练环境不存在，先跑过一次 Start-LoRATrain.ps1 或 Install-LocalEnv.ps1" }
        if (-not (Test-Path (Join-Path $ScriptsDir "sdxl_train_network.py"))) {
            throw "sd-scripts 不存在: $ScriptsDir"
        }
        $comfy = Get-NetTCPConnection -LocalPort 8188 -State Listen -ErrorAction SilentlyContinue
        if ($comfy) {
            Write-Host "==> Stop ComfyUI (pid $($comfy[0].OwningProcess)) to free VRAM"
            Stop-Process -Id $comfy[0].OwningProcess -Force
            Start-Sleep -Seconds 3
        }
        $prepare = & $TrainPy -m aifde.stylepack train --style $Style | Tee-Object -Variable packOut
        if ($LASTEXITCODE -ne 0) { throw "prepare train failed" }
        $tomlLine = ($packOut | Select-String -Pattern "^TRAIN_TOML=").ToString()
        if (-not $tomlLine) { throw "stylepack 没有输出 TRAIN_TOML" }
        $toml = $tomlLine.Substring("TRAIN_TOML=".Length)
        Write-Host "==> Train $Style"
        Set-Location $ScriptsDir
        & $TrainPy sdxl_train_network.py --config_file $toml
        if ($LASTEXITCODE -ne 0) { throw "LoRA training failed" }
        $env:PYTHONPATH = Join-Path $ProjectRoot "src"
        & $TrainPy -c "from pathlib import Path; from aifde.stylepack import publish_lora; print(publish_lora(Path(r'$ProjectRoot'), r'$Style'))"
        if ($LASTEXITCODE -ne 0) { throw "publish lora failed" }
        Write-Host "==> 训练完成。切换到该风格出图："
        Write-Host "    .\Run-StylePack.ps1 -Style $Style -Action switch"
    }
    "all" {
        & $PSCommandPath -Style $Style -Action annotate -OverwriteCaptions:$OverwriteCaptions
        & $PSCommandPath -Style $Style -Action train
    }
    "switch" {
        Invoke-StylePack $ComfyPy @("switch", "--style", $Style)
        Write-Host "重新把 workflows\00_SDXL_Icon_T2I_入门.json 拖进 ComfyUI 即可，不必重新训练。"
    }
}
