@echo off
setlocal
set PROJECT=E:\AI_FDE
set RUNTIME=%PROJECT%\AIAssetRuntime
set PY=%RUNTIME%\Environments\ComfyUI\Scripts\python.exe
set CORE=%RUNTIME%\Apps\ComfyUI\Core

if not exist "%PY%" (
  echo [ERROR] ComfyUI venv not found: %PY%
  echo Run scripts\windows\Install-LocalEnv.ps1 first.
  exit /b 1
)
if not exist "%CORE%\main.py" (
  echo [ERROR] ComfyUI not found: %CORE%\main.py
  exit /b 1
)

set PYTHONPATH=%PROJECT%\src;%PYTHONPATH%
if not exist "%CORE%\custom_nodes\aifde_icon" (
  powershell -NoProfile -Command "New-Item -ItemType Junction -Path '%CORE%\custom_nodes\aifde_icon' -Target '%PROJECT%\comfyui_custom_nodes\aifde_icon' | Out-Null"
)

cd /d "%CORE%"
echo Starting ComfyUI on 127.0.0.1:8188
"%PY%" main.py --listen 127.0.0.1 --port 8188 --extra-model-paths-config "%PROJECT%\configs\comfyui.extra_model_paths.yaml"
