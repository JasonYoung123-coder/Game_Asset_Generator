#Requires -Version 5.1
$ErrorActionPreference = "Stop"

$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$OrchPy = Join-Path $ProjectRoot "AIAssetRuntime\Environments\IconOrchestrator\Scripts\python.exe"

if (Test-Path $OrchPy) {
    & $OrchPy -m aifde.healthcheck
} else {
    $env:PYTHONPATH = Join-Path $ProjectRoot "src"
    python -m aifde.healthcheck
}
