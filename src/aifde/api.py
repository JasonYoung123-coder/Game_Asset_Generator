from __future__ import annotations

import json
import shutil
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from aifde import __version__
from aifde.captioning import compile_caption
from aifde.comfy import ComfyUIClient
from aifde.config import load_config
from aifde.db import BatchRecord, DatasetRecord, TaskRecord, make_session_factory
from aifde.layout import ensure_layout, required_runtime_dirs
from aifde.postprocess import process_icon
from aifde.prompting import compile_prompts
from aifde.qa import hard_gates
from aifde.schemas import AssetSpec, parse_csv_batch


cfg = load_config()
ensure_layout(cfg)
SessionLocal = make_session_factory(cfg.orchestrator.database_uri)
comfy = ComfyUIClient(cfg.comfyui.host, cfg.comfyui.port)

app = FastAPI(
    title="AI_FDE Icon Orchestrator",
    version=__version__,
    description="本地 Icon 批量生成编排服务。默认仅监听 127.0.0.1。",
)


class BatchSubmit(BaseModel):
    assets: list[AssetSpec]


class CaptionCompileRequest(BaseModel):
    attributes: dict = Field(default_factory=dict)
    extra_tags: list[str] = Field(default_factory=list)


class DatasetFreezeRequest(BaseModel):
    dataset_version: str
    reviewer: str
    critical_error_rate: float = 0.0
    sampled: bool = True


class PostprocessRequest(BaseModel):
    source: str
    asset_id: str
    batch_id: str = "manual"
    safe_margin_pct: int = 10


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>AI_FDE Icon Orchestrator</title>
  <style>
    body {{ font-family: Segoe UI, sans-serif; max-width: 720px; margin: 48px auto; color: #1f2937; }}
    a {{ color: #1d4ed8; }}
    .card {{ border: 1px solid #e5e7eb; border-radius: 12px; padding: 20px 24px; margin: 16px 0; }}
    code {{ background: #f3f4f6; padding: 2px 6px; border-radius: 4px; }}
  </style>
</head>
<body>
  <h1>AI_FDE Icon Orchestrator</h1>
  <p>版本 {__version__} · 仅监听 127.0.0.1</p>
  <div class="card">
    <p><a href="/docs">API 文档 (Swagger)</a></p>
    <p><a href="/redoc">API 文档 (ReDoc)</a></p>
    <p><a href="/health">健康检查</a></p>
    <p><a href="/api/v1/system/paths">系统路径</a></p>
  </div>
  <p>ComfyUI：<code>http://{cfg.comfyui.host}:{cfg.comfyui.port}</code></p>
</body>
</html>
"""


@app.get("/health")
def health() -> dict:
    comfy_status = comfy.ping()
    d_usage = _disk_usage(cfg.runtime_root)
    return {
        "ok": True,
        "version": __version__,
        "project_root": str(cfg.project_root),
        "runtime_root": str(cfg.runtime_root),
        "vault_root": str(cfg.vault_root),
        "comfyui": comfy_status,
        "runtime_disk": d_usage,
        "listen": {
            "orchestrator": f"{cfg.orchestrator.host}:{cfg.orchestrator.port}",
            "comfyui": f"{cfg.comfyui.host}:{cfg.comfyui.port}",
        },
    }


@app.get("/api/v1/system/paths")
def system_paths() -> dict:
    return {
        "project_root": str(cfg.project_root),
        "runtime_root": str(cfg.runtime_root),
        "vault_root": str(cfg.vault_root),
        "models_hot": str(cfg.models_hot),
        "comfyui_core": str(cfg.comfyui_core),
        "required_dirs": [str(path) for path in required_runtime_dirs(cfg)],
    }


@app.post("/api/v1/icon-batches/validate")
async def validate_batch(file: UploadFile = File(...)) -> dict:
    raw = (await file.read()).decode("utf-8-sig")
    try:
        assets = parse_csv_batch(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    errors: list[dict] = []
    compiled = []
    for spec in assets:
        try:
            prompts = compile_prompts(spec, cfg.style.trigger_word)
            compiled.append({"asset_id": spec.asset_id, "prompts": prompts, "spec": spec.model_dump()})
        except Exception as exc:  # noqa: BLE001
            errors.append({"asset_id": spec.asset_id, "error": str(exc)})
    return {
        "ok": not errors,
        "count": len(assets),
        "errors": errors,
        "assets": compiled,
    }


@app.post("/api/v1/icon-batches")
def submit_batch(payload: BatchSubmit) -> dict:
    if not payload.assets:
        raise HTTPException(status_code=400, detail="assets 不能为空")
    batch_id = payload.assets[0].batch_id
    with SessionLocal() as session:
        existing = session.query(BatchRecord).filter_by(batch_id=batch_id).one_or_none()
        if existing:
            return {"ok": True, "batch_id": batch_id, "idempotent": True, "status": existing.status}
        session.add(BatchRecord(batch_id=batch_id, status="queued", owner=payload.assets[0].owner))
        for spec in payload.assets:
            if spec.batch_id != batch_id:
                raise HTTPException(status_code=400, detail="同一请求中的 batch_id 必须一致")
            prompts = compile_prompts(spec, cfg.style.trigger_word)
            session.add(
                TaskRecord(
                    batch_id=batch_id,
                    asset_id=spec.asset_id,
                    status="queued",
                    spec_json=spec.model_dump(),
                    prompt_positive=prompts["positive"],
                    prompt_negative=prompts["negative"],
                )
            )
        session.commit()
    return {"ok": True, "batch_id": batch_id, "count": len(payload.assets), "status": "queued"}


@app.get("/api/v1/icon-batches/{batch_id}")
def get_batch(batch_id: str) -> dict:
    with SessionLocal() as session:
        batch = session.query(BatchRecord).filter_by(batch_id=batch_id).one_or_none()
        if not batch:
            raise HTTPException(status_code=404, detail="batch 不存在")
        tasks = session.query(TaskRecord).filter_by(batch_id=batch_id).all()
        return {
            "batch_id": batch.batch_id,
            "status": batch.status,
            "owner": batch.owner,
            "tasks": [
                {
                    "asset_id": task.asset_id,
                    "status": task.status,
                    "prompt_positive": task.prompt_positive,
                    "prompt_negative": task.prompt_negative,
                    "error_message": task.error_message,
                }
                for task in tasks
            ],
        }


@app.post("/api/v1/datasets/{dataset_version}/annotate")
def annotate_dataset(dataset_version: str, payload: CaptionCompileRequest) -> dict:
    try:
        result = compile_caption(payload.attributes, cfg.project_root, payload.extra_tags)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    with SessionLocal() as session:
        record = session.query(DatasetRecord).filter_by(dataset_version=dataset_version).one_or_none()
        if not record:
            record = DatasetRecord(dataset_version=dataset_version, status="annotated")
            session.add(record)
        else:
            record.status = "annotated"
        session.commit()
    return {"ok": True, "dataset_version": dataset_version, "status": "annotated", **result}


@app.post("/api/v1/datasets/{dataset_version}/freeze")
def freeze_dataset(dataset_version: str, payload: DatasetFreezeRequest) -> dict:
    if not payload.sampled:
        raise HTTPException(status_code=400, detail="未抽检，不能冻结为 train_ready")
    if payload.critical_error_rate > 0.05:
        raise HTTPException(status_code=400, detail="关键字段错误率超过 5%，整批打回")
    with SessionLocal() as session:
        record = session.query(DatasetRecord).filter_by(dataset_version=dataset_version).one_or_none()
        if not record:
            raise HTTPException(status_code=404, detail="数据集不存在，请先 annotate")
        if record.status not in {"annotated", "train_ready"}:
            raise HTTPException(status_code=409, detail=f"当前状态 {record.status} 不能冻结")
        record.status = "train_ready"
        record.notes = json.dumps({"reviewer": payload.reviewer, "critical_error_rate": payload.critical_error_rate})
        session.commit()
    return {"ok": True, "dataset_version": dataset_version, "status": "train_ready"}


@app.post("/api/v1/models/lora/train-runs")
def start_train(dataset_version: str) -> JSONResponse:
    with SessionLocal() as session:
        record = session.query(DatasetRecord).filter_by(dataset_version=dataset_version).one_or_none()
        if not record or record.status != "train_ready":
            raise HTTPException(status_code=409, detail="只有 train_ready 数据集可以训练")
    return JSONResponse({"ok": True, "accepted": False, "reason": "训练机环境已预留，正式训练脚本在后续里程碑接入"})


@app.post("/api/v1/assets/postprocess")
def postprocess_asset(payload: PostprocessRequest) -> dict:
    source = Path(payload.source)
    if not source.exists():
        raise HTTPException(status_code=404, detail="源图不存在")
    dest = cfg.jobs_dir / payload.batch_id / payload.asset_id / "processed"
    files = process_icon(source, dest, payload.asset_id, payload.safe_margin_pct)
    qa = hard_gates(Path(files[str(512)]), payload.safe_margin_pct)
    return {"ok": qa["passed"], "files": files, "qa": qa}


def _disk_usage(path: Path) -> dict:
    usage = shutil.disk_usage(path)
    used_pct = round((usage.used / usage.total) * 100, 1)
    return {
        "path": str(path),
        "total_gb": round(usage.total / (1024**3), 1),
        "free_gb": round(usage.free / (1024**3), 1),
        "used_pct": used_pct,
        "warn": used_pct >= cfg.disk.runtime_warn_pct,
        "stop_low_priority": used_pct >= cfg.disk.runtime_stop_low_priority_pct,
    }
