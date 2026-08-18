from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from aifde.prompting import load_blacklist, load_vocab


REQUIRED_FIELDS = ("category", "subject", "view", "state", "background")


def compile_caption(
    attributes: dict[str, Any],
    project_root: Path,
    extra_tags: list[str] | None = None,
) -> dict[str, Any]:
    vocab = load_vocab(project_root)
    trigger = vocab.get("trigger_word") or "prja_icon_style"
    synonyms: dict[str, str] = vocab.get("synonyms") or {}
    blacklist = load_blacklist(project_root)

    missing = [field for field in REQUIRED_FIELDS if not attributes.get(field)]
    if missing:
        raise ValueError(f"缺少必填字段，不能进入 train_ready: {', '.join(missing)}")
    if attributes.get("has_text_or_ui") is True:
        raise ValueError("has_text_or_ui=true，默认隔离，需人工确认后才能训练")

    def normalize(value: str) -> str:
        text = str(value).strip()
        mapped = synonyms.get(text.lower(), text)
        return mapped.replace("_", " ")

    dropped: list[str] = []
    kept_tags: list[str] = []
    for tag in extra_tags or []:
        lowered = tag.strip().lower()
        if lowered in blacklist:
            dropped.append(tag)
            continue
        kept_tags.append(normalize(tag))

    materials = attributes.get("materials") or []
    if isinstance(materials, str):
        materials = [materials]
    effects = attributes.get("effects") or []
    if isinstance(effects, str):
        effects = [effects]

    parts = [
        trigger,
        "game inventory icon",
        f"{normalize(attributes.get('state', ''))} {normalize(attributes.get('subject', ''))}".strip(),
        ", ".join(normalize(item) for item in materials),
        ", ".join(normalize(item) for item in effects),
        normalize(attributes.get("view", "")),
        "centered object",
        normalize(attributes.get("background", "isolated")) + " background",
    ]
    caption = ", ".join(part for part in parts if part)
    return {
        "compiled_caption": caption,
        "filtered_tags": kept_tags,
        "dropped_tags": dropped,
        "trigger_word": trigger,
    }


def write_sidecar(image_path: Path, caption: str, record: dict[str, Any]) -> None:
    image_path.with_suffix(".txt").write_text(caption, encoding="utf-8")
    image_path.with_suffix(".json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
