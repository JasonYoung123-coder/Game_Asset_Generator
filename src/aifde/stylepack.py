from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from aifde.config import load_config


MATERIALS_DIRNAME = "训练用素材"
KNOWN_SLUGS = {
    "天赋书": "talentbook",
    "武器": "weapon",
    "药水": "potion",
    "宝箱": "chest",
}
KNOWN_TRIGGERS = {
    "天赋书": "prja_icon_style",
}
DEFAULT_PROMPTS = {
    "天赋书": (
        "prja_icon_style, game inventory icon, one single closed fantasy talent book, "
        "thick hardcover tome with gold corner fittings, painted emblem on the cover, "
        "leather binding, three-quarter view, centered object, isolated background, single item"
    ),
    "武器": (
        "prja_weapon_icon, game inventory icon, one single game weapon, "
        "three-quarter view, centered object, isolated background, single item"
    ),
}
WORKFLOW_UI = "workflows/00_SDXL_Icon_T2I_入门.json"
WORKFLOW_API = "workflows/01_Local_SDXL_Icon_Text2Image.json"


def slugify(name: str) -> str:
    if name in KNOWN_SLUGS:
        return KNOWN_SLUGS[name]
    ascii_part = re.sub(r"[^a-zA-Z0-9]+", "_", name).strip("_").lower()
    if ascii_part:
        return ascii_part
    digest = hashlib.sha1(name.encode("utf-8")).hexdigest()[:6]
    return f"style{digest}"


def default_trigger(name: str) -> str:
    if name in KNOWN_TRIGGERS:
        return KNOWN_TRIGGERS[name]
    return f"prja_{slugify(name)}_icon"


def materials_root(project_root: Path) -> Path:
    return project_root / MATERIALS_DIRNAME


def style_dir(project_root: Path, name: str) -> Path:
    return materials_root(project_root) / name


def load_style(project_root: Path, name: str) -> dict[str, Any]:
    path = style_dir(project_root, name) / "style.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    raise FileNotFoundError(f"找不到风格配置: {path}。先运行 init。")


def save_style(project_root: Path, name: str, data: dict[str, Any]) -> Path:
    folder = style_dir(project_root, name)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "style.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def list_style_names(project_root: Path | None = None) -> list[str]:
    from aifde.config import load_config

    root = project_root or load_config().project_root
    names = [row["style_id"] for row in list_styles(root)]
    return names or ["天赋书"]


def build_runtime_prompt(meta: dict[str, Any], extra_prompt: str = "") -> str:
    extra = (extra_prompt or "").strip()
    if not extra:
        return str(meta.get("default_prompt") or "")
    trigger = str(meta.get("trigger_word") or "prja_icon_style")
    if extra.startswith(trigger):
        return extra
    return (
        f"{trigger}, game inventory icon, {extra}, "
        "three-quarter view, centered object, isolated background, single item"
    )


def list_styles(project_root: Path) -> list[dict[str, Any]]:
    root = materials_root(project_root)
    if not root.exists():
        return []
    rows = []
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        meta_path = folder / "style.json"
        pngs = list(folder.glob("*.png"))
        txts = list(folder.glob("*.txt"))
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
        rows.append(
            {
                "style_id": folder.name,
                "images": len(pngs),
                "captions": len([p for p in txts if p.name != "使用说明.txt"]),
                "trigger_word": meta.get("trigger_word", ""),
                "lora_filename": meta.get("lora_filename", ""),
            }
        )
    return rows


def init_style(project_root: Path, name: str) -> dict[str, Any]:
    folder = style_dir(project_root, name)
    folder.mkdir(parents=True, exist_ok=True)
    existing = folder / "style.json"
    if existing.exists():
        return json.loads(existing.read_text(encoding="utf-8"))
    trigger = default_trigger(name)
    slug = slugify(name)
    data = {
        "style_id": name,
        "trigger_word": trigger,
        "lora_filename": f"project_a_{slug}_lora_v0.1.safetensors",
        "lora_weight": 0.8,
        "repeats": 10,
        "default_prompt": DEFAULT_PROMPTS.get(
            name,
            f"{trigger}, game inventory icon, one single game inventory item, "
            "three-quarter view, centered object, isolated background, single item",
        ),
    }
    save_style(project_root, name, data)
    return data


def annotate_style(project_root: Path, name: str, overwrite_captions: bool = False) -> dict[str, Any]:
    from PIL import Image

    from aifde.annotate import BlipCaptioner, build_training_caption, has_transparency, infer_attributes, list_images

    cfg = load_config(project_root)
    folder = style_dir(project_root, name)
    if not folder.exists():
        raise FileNotFoundError(f"风格文件夹不存在: {folder}。先 init，再放入 PNG。")
    meta = init_style(project_root, name)
    images = list_images(folder)
    if not images:
        raise FileNotFoundError(f"{folder} 里没有 PNG。把参考图标放进这个文件夹后再标注。")

    pending = []
    skipped = 0
    for image_path in images:
        txt_path = image_path.with_suffix(".txt")
        if txt_path.exists() and not overwrite_captions:
            skipped += 1
            continue
        pending.append(image_path)

    records: list[dict[str, Any]] = []
    if pending:
        captioner = BlipCaptioner(
            "Salesforce/blip-image-captioning-large",
            cfg.runtime_root / "ModelsHot" / "Captioning",
        )
        for image_path in pending:
            with Image.open(image_path) as image:
                transparent = has_transparency(image)
                raw = captioner.caption(image)
                attributes = infer_attributes(raw, transparent)
                compiled = build_training_caption(
                    raw,
                    attributes,
                    project_root,
                    trigger_word=meta["trigger_word"],
                )
            txt_path = image_path.with_suffix(".txt")
            json_path = image_path.with_suffix(".json")
            txt_path.write_text(compiled["compiled_caption"], encoding="utf-8")
            record = {
                "schema_version": "1.0",
                "asset_id": image_path.stem,
                "status": "auto",
                "caption_source": "auto",
                **compiled,
            }
            json_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
            records.append(record)

    review_dir = folder / "annotation_runs"
    review_dir.mkdir(exist_ok=True)
    all_captions = []
    for image_path in images:
        txt_path = image_path.with_suffix(".txt")
        caption = txt_path.read_text(encoding="utf-8") if txt_path.exists() else ""
        all_captions.append({"asset_id": image_path.stem, "compiled_caption": caption, "raw_vlm_caption": ""})
    (review_dir / "review.html").write_text(_review_html(all_captions), encoding="utf-8")
    return {
        "style_id": name,
        "images": len(images),
        "captioned_now": len(records),
        "skipped_existing": skipped,
        "folder": str(folder),
        "review": str(review_dir / "review.html"),
        "note": "已有 .txt 默认跳过，避免覆盖手工修改。要重标请加 --overwrite-captions。",
    }


def prepare_kohya(project_root: Path, name: str) -> Path:
    from aifde.annotate import list_images
    from aifde.config import load_config as _load

    cfg = _load(project_root)
    meta = load_style(project_root, name)
    folder = style_dir(project_root, name)
    images = list_images(folder)
    missing = [p.name for p in images if not p.with_suffix(".txt").exists()]
    if missing:
        raise FileNotFoundError(f"这些图还没有 Caption，先 annotate：{', '.join(missing[:8])}")
    repeats = int(meta.get("repeats") or 10)
    token = re.sub(r"[^a-zA-Z0-9_]+", "_", meta["trigger_word"])
    kohya_root = cfg.runtime_root / "Cache" / "Training" / slugify(name)
    bucket = kohya_root / f"{repeats}_{token}"
    if bucket.exists():
        shutil.rmtree(bucket)
    bucket.mkdir(parents=True, exist_ok=True)
    for image in images:
        shutil.copy2(image, bucket / image.name)
        shutil.copy2(image.with_suffix(".txt"), bucket / f"{image.stem}.txt")
    return kohya_root


def write_train_toml(project_root: Path, name: str, kohya_root: Path) -> Path:
    cfg = load_config(project_root)
    meta = load_style(project_root, name)
    slug = slugify(name)
    lora_stem = Path(meta["lora_filename"]).stem
    out_dir = cfg.vault_root / "ModelRegistry" / "SDXL" / "LoRA" / "project_a" / f"{slug}_exp"
    log_dir = cfg.vault_root / "Reports" / "Training" / f"{slug}_exp"
    out_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)
    template = (project_root / "configs" / "training" / "project_style_lora.toml").read_text(encoding="utf-8")
    replacements = {
        'train_data_dir = "E:/AI_FDE/AIAssetRuntime/Cache/Training/icons_books_v0.1"': f'train_data_dir = "{kohya_root.as_posix()}"',
        'output_dir = "E:/AIAssetVault/ModelRegistry/SDXL/LoRA/project_a/icons_books_v0.1_exp"': f'output_dir = "{out_dir.as_posix()}"',
        'logging_dir = "E:/AIAssetVault/Reports/Training/icons_books_v0.1_exp"': f'logging_dir = "{log_dir.as_posix()}"',
        'output_name = "project_a_style_lora_v0.1"': f'output_name = "{lora_stem}"',
    }
    text = template
    for old, new in replacements.items():
        if old not in text:
            raise ValueError(f"训练模板缺少可替换行: {old}")
        text = text.replace(old, new)
    dest = project_root / "configs" / "training" / f"{slug}_lora.toml"
    dest.write_text(text, encoding="utf-8")
    return dest


def publish_lora(project_root: Path, name: str) -> Path:
    cfg = load_config(project_root)
    meta = load_style(project_root, name)
    slug = slugify(name)
    lora_name = meta["lora_filename"]
    src = cfg.vault_root / "ModelRegistry" / "SDXL" / "LoRA" / "project_a" / f"{slug}_exp" / lora_name
    if not src.exists():
        raise FileNotFoundError(f"训练产物不存在: {src}")
    dest_dir = cfg.models_hot / "LoRA"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / lora_name
    shutil.copy2(src, dest)
    sha = hashlib.sha256(src.read_bytes()).hexdigest()
    meta["sha256"] = sha
    meta["trained_at"] = datetime.now(timezone.utc).isoformat()
    save_style(project_root, name, meta)
    return dest


def switch_style(project_root: Path, name: str) -> dict[str, Any]:
    meta = load_style(project_root, name)
    lora_name = meta.get("lora_filename") or ""
    cfg = load_config(project_root)
    hot = cfg.models_hot / "LoRA" / lora_name
    if not hot.exists():
        raise FileNotFoundError(
            f"热目录还没有 {lora_name}。先完成 train，或确认 style.json 里的 lora_filename。"
        )
    prompt = meta["default_prompt"]
    weight = float(meta.get("lora_weight") or 0.8)

    ui_path = project_root / WORKFLOW_UI
    ui = json.loads(ui_path.read_text(encoding="utf-8"))
    for node in ui.get("nodes", []):
        if node.get("type") == "LoraLoader":
            values = node.get("widgets_values") or []
            if values:
                values[0] = lora_name
                if len(values) > 1:
                    values[1] = weight
                if len(values) > 2:
                    values[2] = weight
            node["widgets_values"] = values
            node["title"] = f"{name} LoRA"
        title = str(node.get("title") or "")
        if node.get("type") == "CLIPTextEncode" and "正向" in title:
            node["widgets_values"] = [prompt]
    ui_path.write_text(json.dumps(ui, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    api_path = project_root / WORKFLOW_API
    api = json.loads(api_path.read_text(encoding="utf-8"))
    if "6" in api:
        api["6"].setdefault("inputs", {})["text"] = prompt
    if "10" in api:
        api["10"].setdefault("inputs", {})
        api["10"]["inputs"]["lora_name"] = lora_name
        api["10"]["inputs"]["strength_model"] = weight
        api["10"]["inputs"]["strength_clip"] = weight
        api["10"]["_meta"] = {"title": f"Load {name} LoRA"}
    api_path.write_text(json.dumps(api, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    active_path = project_root / "configs" / "styles" / "active.json"
    active_path.parent.mkdir(parents=True, exist_ok=True)
    active_path.write_text(
        json.dumps({"active_style": name, "updated_at": datetime.now(timezone.utc).isoformat()}, ensure_ascii=False, indent=2)
        + "\n",
        encoding="utf-8",
    )
    return {"active_style": name, "lora_filename": lora_name, "trigger_word": meta["trigger_word"], "workflow": str(ui_path)}


def _review_html(records: list[dict[str, Any]]) -> str:
    rows = []
    for record in records:
        name = record["asset_id"]
        caption = record.get("compiled_caption", "")
        rows.append(
            f"<tr><td><img src='../{name}.png' width='96'></td><td><code>{name}</code></td>"
            f"<td>{caption}</td></tr>"
        )
    return (
        "<html><head><meta charset='utf-8'><title>Caption review</title>"
        "<style>body{font-family:sans-serif} td{vertical-align:top;padding:8px;border-bottom:1px solid #ddd}</style>"
        "</head><body><h1>风格文件夹 Caption（可直接改同名 .txt）</h1><table>"
        "<tr><th>图</th><th>ID</th><th>训练 Caption</th></tr>"
        + "".join(rows)
        + "</table></body></html>"
    )


def _print_json(payload: Any) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="按子文件夹管理 Icon 风格：标注、训练、切换")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="列出训练用素材下的风格文件夹")
    init_p = sub.add_parser("init", help="新建风格文件夹和 style.json")
    init_p.add_argument("--style", required=True)
    ann = sub.add_parser("annotate", help="自动初标，Caption 写在风格文件夹里")
    ann.add_argument("--style", required=True)
    ann.add_argument("--overwrite-captions", action="store_true")
    tr = sub.add_parser("train", help="用当前 Caption 训练 LoRA 并发布到热目录")
    tr.add_argument("--style", required=True)
    sw = sub.add_parser("switch", help="切换入门工作流到已训练的风格 LoRA，无需重训")
    sw.add_argument("--style", required=True)
    args = parser.parse_args(argv)

    cfg = load_config()
    root = cfg.project_root
    if args.command == "list":
        _print_json(list_styles(root))
        return 0
    if args.command == "init":
        _print_json(init_style(root, args.style))
        print(f"把参考 PNG 放进: {style_dir(root, args.style)}")
        return 0
    if args.command == "annotate":
        _print_json(annotate_style(root, args.style, overwrite_captions=args.overwrite_captions))
        return 0
    if args.command == "train":
        kohya = prepare_kohya(root, args.style)
        toml_path = write_train_toml(root, args.style, kohya)
        print(json.dumps({"kohya": str(kohya), "config": str(toml_path)}, ensure_ascii=False, indent=2))
        print("TRAIN_TOML=" + str(toml_path))
        return 0
    if args.command == "switch":
        _print_json(switch_style(root, args.style))
        print("请重新拖入 workflows/00_SDXL_Icon_T2I_入门.json 后再出图。")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
