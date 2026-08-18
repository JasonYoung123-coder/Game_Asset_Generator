from pathlib import Path

from PIL import Image

from aifde.postprocess import center_with_margin, export_sizes, isolate_subject_alpha, make_transparent_icon
from aifde.qa import hard_gates


def _sample_icon(path: Path) -> None:
    image = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    subject = Image.new("RGBA", (120, 120), (30, 80, 160, 255))
    image.paste(subject, (68, 68), subject)
    image.save(path)


def test_postprocess_and_hard_gates(tmp_path: Path):
    src = tmp_path / "raw.png"
    _sample_icon(src)
    with Image.open(src) as image:
        centered = center_with_margin(image, safe_margin_pct=10)
    files = export_sizes(centered, tmp_path / "out", "icon_test")
    assert Path(files["512"]).exists()
    assert Path(files["32"]).exists()
    result = hard_gates(Path(files["512"]), safe_margin_pct=10)
    assert result["passed"], result["failures"]


def test_isolate_gray_background_keeps_light_emblem(tmp_path):
    image = Image.new("RGB", (256, 256), (214, 214, 214))
    book = Image.new("RGB", (120, 140), (122, 62, 28))
    image.paste(book, (68, 58))
    for dx in range(-10, 11):
        for dy in range(-10, 11):
            if dx * dx + dy * dy <= 64:
                image.putpixel((128 + dx, 118 + dy), (245, 245, 245))
    rgba = isolate_subject_alpha(image, tolerance=32, feather=1)
    assert rgba.getpixel((8, 8))[3] == 0
    assert rgba.getpixel((128, 118))[3] > 200
    centered = make_transparent_icon(image, safe_margin_pct=10)
    out = tmp_path / "book.png"
    centered.save(out)
    result = hard_gates(out, safe_margin_pct=10)
    assert result["passed"], result["failures"]
    assert centered.size == (256, 256)

    other = Image.new("RGB", (256, 256), (214, 214, 214))
    other.paste(Image.new("RGB", (80, 90), (40, 90, 160)), (88, 83))
    first = make_transparent_icon(image, output_size=1024)
    second = make_transparent_icon(other, output_size=1024)
    assert first.size == second.size == (1024, 1024)
