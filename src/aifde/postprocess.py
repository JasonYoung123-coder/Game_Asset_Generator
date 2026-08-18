from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter


DELIVERY_SIZES = (512, 256, 128, 64, 32)


def _alpha_bbox(image: Image.Image) -> tuple[int, int, int, int] | None:
    return image.getchannel("A").getbbox()


def _clean_alpha(image: Image.Image, threshold: int = 16) -> Image.Image:
    rgba = image.convert("RGBA")
    bands = list(rgba.split())
    alpha = bands[3].point(lambda value: 255 if value >= threshold else 0)
    bands[3] = alpha
    return Image.merge("RGBA", bands)


def has_useful_alpha(image: Image.Image) -> bool:
    rgba = image.convert("RGBA")
    alpha_min, alpha_max = rgba.getextrema()[3]
    return alpha_min < 250 and alpha_max > 0


def _estimate_background(rgb: np.ndarray) -> np.ndarray:
    height, width, _ = rgb.shape
    band = max(12, min(height, width) // 24)
    corners = np.concatenate(
        [
            rgb[:band, :band].reshape(-1, 3),
            rgb[:band, -band:].reshape(-1, 3),
            rgb[-band:, :band].reshape(-1, 3),
            rgb[-band:, -band:].reshape(-1, 3),
        ],
        axis=0,
    )
    return np.median(corners, axis=0).astype(np.float32)


def _flood_background(candidate: np.ndarray) -> np.ndarray:
    height, width = candidate.shape
    flooded = np.zeros((height, width), dtype=bool)
    stack: list[int] = []

    def push(row: int, col: int) -> None:
        if candidate[row, col] and not flooded[row, col]:
            flooded[row, col] = True
            stack.append(row * width + col)

    for col in range(width):
        push(0, col)
        push(height - 1, col)
    for row in range(height):
        push(row, 0)
        push(row, width - 1)

    while stack:
        index = stack.pop()
        row, col = divmod(index, width)
        if row > 0:
            push(row - 1, col)
        if row + 1 < height:
            push(row + 1, col)
        if col > 0:
            push(row, col - 1)
        if col + 1 < width:
            push(row, col + 1)
    return flooded


def isolate_subject_alpha(
    image: Image.Image,
    tolerance: float = 32.0,
    feather: int = 2,
) -> Image.Image:
    """Turn a solid isolated backdrop into a transparent PNG alpha.

    Only pixels connected to the image border and close to the corner color
    are treated as background, so light emblems on the subject stay opaque.
    """
    if has_useful_alpha(image):
        return image.convert("RGBA")

    rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
    background = _estimate_background(rgb)
    distance = np.sqrt(((rgb.astype(np.float32) - background) ** 2).sum(axis=2))
    candidate = distance <= float(tolerance)
    background_mask = _flood_background(candidate)

    coverage = float(background_mask.mean())
    if coverage < 0.02 or coverage > 0.97:
        return image.convert("RGBA")

    alpha_image = Image.fromarray((~background_mask).astype(np.uint8) * 255, mode="L")
    if feather > 0:
        alpha_image = alpha_image.filter(ImageFilter.GaussianBlur(radius=feather))
    alpha = np.array(alpha_image, dtype=np.uint8, copy=True)
    alpha[background_mask] = 0

    alpha_f = alpha.astype(np.float32) / 255.0
    alpha_3 = alpha_f[..., None]
    rgb_f = rgb.astype(np.float32)
    cleaned = np.where(
        alpha_3 > 0.04,
        (rgb_f - background * (1.0 - alpha_3)) / np.clip(alpha_3, 0.04, 1.0),
        0.0,
    )
    cleaned = np.clip(cleaned, 0, 255).astype(np.uint8)
    return Image.merge(
        "RGBA",
        [
            Image.fromarray(cleaned[:, :, 0], mode="L"),
            Image.fromarray(cleaned[:, :, 1], mode="L"),
            Image.fromarray(cleaned[:, :, 2], mode="L"),
            Image.fromarray(alpha, mode="L"),
        ],
    )


def make_transparent_icon(
    image: Image.Image,
    tolerance: float = 32.0,
    feather: int = 2,
    safe_margin_pct: int = 10,
    output_size: int | None = None,
) -> Image.Image:
    isolated = isolate_subject_alpha(image, tolerance=tolerance, feather=feather)
    if output_size is None:
        output_size = max(image.size)
    return center_with_margin(isolated, safe_margin_pct=safe_margin_pct, output_size=output_size)


def center_with_margin(
    image: Image.Image,
    safe_margin_pct: int = 10,
    output_size: int | None = None,
) -> Image.Image:
    rgba = _clean_alpha(image.convert("RGBA"))
    bbox = _alpha_bbox(rgba)
    if bbox is None:
        if output_size:
            return Image.new("RGBA", (output_size, output_size), (0, 0, 0, 0))
        return rgba
    subject = rgba.crop(bbox)
    sw, sh = subject.size
    inner = max(1.0 - 2.0 * (safe_margin_pct / 100.0), 0.5)
    if output_size:
        canvas = int(output_size)
        target = max(1, int(canvas * inner))
        scale = min(target / max(sw, 1), target / max(sh, 1))
        sw = max(1, int(round(sw * scale)))
        sh = max(1, int(round(sh * scale)))
        subject = subject.resize((sw, sh), Image.Resampling.LANCZOS)
    else:
        longest = max(sw, sh)
        canvas = int(math.ceil(longest / inner)) + 4
        canvas += canvas % 2
    out = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    offset = ((canvas - sw) // 2, (canvas - sh) // 2)
    out.paste(subject, offset, subject)
    return out


def export_sizes(image: Image.Image, dest_dir: Path, stem: str, sizes: tuple[int, ...] = DELIVERY_SIZES) -> dict[str, str]:
    dest_dir.mkdir(parents=True, exist_ok=True)
    written: dict[str, str] = {}
    master = _clean_alpha(image.convert("RGBA"))
    source_path = dest_dir / f"{stem}_master.png"
    master.save(source_path, format="PNG")
    written["master"] = str(source_path)
    for size in sizes:
        resized = _clean_alpha(master.resize((size, size), Image.Resampling.LANCZOS))
        path = dest_dir / f"{stem}_{size}.png"
        resized.save(path, format="PNG")
        written[str(size)] = str(path)
    return written


def process_icon(src: Path, dest_dir: Path, stem: str, safe_margin_pct: int = 10) -> dict[str, str]:
    with Image.open(src) as image:
        normalized = make_transparent_icon(image, safe_margin_pct=safe_margin_pct)
    return export_sizes(normalized, dest_dir, stem)
