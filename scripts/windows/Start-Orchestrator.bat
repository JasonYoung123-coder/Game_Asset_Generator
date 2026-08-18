@echo off
setlocal
set PROJECT=E:\AI_FDE
set RUNTIME=%PROJECT%\AIAssetRuntime
set PY=%RUNTIME%\Environments\IconOrchestrator\Scripts\python.exe

if not exist "%PY%" (
  echo [ERROR] Orchestrator venv not found: %PY%
  echo Run scripts\windows\Install-LocalEnv.ps1 first.
  exit /b 1
)

cd /d "%PROJECT%"
echo Starting Icon Orchestrator on 127.0.0.1:8088
"%PY%" -m uvicorn aifde.main:app --host 127.0.0.1 --port 8088
