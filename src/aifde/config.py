from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ComfyUIConfig(BaseModel):
    host: str = "127.0.0.1"
    port: int = 8188
    listen: str = "127.0.0.1"
    extra_model_paths: str = "E:/AI_FDE/configs/comfyui.extra_model_paths.yaml"


class OrchestratorConfig(BaseModel):
    host: str = "127.0.0.1"
    port: int = 8088
    database_uri: str = "sqlite:///E:/AI_FDE/AIAssetRuntime/Data/orchestrator.sqlite"


class DiskConfig(BaseModel):
    runtime_warn_pct: int = 75
    runtime_stop_low_priority_pct: int = 85


class StyleConfig(BaseModel):
    default_profile: str = "project_a_icon_v3"
    trigger_word: str = "prja_icon_style"


class AppConfig(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AIFDE_", extra="ignore")

    project_root: Path = Path("E:/AI_FDE")
    runtime_root: Path = Path("E:/AI_FDE/AIAssetRuntime")
    vault_root: Path = Path("E:/AIAssetVault")
    comfyui: ComfyUIConfig = Field(default_factory=ComfyUIConfig)
    orchestrator: OrchestratorConfig = Field(default_factory=OrchestratorConfig)
    disk: DiskConfig = Field(default_factory=DiskConfig)
    style: StyleConfig = Field(default_factory=StyleConfig)

    @property
    def data_dir(self) -> Path:
        return self.runtime_root / "Data"

    @property
    def logs_dir(self) -> Path:
        return self.runtime_root / "Logs"

    @property
    def jobs_dir(self) -> Path:
        return self.runtime_root / "JobsActive" / "2D" / "Icons"

    @property
    def models_hot(self) -> Path:
        return self.runtime_root / "ModelsHot" / "ComfyUI"

    @property
    def comfyui_core(self) -> Path:
        return self.runtime_root / "Apps" / "ComfyUI" / "Core"

    @property
    def comfyui_env_python(self) -> Path:
        return self.runtime_root / "Environments" / "ComfyUI" / "Scripts" / "python.exe"

    @property
    def orchestrator_env_python(self) -> Path:
        return self.runtime_root / "Environments" / "IconOrchestrator" / "Scripts" / "python.exe"


def _load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ValueError(f"配置文件必须是 YAML 对象: {path}")
    return data


def load_config(project_root: Path | None = None) -> AppConfig:
    root = project_root or Path(__file__).resolve().parents[2]
    yaml_path = root / "configs" / "paths.yaml"
    payload: dict[str, Any] = {}
    if yaml_path.exists():
        payload = _load_yaml(yaml_path)
    payload.setdefault("project_root", str(root))
    return AppConfig.model_validate(payload)


def load_yaml(path: Path) -> dict[str, Any]:
    return _load_yaml(path)
