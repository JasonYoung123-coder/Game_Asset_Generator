from __future__ import annotations

import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image

from aifde.captioning import compile_caption, write_sidecar

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def list_images(folder: Path) -> list[Path]:
    return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS)


def copy_images(src: Path, dest: Path) -> list[Path]:
    dest.mkdir(parents=True, exist_ok=True)
    copied: list[Path] = []
    for image in list_images(src):
        target = dest / image.name
        shutil.copy2(image, target)
        copied.append(target)
    return copied


def composite_for_vlm(image: Image.Image, fill: tuple[int, int, int] = (48, 48, 48)) -> Image.Image:
    rgba = image.convert("RGBA")
    bg = Image.new("RGBA", rgba.size, fill + (255,))
    return Image.alpha_composite(bg, rgba).convert("RGB")


def has_transparency(image: Image.Image, threshold: float = 0.2) -> bool:
    alpha = image.convert("RGBA").getchannel("A")
    zeros = sum(1 for value in alpha.getdata() if value == 0)
    return zeros / max(alpha.size[0] * alpha.size[1], 1) >= threshold


def infer_attributes(caption: str, transparent: bool) -> dict[str, Any]:
    text = caption.lower()
    if any(word in text for word in ("book", "tome", "grimoire", "manual", "codex")):
        category = "book"
        subject = "fantasy game book"
    elif any(word in text for word in ("chest", "treasure")):
        category = "chest"
        subject = "treasure chest"
    elif any(word in text for word in ("potion", "bottle", "vial")):
        category = "potion"
        subject = "potion bottle"
    elif any(word in text for word in ("sword", "blade", "weapon")):
        category = "weapon"
        subject = "weapon"
    else:
        category = "item"
        subject = "game item"

    colors: list[str] = []
    for name in ("red", "brown", "gold", "blue", "teal", "green", "purple", "white", "black", "cyan", "yellow"):
        if name in text:
            colors.append(name)
    materials = ["leather"] if "leather" in text else ["painted cover"]
    effects = []
    if any(word in text for word in ("glow", "rune", "magic")):
        effects.append("decorative runes")
    return {
        "category": category,
        "subject": subject,
        "materials": materials,
        "colors": colors,
        "view": "three_quarter_top",
        "state": "closed" if category == "book" else "static",
        "rarity": "unspecified",
        "background": "isolated" if transparent else "black",
        "effects": effects,
        "has_text_or_ui": False,
    }


def clean_vlm_caption(raw: str) -> str:
    text = raw.strip()
    text = re.sub(r"^(the image (shows|depicts|is|features)\s+)", "", text, flags=re.I)
    text = re.sub(r"^(this is (an? )?(image|illustration|icon) of\s+)", "", text, flags=re.I)
    text = re.sub(r"^(there is\s+)", "", text, flags=re.I)
    text = re.sub(r"^(an image of\s+)", "", text, flags=re.I)
    text = re.sub(r"^(illustration of\s+)", "", text, flags=re.I)
    text = re.sub(r"\s+sitting on (top of )?(a )?table", "", text, flags=re.I)
    text = re.sub(r"\s+on a black background", "", text, flags=re.I)
    text = re.sub(r"\s+on top of it", " on the cover", text, flags=re.I)
    text = text.replace("\n", " ")
    text = re.sub(r"\s+", " ", text).strip(" .")
    return text


def build_training_caption(
    raw: str,
    attributes: dict[str, Any],
    project_root: Path,
    trigger_word: str | None = None,
) -> dict[str, Any]:
    compiled = compile_caption(attributes, project_root)
    detail = clean_vlm_caption(raw)
    # Keep trigger + icon tokens, then the VLM detail, then controllable layout tokens.
    trigger = trigger_word or compiled["trigger_word"]
    compiled["trigger_word"] = trigger
    layout = "three-quarter view, centered object, isolated background, single item"
    caption = f"{trigger}, game inventory icon, {detail}, {layout}"
    compiled["compiled_caption"] = caption
    compiled["raw_vlm_caption"] = raw
    compiled["attributes"] = attributes
    return compiled


class BlipCaptioner:
    def __init__(self, model_id: str, local_dir: Path, device: str = "cuda") -> None:
        import torch
        from transformers import BlipForConditionalGeneration, BlipProcessor

        model_path = local_dir / model_id.replace("/", "__")
        if not (model_path / "model.safetensors").exists() and not (model_path / "pytorch_model.bin").exists():
            raise FileNotFoundError(f"本地初标模型不存在: {model_path}")
        self.device = device
        self.processor = BlipProcessor.from_pretrained(str(model_path), local_files_only=True)
        self.model = BlipForConditionalGeneration.from_pretrained(str(model_path), local_files_only=True).to(device)
        self.model.eval()

    def caption(self, image: Image.Image) -> str:
        import torch

        rgb = composite_for_vlm(image)
        inputs = self.processor(images=rgb, return_tensors="pt").to(self.device)
        with torch.inference_mode():
            out = self.model.generate(**inputs, max_new_tokens=64, num_beams=3)
        return self.processor.decode(out[0], skip_special_tokens=True).strip()


def annotate_folder(
    src: Path,
    dataset_root: Path,
    project_root: Path,
    model_id: str,
    model_cache: Path,
    reviewer: str = "auto_pipeline",
) -> dict[str, Any]:
    images_dir = dataset_root / "images"
    captions_dir = dataset_root / "captions"
    attributes_dir = dataset_root / "attributes"
    run_dir = dataset_root / "annotation_runs"
    for folder in (images_dir, captions_dir, attributes_dir, run_dir):
        folder.mkdir(parents=True, exist_ok=True)

    copied = copy_images(src, images_dir)
    captioner = BlipCaptioner(model_id, model_cache)
    records: list[dict[str, Any]] = []
    for image_path in copied:
        with Image.open(image_path) as image:
            transparent = has_transparency(image)
            raw = captioner.caption(image)
            attributes = infer_attributes(raw, transparent)
            compiled = build_training_caption(raw, attributes, project_root)
        txt_path = captions_dir / f"{image_path.stem}.txt"
        json_path = attributes_dir / f"{image_path.stem}.json"
        txt_path.write_text(compiled["compiled_caption"], encoding="utf-8")
        record = {
            "schema_version": "1.0",
            "asset_id": image_path.stem,
            "status": "auto",
            "caption_source": "auto",
            "confidence": 0.7,
            **compiled,
        }
        json_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        write_sidecar(image_path, compiled["compiled_caption"], record)
        records.append(record)

    manifest = {
        "dataset_version": dataset_root.name,
        "status": "annotated",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source": str(src),
        "count": len(records),
        "annotator": {
            "vlm_model_id": model_id,
            "prompt_template_version": "icon_caption_v1",
            "vocab_version": "project_a_vocab_v3",
        },
        "reviewer": reviewer,
        "note": "29-image feasibility set. Category is books. Freeze after spot check.",
    }
    (dataset_root / "dataset_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (run_dir / "captions.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    review_html = _review_html(records, images_dir)
    (run_dir / "review.html").write_text(review_html, encoding="utf-8")
    return manifest


def prepare_kohya_folder(dataset_root: Path, kohya_root: Path, repeats: int = 10) -> Path:
    bucket = kohya_root / f"{repeats}_prja_icon"
    bucket.mkdir(parents=True, exist_ok=True)
    images_dir = dataset_root / "images"
    for image in list_images(images_dir):
        shutil.copy2(image, bucket / image.name)
        caption = (dataset_root / "captions" / f"{image.stem}.txt").read_text(encoding="utf-8")
        (bucket / f"{image.stem}.txt").write_text(caption, encoding="utf-8")
    return bucket


def _review_html(records: list[dict[str, Any]], images_dir: Path) -> str:
    rows = []
    for record in records:
        name = record["asset_id"]
        rel = f"../images/{name}.png"
        caption = record.get("compiled_caption", "")
        raw = record.get("raw_vlm_caption", "")
        rows.append(
            f"<tr><td><img src='{rel}' width='96'></td><td><code>{name}</code></td>"
            f"<td>{caption}</td><td>{raw}</td></tr>"
        )
    return (
        "<html><head><meta charset='utf-8'><title>Caption review</title>"
        "<style>body{font-family:sans-serif} td{vertical-align:top;padding:8px;border-bottom:1px solid #ddd}</style>"
        "</head><body><h1>自动初标抽检</h1><table>"
        "<tr><th>图</th><th>ID</th><th>训练 Caption</th><th>VLM 原文</th></tr>"
        + "".join(rows)
        + "</table></body></html>"
    )


def main() -> None:
    from aifde.config import load_config

    cfg = load_config()
    src = cfg.project_root / "训练用素材" / "天赋书"
    if not src.exists():
        src = cfg.project_root / "训练用素材"
    dataset_root = cfg.vault_root / "Datasets" / "Training" / "2D" / "Icons" / "icons_books_v0.1"
    model_cache = cfg.runtime_root / "ModelsHot" / "Captioning"
    kohya_root = cfg.runtime_root / "Cache" / "Training" / "icons_books_v0.1"
    manifest = annotate_folder(
        src=src,
        dataset_root=dataset_root,
        project_root=cfg.project_root,
        model_id="Salesforce/blip-image-captioning-large",
        model_cache=model_cache,
    )
    bucket = prepare_kohya_folder(dataset_root, kohya_root, repeats=10)
    print("dataset", dataset_root)
    print("status", manifest["status"], "count", manifest["count"])
    print("kohya", bucket)
    print("review", dataset_root / "annotation_runs" / "review.html")


if __name__ == "__main__":
    main()
