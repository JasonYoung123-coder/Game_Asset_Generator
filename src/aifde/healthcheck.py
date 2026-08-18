from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

from aifde.config import load_config
from aifde.layout import required_runtime_dirs


def check_environment() -> dict:
    cfg = load_config()
    missing_dirs = [str(path) for path in required_runtime_dirs(cfg) if not path.exists()]
    comfy_py = cfg.comfyui_env_python
    orch_py = cfg.orchestrator_env_python
    gpu = {"ok": False, "detail": "ComfyUI Python 不存在"}
    if comfy_py.exists():
        completed = subprocess.run(
            [
                str(comfy_py),
                "-c",
                "import torch; print(torch.__version__); print(torch.cuda.is_available()); print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'cpu')",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        lines = [line.strip() for line in completed.stdout.splitlines() if line.strip()]
        gpu = {
            "ok": completed.returncode == 0 and len(lines) >= 2 and lines[1].lower() == "true",
            "detail": completed.stdout.strip() or completed.stderr.strip(),
        }
    usage = shutil.disk_usage(cfg.runtime_root if cfg.runtime_root.exists() else cfg.project_root)
    used_pct = round((usage.used / usage.total) * 100, 1)
    report = {
        "ok": not missing_dirs and orch_py.exists() and gpu["ok"],
        "missing_dirs": missing_dirs,
        "orchestrator_python": str(orch_py),
        "orchestrator_python_exists": orch_py.exists(),
        "comfyui_python": str(comfy_py),
        "comfyui_python_exists": comfy_py.exists(),
        "comfyui_core_exists": (cfg.comfyui_core / "main.py").exists(),
        "gpu": gpu,
        "runtime_disk_used_pct": used_pct,
        "runtime_disk_warn": used_pct >= cfg.disk.runtime_warn_pct,
    }
    return report


def main() -> int:
    report = check_environment()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
