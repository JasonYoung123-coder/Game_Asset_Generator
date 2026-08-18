from __future__ import annotations

from pathlib import Path

from aifde.config import load_yaml
from aifde.schemas import AssetSpec


def compile_prompts(spec: AssetSpec, trigger_word: str = "prja_icon_style") -> dict[str, str]:
    materials = ", ".join(spec.materials) if spec.materials else ""
    must_have = ", ".join(spec.must_have) if spec.must_have else ""
    subject = spec.subject
    if spec.variant:
        subject = f"{spec.variant} {spec.subject}"
    parts = [
        trigger_word,
        "game inventory icon",
        subject,
        materials,
        must_have,
        spec.composition.view.replace("_", " "),
        "centered object",
        "isolated background",
        "single item",
    ]
    positive = ", ".join(part for part in parts if part)
    banned = ", ".join(spec.must_not_have)
    negative = "text, watermark, signature, logo, extra objects, photorealistic, human, character, multiple items"
    if banned:
        negative = f"{negative}, {banned}"
    return {"positive": positive, "negative": negative}


def load_blacklist(project_root: Path) -> set[str]:
    path = project_root / "configs" / "vocab" / "blacklist.txt"
    if not path.exists():
        return set()
    return {line.strip().lower() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()}


def load_vocab(project_root: Path) -> dict:
    path = project_root / "configs" / "vocab" / "project_a_vocab_v3.json"
    if not path.exists():
        return {"trigger_word": "prja_icon_style", "synonyms": {}, "required_fields": []}
    return load_yaml(path) if path.suffix in {".yaml", ".yml"} else __import__("json").loads(path.read_text(encoding="utf-8"))
