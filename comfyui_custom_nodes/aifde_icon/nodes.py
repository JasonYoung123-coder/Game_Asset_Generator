from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image

_CANDIDATES = (
    Path(__file__).resolve().parents[2] / "src",
    Path(r"E:\AI_FDE\src"),
)
for _src in _CANDIDATES:
    if _src.exists() and str(_src) not in sys.path:
        sys.path.insert(0, str(_src))
        break

from aifde.postprocess import make_transparent_icon
from aifde.stylepack import build_runtime_prompt, list_style_names, load_style
from aifde.config import load_config


def _tensor_to_pil(image: torch.Tensor) -> Image.Image:
    array = (image.detach().cpu().numpy() * 255.0).clip(0, 255).astype(np.uint8)
    if array.shape[-1] == 4:
        return Image.fromarray(array, mode="RGBA")
    return Image.fromarray(array, mode="RGB")


def _pil_to_tensor(image: Image.Image) -> torch.Tensor:
    rgba = np.asarray(image.convert("RGBA"), dtype=np.float32) / 255.0
    return torch.from_numpy(rgba)


class AIFDEIsolateIconAlpha:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "image": ("IMAGE",),
                "tolerance": ("FLOAT", {"default": 32.0, "min": 8.0, "max": 90.0, "step": 1.0}),
                "feather": ("INT", {"default": 2, "min": 0, "max": 8}),
                "safe_margin_pct": ("INT", {"default": 10, "min": 0, "max": 25}),
            }
        }

    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("image",)
    FUNCTION = "process"
    CATEGORY = "AIFDE"
    DESCRIPTION = "Remove the isolated gray/white backdrop and export a centered RGBA icon."

    def process(self, image: torch.Tensor, tolerance: float, feather: int, safe_margin_pct: int):
        if image.ndim != 4:
            image = image.unsqueeze(0)
        output_size = int(max(image.shape[1], image.shape[2]))
        frames = []
        for frame in image:
            pil = _tensor_to_pil(frame)
            result = make_transparent_icon(
                pil,
                tolerance=float(tolerance),
                feather=int(feather),
                safe_margin_pct=int(safe_margin_pct),
                output_size=output_size,
            )
            if result.size != (output_size, output_size):
                result = result.resize((output_size, output_size), Image.Resampling.LANCZOS)
            frames.append(_pil_to_tensor(result))
        return (torch.stack(frames, dim=0),)


class AIFDEStyleLoader:
    def __init__(self):
        self.loaded_lora = None

    @classmethod
    def INPUT_TYPES(cls):
        names = list_style_names()
        return {
            "required": {
                "model": ("MODEL",),
                "clip": ("CLIP",),
                "style": (names, {"default": names[0]}),
                "extra_prompt": (
                    "STRING",
                    {
                        "multiline": True,
                        "default": "",
                        "placeholder": "留空=用该风格默认提示词；只写封面差异即可，触发词会自动加",
                    },
                ),
                "strength": ("FLOAT", {"default": 0.8, "min": 0.0, "max": 1.5, "step": 0.05}),
            }
        }

    RETURN_TYPES = ("MODEL", "CLIP", "STRING")
    RETURN_NAMES = ("model", "clip", "prompt")
    FUNCTION = "load_style"
    CATEGORY = "AIFDE"
    DESCRIPTION = "在节点里切换已训练风格：自动加载对应 LoRA 和触发词。"

    @classmethod
    def IS_CHANGED(cls, model, clip, style, extra_prompt, strength):
        return f"{style}|{extra_prompt}|{strength}"

    def load_style(self, model, clip, style, extra_prompt, strength):
        import comfy.sd
        import comfy.utils
        import folder_paths

        root = load_config().project_root
        meta = load_style(root, style)
        prompt = build_runtime_prompt(meta, extra_prompt)
        lora_name = meta.get("lora_filename") or ""
        lora_path = folder_paths.get_full_path("loras", lora_name)
        if not lora_path:
            raise FileNotFoundError(
                f"风格「{style}」的 LoRA 还不在热目录: {lora_name}。先对该风格执行 train。"
            )
        if self.loaded_lora is not None and self.loaded_lora[0] == lora_path:
            lora = self.loaded_lora[1]
        else:
            lora = comfy.utils.load_torch_file(lora_path, safe_load=True)
            self.loaded_lora = (lora_path, lora)
        model_lora, clip_lora = comfy.sd.load_lora_for_models(
            model, clip, lora, float(strength), float(strength)
        )
        return (model_lora, clip_lora, prompt)


NODE_CLASS_MAPPINGS = {
    "AIFDEIsolateIconAlpha": AIFDEIsolateIconAlpha,
    "AIFDEStyleLoader": AIFDEStyleLoader,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "AIFDEIsolateIconAlpha": "AIFDE 抠透明底 + 居中",
    "AIFDEStyleLoader": "AIFDE 风格切换",
}
