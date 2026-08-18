from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, UnidentifiedImageError


def hard_gates(path: Path, safe_margin_pct: int = 10) -> dict:
    failures: list[str] = []
    try:
        with Image.open(path) as image:
            image.load()
            image = image.convert("RGBA")
            width, height = image.size
            extrema = image.getextrema()
            alpha_min, alpha_max = extrema[3]
            if alpha_max == 0:
                failures.append("entire_image_transparent")
            if alpha_min == 255:
                failures.append("entire_image_opaque")
            bbox = image.getchannel("A").getbbox()
            if bbox is None:
                failures.append("no_subject")
            else:
                left, top, right, bottom = bbox
                if left <= 0 or top <= 0 or right >= width or bottom >= height:
                    failures.append("subject_touches_edge")
                margin_px = math.floor(min(width, height) * (safe_margin_pct / 100.0))
                if left < margin_px or top < margin_px or (width - right) < margin_px or (height - bottom) < margin_px:
                    failures.append("safe_margin_violated")
                area = (right - left) * (bottom - top)
                ratio = area / float(width * height)
                if ratio < 0.15 or ratio > 0.92:
                    failures.append("subject_area_out_of_range")
    except UnidentifiedImageError:
        failures.append("png_decode_failed")
    except OSError:
        failures.append("png_decode_failed")

    return {
        "path": str(path),
        "passed": not failures,
        "failures": failures,
    }
