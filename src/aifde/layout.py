from __future__ import annotations

from pathlib import Path

from aifde.config import AppConfig


def required_runtime_dirs(cfg: AppConfig) -> list[Path]:
    hot = cfg.models_hot
    vault = cfg.vault_root
    return [
        cfg.runtime_root / "Apps" / "ComfyUI" / "Core",
        cfg.runtime_root / "Apps" / "IconOrchestrator",
        cfg.runtime_root / "Environments" / "ComfyUI",
        cfg.runtime_root / "Environments" / "IconOrchestrator",
        hot / "Checkpoints",
        hot / "LoRA",
        hot / "ControlNet",
        hot / "IPAdapter",
        hot / "VAE",
        hot / "clip_vision",
        hot / "upscale_models",
        hot / "embeddings",
        cfg.runtime_root / "JobsActive" / "2D" / "Icons",
        cfg.runtime_root / "Cache",
        cfg.runtime_root / "Logs",
        cfg.runtime_root / "Data",
        cfg.runtime_root / "Scripts" / "2DIcons",
        vault / "References" / "2D" / "Icons",
        vault / "Datasets" / "Training" / "2D" / "Icons",
        vault / "Datasets" / "Validation" / "2D" / "Icons",
        vault / "Datasets" / "Benchmark" / "2D" / "Icons",
        vault / "ModelRegistry" / "SDXL" / "LoRA",
        vault / "ApprovedAssets" / "Icons",
        vault / "CompletedJobs" / "2D" / "Icons",
        vault / "Reports" / "Training",
        vault / "Reports" / "Benchmark",
        vault / "Reports" / "Production",
    ]


def ensure_layout(cfg: AppConfig) -> list[str]:
    created: list[str] = []
    for path in required_runtime_dirs(cfg):
        if not path.exists():
            path.mkdir(parents=True, exist_ok=True)
            created.append(str(path))
        else:
            path.mkdir(parents=True, exist_ok=True)
    readme = cfg.models_hot / "README.txt"
    if not readme.exists():
        readme.write_text(
            "将法务批准的 SDXL Checkpoint / VAE / LoRA / ControlNet / IP-Adapter 放到对应子目录。\n"
            "文件名必须与 configs/models.manifest.yaml 及 Style Profile 一致，禁止使用 latest.safetensors。\n",
            encoding="utf-8",
        )
    return created
