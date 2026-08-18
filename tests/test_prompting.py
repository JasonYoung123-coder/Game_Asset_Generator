from pathlib import Path

from aifde.captioning import compile_caption
from aifde.prompting import compile_prompts
from aifde.schemas import parse_csv_batch


def test_parse_template_csv():
    csv_path = Path(__file__).resolve().parents[1] / "templates" / "icon_batch_template.csv"
    assets = parse_csv_batch(csv_path.read_text(encoding="utf-8"))
    assert len(assets) == 2
    assert assets[0].asset_id == "icon_chest_iron_001"
    assert assets[0].batch_id == "CHEST_20260818_A"


def test_compile_prompts_contains_trigger():
    csv_path = Path(__file__).resolve().parents[1] / "templates" / "icon_batch_template.csv"
    spec = parse_csv_batch(csv_path.read_text(encoding="utf-8"))[0]
    prompts = compile_prompts(spec, "prja_icon_style")
    assert prompts["positive"].startswith("prja_icon_style")
    assert "重型铁制宝箱" in prompts["positive"]
    assert "文字" in prompts["negative"]


def test_caption_compiler_drops_blacklist():
    project_root = Path(__file__).resolve().parents[1]
    result = compile_caption(
        {
            "category": "chest",
            "subject": "heavy iron chest",
            "view": "three_quarter_top",
            "state": "closed",
            "background": "isolated",
            "materials": ["black_iron"],
            "effects": ["frost_rune_glow"],
            "has_text_or_ui": False,
        },
        project_root,
        extra_tags=["masterpiece", "metal"],
    )
    assert result["compiled_caption"].startswith("prja_icon_style")
    assert "masterpiece" in result["dropped_tags"]
    assert "metal" in result["filtered_tags"]
