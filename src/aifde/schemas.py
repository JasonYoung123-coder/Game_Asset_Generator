from __future__ import annotations

import csv
import io
import re
from typing import Any

from pydantic import BaseModel, Field, field_validator

ASSET_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_\-]*$")


class CompositionSpec(BaseModel):
    view: str = "three_quarter_top"
    alignment: str = "center"
    safe_margin_pct: int = 10


class GenerationSpec(BaseModel):
    candidate_count: int = 4
    max_attempts: int = 2
    seed_policy: str = "recorded_random"


class AssetSpec(BaseModel):
    schema_version: str = "1.0"
    batch_id: str
    asset_id: str
    category: str
    subject: str
    variant: str | None = None
    materials: list[str] = Field(default_factory=list)
    composition: CompositionSpec = Field(default_factory=CompositionSpec)
    style_profile: str = "project_a_icon_v3"
    references: list[dict[str, Any]] = Field(default_factory=list)
    must_have: list[str] = Field(default_factory=list)
    must_not_have: list[str] = Field(default_factory=list)
    generation: GenerationSpec = Field(default_factory=GenerationSpec)
    data_clearance: str = "internal"
    owner: str = "unassigned"
    priority: str = "normal"
    due_date: str | None = None

    @field_validator("asset_id")
    @classmethod
    def validate_asset_id(cls, value: str) -> str:
        if not ASSET_ID_RE.match(value):
            raise ValueError("asset_id 只能使用字母、数字、下划线和短横线，且不能以中文或空格开头")
        return value

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, value: str) -> str:
        allowed = {"low", "normal", "high"}
        if value not in allowed:
            raise ValueError(f"priority 必须是 {sorted(allowed)}")
        return value


def _split_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    parts = re.split(r"[;；,，、]", str(raw))
    return [item.strip() for item in parts if item.strip()]


def asset_from_row(row: dict[str, str]) -> AssetSpec:
    materials = _split_list(row.get("materials"))
    composition_text = (row.get("composition") or "").lower()
    view = "three_quarter_top"
    if "正面" in composition_text or "front" in composition_text:
        view = "front"
    elif "俯视" in composition_text or "top" in composition_text:
        view = "three_quarter_top"
    candidate = int(row.get("candidate_count") or 4)
    return AssetSpec(
        batch_id=row.get("batch_id") or "",
        asset_id=row.get("asset_id") or "",
        category=row.get("category") or "",
        subject=row.get("subject") or "",
        variant=row.get("variant") or None,
        materials=materials,
        composition=CompositionSpec(view=view, alignment="center"),
        style_profile=row.get("style_profile") or "project_a_icon_v3",
        must_have=_split_list(row.get("must_have")),
        must_not_have=_split_list(row.get("must_not_have")),
        generation=GenerationSpec(candidate_count=candidate),
        data_clearance=row.get("data_clearance") or "internal",
        owner=row.get("owner") or "unassigned",
        priority=row.get("priority") or "normal",
        due_date=row.get("due_date") or None,
    )


def parse_csv_batch(content: str) -> list[AssetSpec]:
    reader = csv.DictReader(io.StringIO(content))
    missing = [name for name in ("batch_id", "asset_id", "category", "subject", "style_profile") if name not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"CSV 缺少必填列: {', '.join(missing)}")
    assets = [asset_from_row({k: (v or "").strip() for k, v in row.items() if k}) for row in reader]
    if not assets:
        raise ValueError("CSV 没有数据行")
    return assets
