@echo off
setlocal
set SCRIPT_DIR=%~dp0
start "AI_FDE ComfyUI" cmd /k "%SCRIPT_DIR%Start-ComfyUI.bat"
timeout /t 2 /nobreak >nul
start "AI_FDE Orchestrator" cmd /k "%SCRIPT_DIR%Start-Orchestrator.bat"
echo Started ComfyUI and Orchestrator.
echo ComfyUI:      http://127.0.0.1:8188
echo Orchestrator: http://127.0.0.1:8088/docs
