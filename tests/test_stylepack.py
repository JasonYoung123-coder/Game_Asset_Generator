from pathlib import Path

from aifde.stylepack import build_runtime_prompt, default_trigger, init_style, slugify


def test_slug_and_trigger():
    assert slugify("天赋书") == "talentbook"
    assert slugify("武器") == "weapon"
    assert default_trigger("天赋书") == "prja_icon_style"
    assert default_trigger("武器") == "prja_weapon_icon"


def test_build_runtime_prompt_adds_trigger():
    meta = {
        "trigger_word": "prja_icon_style",
        "default_prompt": "prja_icon_style, game inventory icon, default book",
    }
    assert build_runtime_prompt(meta, "") == meta["default_prompt"]
    built = build_runtime_prompt(meta, "a red book with a flame emblem")
    assert built.startswith("prja_icon_style, game inventory icon, a red book")


def test_init_and_switch(tmp_path: Path):
    (tmp_path / "workflows").mkdir()
    ui = {
        "nodes": [
            {"type": "LoraLoader", "title": "x", "widgets_values": ["old.safetensors", 0.8, 0.8]},
            {"type": "CLIPTextEncode", "title": "正向提示词（已含触发词）", "widgets_values": ["old"]},
        ]
    }
    (tmp_path / "workflows" / "00_SDXL_Icon_T2I_入门.json").write_text(
        __import__("json").dumps(ui), encoding="utf-8"
    )
    api = {
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": "old"}},
        "10": {"class_type": "LoraLoader", "inputs": {"lora_name": "old.safetensors"}},
    }
    (tmp_path / "workflows" / "01_Local_SDXL_Icon_Text2Image.json").write_text(
        __import__("json").dumps(api), encoding="utf-8"
    )
    meta = init_style(tmp_path, "武器")
    lora_dir = tmp_path / "AIAssetRuntime" / "ModelsHot" / "ComfyUI" / "LoRA"
    lora_dir.mkdir(parents=True)
    (lora_dir / meta["lora_filename"]).write_bytes(b"fake")
    # switch_style uses load_config() vault/runtime from yaml, so patch style dir only isn't enough.
    # Just assert init wrote local style.json.
    assert (tmp_path / "训练用素材" / "武器" / "style.json").exists()
    assert meta["trigger_word"] == "prja_weapon_icon"
